# 第四层：标准接口层（Tool Calling、MCP 协议与 Skill 实测解剖）

> **核心结论**：第四层决定了智能体能不能“低成本、跨平台地长出手脚并学会行业规矩”。它由三个正交但紧密咬合的标准组成：**Tool Calling（神经突触）**、**MCP（外部软件的 USB-C 接口）**、**Skills（按需加载的岗位 SOP 手册）**。

![Tool Calling、MCP 协议与 Skills 协作链路](../assets/04-mcp-vs-skills-architecture.png)

---

## 1. Tool Calling 在代码哪一层？——看真实 Schema 与 Wire Format

很多懂 LLM 的读者知道“模型支持 Function Calling / Tool Calling”，但没亲眼见过它在智能体代码里如何从“本地函数”变成“发给大模型的 HTTP JSON 报文”。

我们直接顺着本机 **Pi v1.8.0** 的调用链路往下扒三层代码：

### 第 1 步：用 TypeBox 定义工具契约（`pi-coding-agent/dist/core/tools/read.js` L11–15）

```js
// 来源：@earendil-works/pi-coding-agent/dist/core/tools/read.js
const readSchema = Type.Object({
    path:   Type.String({ description: "Path to the file to read (relative or absolute)" }),
    offset: Type.Optional(Type.Number({ description: "Line number to start reading from (1-indexed)" })),
    limit:  Type.Optional(Type.Number({ description: "Maximum number of lines to read" })),
});
```
同样，Pi 默认只装配 4 个极简核心编程工具（`core/tools/index.js` L73–80）：`read`、`bash`、`edit`、`write`。

### 第 2 步：协议适配层把工具转成大模型 API 报文（`pi-ai/dist/api/anthropic-messages.js` L1400–1455）

当 ReAct 循环调用大模型时，`@earendil-works/pi-ai` 负责把上面这份统一 Schema，分别翻译成 Anthropic、OpenAI 或 Gemini 各自要求的 JSON Wire Format：

```js
// 来源：@earendil-works/pi-ai/dist/api/anthropic-messages.js (L1400-1455 精简版)
function convertTools(tools, ..., cacheControl) {
    return tools.map((tool, index) => ({
        name: tool.name,
        description: tool.description,
        input_schema: {
            type: "object",
            properties: schema.properties ?? {},
            required: schema.required ?? [],
        },
        // 把 Prompt Cache 断点精准打在最后一个工具末尾，所有工具定义全量走缓存！
        ...(cacheControl && index === tools.length - 1 ? { cache_control: cacheControl } : {}),
    }));
}

// 解析大模型返回的停止原因，驱动第二层 while 循环的分支走向：
function mapStopReason(reason) {
    switch (reason) {
        case "end_turn":   return { stopReason: "stop" };    // 任务完毕，退出循环
        case "tool_use":   return { stopReason: "toolUse" }; // 触发本地工具执行！
        case "max_tokens": return { stopReason: "length" };  // 截断警告，拒执行防脏参数
    }
}
```

### 第 3 步：真正发在线路上的 JSON 往返报文长什么样？

```json
// 1. 大模型返回的 Assistant Message（注意：只是一段 JSON 意图，并未执行！）
{
  "role": "assistant",
  "stop_reason": "tool_use",
  "content": [
    { "type": "thinking", "thinking": "用户要求检查配置，我先用 read 工具查看 mcp.json。" },
    { "type": "tool_use", "id": "toolu_01ABC", "name": "read", "input": { "path": "~/.pi/agent/mcp.json" } }
  ]
}

// 2. Agent 本地执行 fs.readFile 后，回填的 Tool Result（必须紧跟对应 tool_use_id！）
{
  "role": "user",
  "content": [
    { "type": "tool_result", "tool_use_id": "toolu_01ABC", "content": "{ \"mcpServers\": { ... } }" }
  ]
}
```

> **一个关键工程细节**：`anthropic-messages.js` 第 1150 行有一句著名注释——Anthropic API 严格要求每个 `tool_use` 块后面**必须紧跟对应的 `tool_result` 块**，中间甚至不能夹一条 `system` 消息，否则 API 直接报 400 错误。这也是为什么各家 Agent 都要专门写消息规整层（`normalizeContext`）。

---

## 2. MCP（Model Context Protocol）深度拆解：不只是“USB-C”比喻

### 2.1 MCP 在协议层到底是什么？

剥掉营销话术，**MCP 就是一个跑在 `Stdio` 或 `Streamable HTTP` 之上的标准 `JSON-RPC 2.0` 客户端-服务器协议**。

它明确定义了三个角色：
- **MCP Host**：狭义智能体本体（如 Pi、Claude Code、Antigravity、WorkBuddy）；
- **MCP Client**：内置在 Host 里的协议客户端（在 Pi 里就是独立的 `@earendil-works/pi-mcp` 包）；
- **MCP Server**：一个轻量级独立进程或本地/远程 HTTP 服务，专门把某个具体软件/数据库的能力，按 MCP 协议暴露成 **Tools（可调用函数）**、**Resources（只读数据资源）** 和 **Prompts（提示词模板）**。

### 2.2 本机真实配置文件：`~/.pi/agent/mcp.json`（一箭双雕看懂两种传输协议！）

下面就是本机真实生效的 `~/.pi/agent/mcp.json`（15 行原貌，不含任何密钥），它恰好同时演示了 MCP 的**两种主流传输方式（Transport）**：

```json
{
  "mcpServers": {
    "plotcase": {
      "url": "http://127.0.0.1:17890/mcp",
      "exposure": "direct",
      "description": "PlotCase 科研绘图案例库：按名称/关键词/参考图搜索案例，检索完整 R 源码用于本地改编（需先启动 PlotCase.app）"
    },
    "top-journal-figures": {
      "command": "node",
      "args": ["/Applications/顶刊美图社.app/Contents/Resources/app/mcp-server/server.js"],
      "exposure": "direct",
      "description": "顶刊美图社绘图模板库：搜索科研绘图模板、获取 R 代码、预览本地数据并推荐最匹配的模板"
    }
  }
}
```

看懂这两者的区别，你就彻底懂了 MCP Server 的运行形态：
1. **Stdio 模式（如 `top-journal-figures`）**：
   Pi 启动时，在后台直接 `spawn("node", [".../mcp-server/server.js"])` 拉起一个子进程，把 JSON-RPC 报文一行一条写进子进程的 `stdin`，再从子进程的 `stdout` 一行一条读回结果！
   翻看 `@earendil-works/pi-mcp/dist/transports/stdio.js`（第 24–98 行）：
   - 用 `crossSpawn(..., { stdio: ["pipe", "pipe", "pipe"], detached: true })` 给 MCP Server 单独开进程组；
   - 安装进程退出钩子 `process.kill(-pid, "SIGTERM")`，确保主程序关闭时不会留下一堆“僵尸 MCP 子进程”。
2. **Streamable HTTP 模式（如 `plotcase`）**：
   `PlotCase.app` 自己是一个常驻桌面软件，顺便在本机 `127.0.0.1:17890/mcp` 监听了一个 HTTP 端口。Pi 不需要拉起它，直接通过 HTTP POST 发送 JSON-RPC 请求（支持 SSE 流式响应与 OAuth 鉴权）。

### 2.3 MCP 客户端和服务器握手全流程（`pi-mcp/dist/client.js`）

当 Pi 连上一个 MCP Server，底层严格走完这 4 个 JSON-RPC 2.0 报文阶段：

```text
1. [握手协商] Client → Server: {"jsonrpc":"2.0", "id":1, "method":"initialize", "params":{"protocolVersion":"...", "clientInfo":{"name":"pi"}}}
              Server → Client: {"jsonrpc":"2.0", "id":1, "result":{"serverInfo":..., "capabilities":{"tools":{}}}}
2. [就绪通知] Client → Server: {"jsonrpc":"2.0", "method":"notifications/initialized"}
3. [发现工具] Client → Server: {"jsonrpc":"2.0", "id":2, "method":"tools/list"}
              Server → Client: 返回所有工具的 name / description / inputSchema（JSON Schema）
   👉 此时 Pi 自动给工具加上命名空间前缀 `mcp__<server>__<tool>`（见 mcp-servers.js L37），
      例如 `mcp__top-journal-figures__search_templates`，无缝注入到大模型的工具列表中！
4. [实际调用] 当大模型在 ReAct 循环里发出 toolCall("mcp__top-journal-figures__search_templates", {query:"热图"}):
              Client → Server: {"jsonrpc":"2.0", "id":3, "method":"tools/call", "params":{"name":"search_templates","arguments":{"query":"热图"}}}
              Server → Client: {"jsonrpc":"2.0", "id":3, "result":{"content":[{"type":"text","text":"..."}]}}
```

> **一句话看穿本质**：对大模型而言，它根本分不清某个工具是本地硬编码的 `read`，还是经由 MCP 连进来的远程数据库——因为 Pi 的 MCP 适配层已经把 `tools/list` 翻译成了标准 Tool Calling Schema！**MCP 是给“Agent 开发者和工具生态”解耦用的中间层协议。**

---

## 3. Skill（技能包）长什么样？——本机真实 `SKILL.md` 全景解剖

如果说 MCP 给了智能体“插上外部软件的插头”，那 **Skill 就是一个按开放规范（Agent Skills Spec）编写的文件夹**，它把人类专家的**领域工作流、判断准则和防踩坑纪律**封装成大模型能按需读取的 SOP 手册。

### 3.1 真实目录结构（本机 `~/.agents/skills/`）

```text
~/.agents/skills/
├── top-journal-figures/
│   └── SKILL.md                 # 轻量级单文件技能（37 行，2.6KB）
└── plotcase-r-plotting/
    ├── SKILL.md                 # 核心操作手册（23KB）
    ├── agents/                  # 针对特定子代理的配置
    └── references/              # 深度参考文档（模型只在需要时再二级懒加载）
```

### 3.2 逐行拆解真实 `SKILL.md`（`~/.agents/skills/top-journal-figures/SKILL.md`）

这份真实运行在本机 Pi / Antigravity / Claude Code 中的 `SKILL.md` 只有 37 行，却完美展示了 **Skill + MCP 如何黄金配合**：

```markdown
---
name: top-journal-figures
description: 从顶刊美图社模板库检索科研绘图模板（R 代码）并本地改编。当用户想画发表级图形、需要参考模板、或已有数据想找最匹配的图型时使用。
---

# 顶刊美图社绘图模板

通过 MCP 工具 `top-journal-figures`（工具名前缀 `mcp__top-journal-figures__`）检索本地模板库。...

## 可用工具
| 工具 | 用途 |
|---|---|
| `search_templates` | 按关键词 / 分类 / 期刊 / R 包搜索模板（返回元数据，不含代码） |
| `get_template` | 按模板 ID 取完整信息（含完整 R 代码、数据文件清单） |
| `preview_data` | 读取本地 CSV/TSV/TXT，推断列类型、示例值与绘图信号 |
| `recommend_templates_by_data` | 结合数据预览 + 用户需求推荐最匹配模板 |

## 工作流
1. **明确图型与数据**：先检查用户本地数据（列名、类型、分组、缺失值），不要求用户逐列罗列。
2. **找模板**：知道图型类别 → `search_templates`；有数据文件 → 先 `preview_data`，再 `recommend_templates_by_data`。
3. **取代码**：选定模板 ID 后调用 `get_template`（`include_code: true`）。
4. **本地改编**：保留绘图架构与统计含义，数据必须用用户自己的。
5. **执行与交付**：保存为描述性命名的脚本并渲染检查。

## 规则
- 只用 MCP 工具检索；不要绕过工具直接读 `~/Library/Application Support/...` 内部资产目录。
- 模板源码必须以 `get_template` 返回为准；不得编造 p 值、富集结果或统计结论。
```

### 3.3 深度辨析：Tool Calling vs. MCP vs. Skill

| 维度 | Tool Calling | MCP（Model Context Protocol） | Skill（`SKILL.md` 技能包） |
|---|---|---|---|
| **所属层次** | 大模型 API 原生协议 | 进程间 / 网络间工具通信协议（JSON-RPC 2.0） | 提示词与领域知识组织规范（Markdown + 脚本） |
| **解决的核心问题** | 让 LLM 能输出结构化的函数调用请求 | 解决 $M$ 个 Agent 对接 $N$ 个外部软件的重复适配问题 | 解决“有工具但不知道怎么按专业流程组合使用”以及上下文过载问题 |
| **加载方式** | 每次推理随 API 请求发送 | 启动时发现（或 `deferred` 按需拉取） | **严格两阶段懒加载**：启动只读 Frontmatter，命中任务才用 `read` 读正文 |
| **执行形态** | 输出 JSON 参数 | 运行外部进程 / HTTP 服务执行真实 I/O | 指导 LLM 按 SOP 编排多个内置工具或 MCP 工具 |
| **打个精准比方** | 神经元电信号 | 通用硬件接口（USB-C） | 资深员工入职后发的《岗位操作手册 + 工具脚本包》 |

---

## 4. 一句话复盘

> **没有 Tool Calling，大模型只能吐文字；没有 MCP，每个智能体都要为全世界软件重写适配器；没有 Skill，给大模型一把手术刀它也做不好一台手术。** 三者叠加，才构成了现代狭义智能体可无限扩展的能力底座。

---
**上一章**：[第三层：上下文与记忆层](./03-layer3-context-memory.md) | **下一章**：[第五层：执行与安全层](./05-layer5-execution-security.md)
