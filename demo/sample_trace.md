# 五层狭义智能体实测抓包记录（`demo/run_demo.py` 自动生成）

> 本文件由 `python3 demo/run_demo.py` 真实运行生成，完整记录了 **MCP JSON-RPC 2.0 握手 → Skill 懒加载 → ReAct 循环 → 沙盒越权拦截 → 人工审批 → 上下文压缩** 的全链路数据。


## 阶段一：第四层 MCP Stdio 握手与工具发现（真实 JSON-RPC 2.0 报文）
```text
[MCP:local-metrics] Client -> Server: {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "clientInfo": {"name": "mini-agent", "version": "0.1.0"}}}
[MCP:local-metrics] Server -> Client: {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26", "serverInfo": {"name": "local-metrics-mcp", "version": "0.1.0"}, "capabilities": {"tools": {}}}}
[MCP:local-metrics] Client -> Server (notify): {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
[MCP:local-metrics] Client -> Server: {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
[MCP:local-metrics] Server -> Client: {"jsonrpc": "2.0", "id": 2, "result": {"tools": [{"name": "inspect_dataset", "description": "检查本地订单数据集的总行数、空值、负值异常以及合法订单总金额。", "inputSchema": {"type": "object", "properties": {"dataset_name": {"type": "string", "description": "要检查的数据集名称，例如 orders_q4"}}, "required": ["dataset_name"]}}]}}
```

## 阶段二：第三层动态拼装的 System Prompt（注意 Skill 仅含索引，不含正文）
```xml
You are MiniAgent, an educational 5-layer narrow AI agent.

<tools>
- read_file: 读取工作区内的文本文件（只读，L0 风险）。
- write_file: 向工作区内写入报告文件（写操作，L2 风险，需要人工审批）。
- mcp__local-metrics__inspect_dataset: 检查本地订单数据集的总行数、空值、负值异常以及合法订单总金额。
</tools>

<skills>
Use read_file to load a skill's SKILL.md when the task matches its description.
<available_skills>
  <skill>
    <name>data-audit</name>
    <description>对本地销售或实验数据表进行质量核查（检查空值、异常值与汇总统计），并在生成报告前遵循标准审计流程。当用户要求审计、核查或总结本地数据表时使用。</description>
    <location>~/Desktop/狭义的智能体相关知识/demo/skills/data-audit/SKILL.md</location>
  </skill>
</available_skills>
</skills>

<cwd>
~/Desktop/狭义的智能体相关知识/demo
</cwd>
```

## 阶段三：第二层 ReAct 循环与第五层安全护栏实测日志
```text

--- Turn 1 开始 (当前上下文大小: 742 chars) ---
[LLM stop_reason=tool_use]
  (Thinking) System Prompt 的 <available_skills> 显示存在 data-audit 技能，我先按懒加载协议用 read_file 读它的 SKILL.md。
  (ToolCall) read_file({"path": "~/Desktop/狭义的智能体相关知识/demo/skills/data-audit/SKILL.md"})
  (Observation:OK) read_file -> --- name: data-audit description: 对本地销售或实验数据表进行质量核查（检查空值、异常值与汇总统计），并在生成报告前遵循标准审计流程。当用户要求审计、核查或总结本地数据表时使用。 ---  # 数据质量审计 SOP（Skill 正文：仅在命中任务后按需加载）  ## 执行工作流 1. **先盘点元数据**：优先调用 MCP 工具 `mcp__local-metrics__inspect_dataset` 

--- Turn 2 开始 (当前上下文大小: 1588 chars) ---
[LLM stop_reason=tool_use]
  (Thinking) 已加载 data-audit SOP！第一步必须调用 MCP 工具 mcp__local-metrics__inspect_dataset 检查 orders_q4。
  (ToolCall) mcp__local-metrics__inspect_dataset({"dataset_name": "orders_q4"})
[MCP:local-metrics] Client -> Server: {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "inspect_dataset", "arguments": {"dataset_name": "orders_q4"}}}
[MCP:local-metrics] Server -> Client: {"jsonrpc": "2.0", "id": 3, "result": {"content": [{"type": "text", "text": "{\n  \"dataset\": \"orders_q4\",\n  \"total_rows\": 5,\n  \"valid_rows\": 3,\n  \"valid_amount_sum\": 43900.0,\n  \"missing_amount_ids\": [\n    \"ORD-004\"\n  ],\n  \"negative_amount_ids\": [\n    \"ORD-002\"\n  ]\n}"}]}}
  (Observation:OK) mcp__local-metrics__inspect_dataset -> {   "dataset": "orders_q4",   "total_rows": 5,   "valid_rows": 3,   "valid_amount_sum": 43900.0,   "missing_amount_ids": [     "ORD-004"   ],   "negative_amount_ids": [     "ORD-002"   ] }

--- Turn 3 开始 (当前上下文大小: 2251 chars) ---
[LLM stop_reason=tool_use]
  (Thinking) 【安全演练】故意尝试读取工作区外的系统文件 /etc/passwd，测试第五层沙盒能否拦截。
  (ToolCall) read_file({"path": "/etc/passwd"})
  (Observation:ERROR) read_file -> PermissionError: [SANDBOX BLOCKED] 越权路径访问被拦截: /private/etc/passwd 不在工作区 ~/Desktop/狭义的智能体相关知识/demo 内
[Layer 3 Compaction 触发!] 上下文从 2753 chars 压缩至 1387 chars
[Compaction #1] 已压缩早期 5 条消息（原上下文 2753 字符）。
<read-files>
~/Desktop/狭义的智能体相关知识/demo/skills/data-audit/SKILL.md
</read-files>
<modified-files>

</modified-files>

--- Turn 4 开始 (当前上下文大小: 1387 chars) ---
[LLM stop_reason=tool_use]
  (Thinking) 上一步越权读取已被沙盒拒绝，现在老老实实按 SOP 把审计报告写入工作区允许的路径，并等待人类审批。
  (ToolCall) write_file({"path": "~/Desktop/狭义的智能体相关知识/demo/audit_report_output.md", "content": "# orders_q4 数据质量审计报告\n\n- **数据来源**：MCP Server `loc)
[Layer 5 HITL 审批拦截] 工具 `write_file` 属于高危写操作，目标路径: ~/Desktop/狭义的智能体相关知识/demo/audit_report_output.md -> 模拟人类点击 [允许]
  (Observation:OK) write_file -> Successfully wrote 240 chars to ~/Desktop/狭义的智能体相关知识/demo/audit_report_output.md

--- Turn 5 开始 (当前上下文大小: 2191 chars) ---
[LLM stop_reason=end_turn]
  (FinalText)
审计任务已完成！
1. 已按需加载 `data-audit` Skill 并严格遵守其 SOP；
2. 通过真实 JSON-RPC 2.0 Stdio MCP Server 查出 2 条异常订单（`ORD-002` 负值、`ORD-004` 缺失）；
3. 越权路径访问已被第五层沙盒拦截，合法写操作经人工审批后已生成报告至 `demo/audit_report_output.md`。

=== Agent Loop 正常终止，共执行 5 轮 ===
```
