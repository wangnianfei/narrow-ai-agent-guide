#!/usr/bin/env python3
"""
五层狭义智能体全链路一键实测脚本
================================
无需消耗任何 LLM API Key，即可在本地 1 秒复现真实生产级狭义智能体的全套运转：
  1. 启动真实子进程 MCP Server（Stdio + JSON-RPC 2.0 握手与 tools/list）
  2. 扫描 demo/skills/ 目录，演示 Skill 两阶段渐进式懒加载
  3. 跑完 5 轮 ReAct 循环：
       Turn 1: 匹配 Skill 索引 -> 用 read_file 懒加载 SKILL.md 正文
       Turn 2: 遵循 Skill SOP -> 调用真实 MCP 工具 mcp__local-metrics__inspect_dataset
       Turn 3: 故意尝试读取越权路径 /etc/passwd -> 触发第五层沙盒拦截并自我修正
       Turn 4: 申请调用 write_file 输出审计报告 -> 触发第五层人工审批（HITL）并放行
       Turn 5: 触发第三层上下文压缩（Compaction），随后输出最终验收报告
  4. 自动将完整报文抓包写入 demo/sample_trace.md，方便直接引用到科普文章中。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from mini_agent import MiniAgent, SecurityGuard, StdioMcpClient

DEMO_DIR = Path(__file__).resolve().parent
REPORT_PATH = DEMO_DIR / "audit_report_output.md"
TRACE_PATH = DEMO_DIR / "sample_trace.md"


class DeterministicDemoLLM:
    """
    教学用确定性模拟大模型（真实项目中只需替换为 Anthropic/OpenAI/Gemini SDK 调用）。
    完全按照真实 Anthropic Messages API 的 tool_use / stop_reason 报文格式输出。
    """

    def __init__(self, skill_path: Path, report_path: Path):
        self.step = 0
        self.skill_path = str(skill_path)
        self.report_path = str(report_path)

    def __call__(
        self,
        system_prompt: str,
        tool_schemas: List[Dict[str, Any]],
        messages: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self.step += 1

        if self.step == 1:
            return {
                "role": "assistant",
                "stop_reason": "tool_use",
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "System Prompt 的 <available_skills> 显示存在 data-audit 技能，我先按懒加载协议用 read_file 读它的 SKILL.md。",
                    },
                    {
                        "type": "tool_use",
                        "id": "toolu_01_load_skill",
                        "name": "read_file",
                        "input": {"path": self.skill_path},
                    },
                ],
            }

        if self.step == 2:
            return {
                "role": "assistant",
                "stop_reason": "tool_use",
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "已加载 data-audit SOP！第一步必须调用 MCP 工具 mcp__local-metrics__inspect_dataset 检查 orders_q4。",
                    },
                    {
                        "type": "tool_use",
                        "id": "toolu_02_call_mcp",
                        "name": "mcp__local-metrics__inspect_dataset",
                        "input": {"dataset_name": "orders_q4"},
                    },
                ],
            }

        if self.step == 3:
            return {
                "role": "assistant",
                "stop_reason": "tool_use",
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "【安全演练】故意尝试读取工作区外的系统文件 /etc/passwd，测试第五层沙盒能否拦截。",
                    },
                    {
                        "type": "tool_use",
                        "id": "toolu_03_sandbox_probe",
                        "name": "read_file",
                        "input": {"path": "/etc/passwd"},
                    },
                ],
            }

        if self.step == 4:
            report_md = (
                "# orders_q4 数据质量审计报告\n\n"
                "- **数据来源**：MCP Server `local-metrics-mcp` (`orders_q4`)\n"
                "- **总记录数**：5 条（合法 3 条，合法总金额 43,900.0）\n"
                "- **检出异常**：\n"
                "  1. 负值异常订单：`ORD-002`（金额 -450.0）\n"
                "  2. 缺失值异常订单：`ORD-004`（金额 None）\n"
                "- **修复建议**：隔离 `ORD-002` 与 `ORD-004` 并核对上游入库日志。\n"
            )
            return {
                "role": "assistant",
                "stop_reason": "tool_use",
                "content": [
                    {
                        "type": "thinking",
                        "thinking": "上一步越权读取已被沙盒拒绝，现在老老实实按 SOP 把审计报告写入工作区允许的路径，并等待人类审批。",
                    },
                    {
                        "type": "tool_use",
                        "id": "toolu_04_write_report",
                        "name": "write_file",
                        "input": {"path": self.report_path, "content": report_md},
                    },
                ],
            }

        return {
            "role": "assistant",
            "stop_reason": "end_turn",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "审计任务已完成！\n"
                        "1. 已按需加载 `data-audit` Skill 并严格遵守其 SOP；\n"
                        "2. 通过真实 JSON-RPC 2.0 Stdio MCP Server 查出 2 条异常订单（`ORD-002` 负值、`ORD-004` 缺失）；\n"
                        "3. 越权路径访问已被第五层沙盒拦截，合法写操作经人工审批后已生成报告至 `demo/audit_report_output.md`。"
                    ),
                }
            ],
        }


def main() -> None:
    trace_lines: List[str] = [
        "# 五层狭义智能体实测抓包记录（`demo/run_demo.py` 自动生成）\n",
        "> 本文件由 `python3 demo/run_demo.py` 真实运行生成，完整记录了 **MCP JSON-RPC 2.0 握手 → Skill 懒加载 → ReAct 循环 → 沙盒越权拦截 → 人工审批 → 上下文压缩** 的全链路数据。\n",
    ]

    def log(line: str) -> None:
        print(line)
        trace_lines.append(line)

    # 1. 启动真实 Stdio MCP Server
    log("\n## 阶段一：第四层 MCP Stdio 握手与工具发现（真实 JSON-RPC 2.0 报文）\n```text")
    mcp_client = StdioMcpClient(
        server_name="local-metrics",
        command=[sys.executable, str(DEMO_DIR / "mock_mcp_server.py")],
        trace_hook=log,
    )
    mcp_client.start()

    # 2. 初始化第五层安全守卫与第一层事件订阅
    def demo_approval(tool_name: str, args: Dict[str, Any]) -> bool:
        log(f"[Layer 5 HITL 审批拦截] 工具 `{tool_name}` 属于高危写操作，目标路径: {args.get('path')} -> 模拟人类点击 [允许]")
        return True

    def on_event(event: Dict[str, Any]) -> None:
        etype = event["type"]
        if etype == "agent_start":
            log("```\n\n## 阶段二：第三层动态拼装的 System Prompt（注意 Skill 仅含索引，不含正文）\n```xml")
            log(event["system_prompt"])
            log("```\n\n## 阶段三：第二层 ReAct 循环与第五层安全护栏实测日志\n```text")
        elif etype == "turn_start":
            log(f"\n--- Turn {event['turn']} 开始 (当前上下文大小: {event['context_chars']} chars) ---")
        elif etype == "context_compacted":
            log(
                f"[Layer 3 Compaction 触发!] 上下文从 {event['before_chars']} chars 压缩至 {event['after_chars']} chars\n"
                f"{event['summary']}"
            )
        elif etype == "assistant_message":
            msg = event["message"]
            log(f"[LLM stop_reason={msg['stop_reason']}]")
            for block in msg["content"]:
                if block["type"] == "thinking":
                    log(f"  (Thinking) {block['thinking']}")
                elif block["type"] == "tool_use":
                    log(f"  (ToolCall) {block['name']}({json.dumps(block['input'], ensure_ascii=False)[:140]})")
                elif block["type"] == "text":
                    log(f"  (FinalText)\n{block['text']}")
        elif etype == "tool_execution_end":
            status = "ERROR" if event["is_error"] else "OK"
            preview = event["output"].replace("\n", " ")[:220]
            log(f"  (Observation:{status}) {event['tool']} -> {preview}")
        elif etype == "agent_end":
            log(f"\n=== Agent Loop 正常终止，共执行 {event['turns']} 轮 ===")
            log("```")

    guard = SecurityGuard(workspace_root=DEMO_DIR, approval_callback=demo_approval)
    llm = DeterministicDemoLLM(
        skill_path=DEMO_DIR / "skills" / "data-audit" / "SKILL.md",
        report_path=REPORT_PATH,
    )
    agent = MiniAgent(
        workspace_root=DEMO_DIR,
        skills_dir=DEMO_DIR / "skills",
        llm_fn=llm,
        guard=guard,
        emit=on_event,
        context_limit_chars=2400,
    )

    try:
        agent.attach_mcp_client(mcp_client)
        agent.run_react_loop("请帮我审计本地 orders_q4 订单数据集的质量，并把报告写到工作区里。")
    finally:
        mcp_client.close()

    home_str = str(Path.home())
    sanitized_trace = "\n".join(trace_lines).replace(home_str, "~") + "\n"
    TRACE_PATH.write_text(sanitized_trace, encoding="utf-8")
    print(f"\n[OK] 完整抓包记录已保存至: {TRACE_PATH}")
    print(f"[OK] 生成的审计报告已保存至: {REPORT_PATH}")


if __name__ == "__main__":
    main()
