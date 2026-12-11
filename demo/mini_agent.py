#!/usr/bin/env python3
"""
零依赖五层狭义智能体教学内核（Mini Narrow-Agent Harness）
=========================================================
用不到 280 行纯 Python 标准库代码，完整落地狭义智能体的五层核心架构：
  Layer 1: 交互与事件层   -> EventBus 推送标准化生命周期事件（UI 与内核解耦）
  Layer 2: 编排循环层     -> run_react_loop() 完整 while 循环（Reasoning -> Action -> Observation）
  Layer 3: 上下文与记忆层 -> 分槽 System Prompt、Skill 渐进式懒加载、Token 预算与 Compaction 压缩
  Layer 4: 标准接口层     -> Tool Registry + 真实 Stdio JSON-RPC 2.0 MCP Client + Skill 扫描器
  Layer 5: 执行与安全层   -> 工作区路径沙盒、输出字节截断、高危操作人工审批拦截器（HITL）
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# ==============================================================================
# Layer 4a: Skill 扫描器（仅解析 Frontmatter，实现“两阶段渐进式懒加载”）
# 对应 Pi 源码：@earendil-works/pi-coding-agent/dist/core/skills.js
# ==============================================================================
@dataclass
class SkillMeta:
    name: str
    description: str
    location: str


def discover_skills(skills_dir: Path) -> List[SkillMeta]:
    skills: List[SkillMeta] = []
    if not skills_dir.exists():
        return skills
    for skill_file in sorted(skills_dir.rglob("SKILL.md")):
        raw = skill_file.read_text(encoding="utf-8")
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.DOTALL)
        if not match:
            continue
        frontmatter: Dict[str, str] = {}
        for line in match.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                frontmatter[k.strip()] = v.strip()
        if "name" in frontmatter and "description" in frontmatter:
            # 注意：此时绝不把 SKILL.md 正文塞进内存/Prompt，只留索引卡片！
            skills.append(
                SkillMeta(
                    name=frontmatter["name"],
                    description=frontmatter["description"],
                    location=str(skill_file.resolve()),
                )
            )
    return skills


def format_skills_index(skills: List[SkillMeta]) -> str:
    if not skills:
        return ""
    lines = [
        "Use read_file to load a skill's SKILL.md when the task matches its description.",
        "<available_skills>",
    ]
    for s in skills:
        lines.extend([
            "  <skill>",
            f"    <name>{s.name}</name>",
            f"    <description>{s.description}</description>",
            f"    <location>{s.location}</location>",
            "  </skill>",
        ])
    lines.append("</available_skills>")
    return "\n".join(lines)


# ==============================================================================
# Layer 4b: 真实 Stdio JSON-RPC 2.0 MCP Client
# 对应 Pi 源码：@earendil-works/pi-mcp/dist/client.js & transports/stdio.js
# ==============================================================================
class StdioMcpClient:
    def __init__(self, server_name: str, command: List[str], trace_hook: Optional[Callable[[str], None]] = None):
        self.server_name = server_name
        self.command = command
        self.trace_hook = trace_hook
        self.proc: Optional[subprocess.Popen[str]] = None
        self._req_id = 0

    def _trace(self, label: str, payload: Dict[str, Any]) -> None:
        if self.trace_hook:
            self.trace_hook(f"[MCP:{self.server_name}] {label}: {json.dumps(payload, ensure_ascii=False)}")

    def start(self) -> Dict[str, Any]:
        self.proc = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        init_res = self._request(
            "initialize",
            {"protocolVersion": "2025-03-26", "clientInfo": {"name": "mini-agent", "version": "0.1.0"}},
        )
        self._notify("notifications/initialized", {})
        return init_res

    def list_tools(self) -> List[Dict[str, Any]]:
        res = self._request("tools/list", {})
        return res.get("tools", [])

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        res = self._request("tools/call", {"name": tool_name, "arguments": arguments})
        blocks = res.get("content", [])
        return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=3)

    def _request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        assert self.proc and self.proc.stdin and self.proc.stdout
        self._req_id += 1
        req = {"jsonrpc": "2.0", "id": self._req_id, "method": method, "params": params}
        self._trace("Client -> Server", req)
        self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        raw_resp = self.proc.stdout.readline()
        resp = json.loads(raw_resp)
        self._trace("Server -> Client", resp)
        if "error" in resp:
            raise RuntimeError(f"MCP error: {resp['error']}")
        return resp.get("result", {})

    def _notify(self, method: str, params: Dict[str, Any]) -> None:
        assert self.proc and self.proc.stdin
        note = {"jsonrpc": "2.0", "method": method, "params": params}
        self._trace("Client -> Server (notify)", note)
        self.proc.stdin.write(json.dumps(note, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()


# ==============================================================================
# Layer 5: 执行与安全层（路径沙盒、输出截断、高危操作人工审批 HITL）
# 对应 Pi 源码：tools/bash.js, tools/truncate.js, project-trust.js
# ==============================================================================
class SecurityGuard:
    MAX_OUTPUT_CHARS = 1200  # 教学演示用较小阈值（生产环境 Pi 默认 50KB / 2000 行）

    def __init__(
        self,
        workspace_root: Path,
        approval_callback: Callable[[str, Dict[str, Any]], bool],
    ):
        self.workspace_root = workspace_root.resolve()
        self.approval_callback = approval_callback

    def assert_path_in_workspace(self, target_path: str) -> Path:
        resolved = Path(target_path).expanduser().resolve()
        try:
            resolved.relative_to(self.workspace_root)
        except ValueError as exc:
            raise PermissionError(
                f"[SANDBOX BLOCKED] 越权路径访问被拦截: {resolved} 不在工作区 {self.workspace_root} 内"
            ) from exc
        return resolved

    def check_approval(self, tool_name: str, args: Dict[str, Any], risk_level: str) -> bool:
        if risk_level == "L0_READ":
            return True
        return self.approval_callback(tool_name, args)

    def truncate_output(self, text: str) -> str:
        if len(text) <= self.MAX_OUTPUT_CHARS:
            return text
        extra = len(text) - self.MAX_OUTPUT_CHARS
        return f"{text[:self.MAX_OUTPUT_CHARS]}\n\n[... 输出超限，已截断 {extra} 字符以保护上下文窗口]"


# ==============================================================================
# Layer 2 & Layer 3: 上下文拼装、Compaction 压缩 与 ReAct 循环内核
# 对应 Pi 源码：agent-loop.js, system-prompt.js, compaction/compaction.js
# ==============================================================================
@dataclass
class AgentState:
    system_prompt: str
    messages: List[Dict[str, Any]] = field(default_factory=list)
    read_files: List[str] = field(default_factory=list)
    modified_files: List[str] = field(default_factory=list)
    compaction_count: int = 0


class MiniAgent:
    def __init__(
        self,
        workspace_root: Path,
        skills_dir: Path,
        llm_fn: Callable[[str, List[Dict[str, Any]], List[Dict[str, Any]]], Dict[str, Any]],
        guard: SecurityGuard,
        emit: Callable[[Dict[str, Any]], None],
        context_limit_chars: int = 2400,  # 教学阈值：故意设小，方便实测触发 Compaction
    ):
        self.workspace_root = workspace_root.resolve()
        self.skills = discover_skills(skills_dir)
        self.llm_fn = llm_fn
        self.guard = guard
        self.emit = emit
        self.context_limit_chars = context_limit_chars
        self.tools: Dict[str, Tuple[Dict[str, Any], str, Callable[[Dict[str, Any]], str]]] = {}
        self._register_builtin_tools()

    def _register_builtin_tools(self) -> None:
        self.register_tool(
            schema={
                "name": "read_file",
                "description": "读取工作区内的文本文件（只读，L0 风险）。",
                "input_schema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
            risk_level="L0_READ",
            handler=self._tool_read_file,
        )
        self.register_tool(
            schema={
                "name": "write_file",
                "description": "向工作区内写入报告文件（写操作，L2 风险，需要人工审批）。",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            },
            risk_level="L2_WRITE",
            handler=self._tool_write_file,
        )

    def register_tool(
        self,
        schema: Dict[str, Any],
        risk_level: str,
        handler: Callable[[Dict[str, Any]], str],
    ) -> None:
        self.tools[schema["name"]] = (schema, risk_level, handler)

    def attach_mcp_client(self, client: StdioMcpClient) -> None:
        """把 MCP Server 暴露的工具自动加前缀 mcp__<server>__<tool> 注册进统一工具表"""
        for mcp_tool in client.list_tools():
            namespaced = f"mcp__{client.server_name}__{mcp_tool['name']}"
            schema = {
                "name": namespaced,
                "description": mcp_tool.get("description", ""),
                "input_schema": mcp_tool.get("inputSchema", {"type": "object", "properties": {}}),
            }
            orig_name = mcp_tool["name"]
            self.register_tool(
                schema=schema,
                risk_level="L0_READ",
                handler=lambda args, _c=client, _n=orig_name: _c.call_tool(_n, args),
            )

    def build_system_prompt(self) -> str:
        """Layer 3: 分槽静态前缀拼装（最大化命中 KV Cache）"""
        tool_list = "\n".join(f"- {name}: {schema['description']}" for name, (schema, _, _) in self.tools.items())
        sections = [
            "You are MiniAgent, an educational 5-layer narrow AI agent.",
            f"<tools>\n{tool_list}\n</tools>",
            f"<skills>\n{format_skills_index(self.skills)}\n</skills>",
            f"<cwd>\n{self.workspace_root}\n</cwd>",
        ]
        return "\n\n".join(sections)

    def _estimate_context_chars(self, state: AgentState) -> int:
        return len(state.system_prompt) + len(json.dumps(state.messages, ensure_ascii=False))

    def _maybe_compact(self, state: AgentState) -> None:
        """Layer 3: 上下文压缩（保留最近消息 + 附带文件操作账本 <read-files>/<modified-files>）"""
        current_chars = self._estimate_context_chars(state)
        if current_chars <= self.context_limit_chars or len(state.messages) < 4:
            return
        state.compaction_count += 1
        old_msgs = state.messages[:-2]
        recent_msgs = state.messages[-2:]
        summary_text = (
            f"[Compaction #{state.compaction_count}] 已压缩早期 {len(old_msgs)} 条消息（原上下文 {current_chars} 字符）。\n"
            f"<read-files>\n" + "\n".join(sorted(set(state.read_files))) + "\n</read-files>\n"
            f"<modified-files>\n" + "\n".join(sorted(set(state.modified_files))) + "\n</modified-files>"
        )
        state.messages = [{"role": "user", "content": summary_text}] + recent_msgs
        self.emit({
            "type": "context_compacted",
            "before_chars": current_chars,
            "after_chars": self._estimate_context_chars(state),
            "summary": summary_text,
        })

    def _tool_read_file(self, args: Dict[str, Any]) -> str:
        safe_path = self.guard.assert_path_in_workspace(args["path"])
        return safe_path.read_text(encoding="utf-8")

    def _tool_write_file(self, args: Dict[str, Any]) -> str:
        safe_path = self.guard.assert_path_in_workspace(args["path"])
        safe_path.parent.mkdir(parents=True, exist_ok=True)
        safe_path.write_text(args["content"], encoding="utf-8")
        return f"Successfully wrote {len(args['content'])} chars to {safe_path}"

    def run_react_loop(self, user_goal: str, max_turns: int = 8) -> AgentState:
        """Layer 2: 标准 ReAct while 循环"""
        state = AgentState(
            system_prompt=self.build_system_prompt(),
            messages=[{"role": "user", "content": user_goal}],
        )
        self.emit({"type": "agent_start", "goal": user_goal, "system_prompt": state.system_prompt})

        tool_schemas = [schema for schema, _, _ in self.tools.values()]
        turn = 0

        while turn < max_turns:
            turn += 1
            self._maybe_compact(state)
            self.emit({"type": "turn_start", "turn": turn, "context_chars": self._estimate_context_chars(state)})

            # Reasoning: 调用大模型（输入 = SystemPrompt + ToolSchemas + Messages）
            assistant_msg = self.llm_fn(state.system_prompt, tool_schemas, state.messages)
            state.messages.append(assistant_msg)
            self.emit({"type": "assistant_message", "turn": turn, "message": assistant_msg})

            tool_calls = [b for b in assistant_msg.get("content", []) if b.get("type") == "tool_use"]
            if assistant_msg.get("stop_reason") != "tool_use" or not tool_calls:
                break

            # Acting + Observation: 执行工具并将结果包装成 tool_result 回填
            tool_results = []
            for tc in tool_calls:
                name, args, call_id = tc["name"], tc["input"], tc["id"]
                self.emit({"type": "tool_execution_start", "tool": name, "args": args})

                if name not in self.tools:
                    output, is_err = f"Unknown tool: {name}", True
                else:
                    _, risk_level, handler = self.tools[name]
                    if not self.guard.check_approval(name, args, risk_level):
                        output, is_err = f"[APPROVAL DENIED] 人类拒绝执行高危工具 {name}", True
                    else:
                        try:
                            raw_output = handler(args)
                            output = self.guard.truncate_output(raw_output)
                            is_err = False
                            if name == "read_file":
                                state.read_files.append(args["path"])
                            elif name == "write_file":
                                state.modified_files.append(args["path"])
                        except Exception as exc:
                            output, is_err = f"{type(exc).__name__}: {exc}", True

                self.emit({"type": "tool_execution_end", "tool": name, "is_error": is_err, "output": output})
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": call_id,
                    "is_error": is_err,
                    "content": output,
                })

            state.messages.append({"role": "user", "content": tool_results})

        self.emit({"type": "agent_end", "turns": turn})
        return state
