# 第一层：交互层（Interface Layer）—— CLI、IDE、桌面端与 IM 入口

> **核心结论**：交互层只是狭义智能体的“皮肤与神经末梢”，它不产生推理智能，却决定了**人机带宽、上下文采集方式、人工干预（Steering/Approval）的效率**以及产品的目标人群。

![狭义智能体五层架构全景图](../assets/01-five-layer-architecture.png)

---

## 1. 四种主流交互形态的工程本质

很多人容易把“智能体长什么样”和“智能体怎么工作”混为一谈。在工程实现上，**交互层与内核（Agent Loop）通常是彻底解耦的**——同一个内核可以同时长出 CLI、IDE 插件、桌面 GUI 和聊天机器人四种外壳。

| 交互形态 | 代表产品（含本机实测对象） | 输入/输出通道 | 人机协同模式 | 典型优势与局限 |
|---|---|---|---|---|
| **CLI / TUI（命令行终端）** | **Pi**、**Claude Code**、**Codex CLI**、**Antigravity CLI (`agy`)** | 标准输入输出（stdin/stdout）、ANSI 终端渲染 | 高频贴身对话、快捷键打断（Steering）、Diff 审查 | **优势**：离 Shell 和文件系统最近，零 UI 开销，可脚本化/管道化；**局限**：缺乏原生富媒体排版与多面板视图 |
| **AI IDE / 编程工作台** | **Antigravity IDE**、**Cursor**、**Windsurf**、**Trae** | 编辑器 AST/光标/选区状态、可视化文件树与 Diff 视图 | 边看代码边审批，支持多 Agent 并行工作区与实时预览 | **优势**：天然捕获用户当前打开的文件、行号、诊断报错（LSP）；**局限**：重度绑定开发场景，非程序员上手门槛高 |
| **职场桌面端（Desktop Workbench）** | **WorkBuddy**、**Claude Cowork** | 授权本地目录、文件拖拽、富文本/PPT/Excel/网页预览 | 任务卡片化、后台多任务并行、面向“成品交付”验收 | **优势**：隐藏终端与代码细节，面向白领和业务人员；**局限**：极客级底层可定制性通常弱于 CLI |
| **IM / 远程异步入口** | **OpenClaw**（接入飞书/Telegram/Slack/WhatsApp） | 聊天消息流 + Webhook / 长连接网关 | 移动端远程派活、定时巡检（Cron）、长程异步回报 | **优势**：打破桌面物理限制，7×24 运转；**局限**：单次审批与复杂 Diff 审查不如桌面/IDE 直观 |

---

## 2. 本机实测拆解：什么是 CLI/TUI？看 Pi 的 `pi-tui` 包

在许多人的印象里，CLI 就是简陋的黑框白字，但现代 CLI 智能体实际上内置了一套**完整的终端 UI 渲染引擎（TUI）**。

在本机安装的 **Pi v1.8.0**（路径：`~/.pi/agent/install/releases/1.8.0/node_modules/@earendil-works/`）中，作者把交互层彻底独立成了一个单独的 npm 包 `@earendil-works/pi-tui`，与核心循环 `@earendil-works/pi-agent-core` 完全分离：

```text
@earendil-works/
├── pi-tui/               # 第一层：纯交互渲染引擎（完全不知道大模型和工具的存在）
│   └── dist/
│       ├── tui.js                  # 终端主渲染循环与脏区重绘
│       ├── stdin-buffer.js         # 原始键盘输入缓冲与转义序列解析
│       ├── keybindings.js          # 快捷键映射（打断/撤回/切换模型）
│       ├── terminal-image.js       # 终端内联图片渲染（Kitty/iTerm2 协议）
│       └── components/
│           ├── editor.js           # 多行输入框组件
│           ├── markdown.js         # 流式 Markdown + 代码高亮渲染
│           ├── select-list.js      # 权限确认/模型选择交互列表
│           └── scroll-view.js      # 可滚动历史视图
├── pi-agent-core/        # 第二层：ReAct 循环与事件流（通过 EventStream 向外吐事件）
├── pi-coding-agent/      # 第三/四/五层：提示词、压缩、Skills、工具与信任机制
├── pi-mcp/               # 第四层：MCP 协议客户端与传输层
└── pi-ai/                # 第四层：多厂商 LLM 统一适配与 Tool Calling 协议转换
```

### 交互层和内核怎么通信？——单向事件流（Event-Driven）

翻开 `@earendil-works/pi-agent-core/dist/agent-loop.js`，你会看到内核**从不直接写死 `console.log` 或操作界面**，而是对外发射标准化的生命周期事件：

```js
// 来源：@earendil-works/pi-agent-core/dist/agent-loop.js（节选）
await emit({ type: "agent_start" });
await emit({ type: "turn_start" });
// 流式生成中实时推送局部增量：
await emit({ type: "message_update", assistantMessageEvent: event, message: { ...partialMessage } });
// 工具开始与结束执行：
await emit({ type: "tool_execution_start", toolCallId: toolCall.id, toolName: toolCall.name, args: toolCall.arguments });
await emit({ type: "tool_execution_end", ... });
await emit({ type: "turn_end", message, toolResults });
await emit({ type: "agent_end", messages: newMessages });
```

**为什么这个设计极其关键？**
因为只要内核只依赖 `emit(event)` 和回调钩子（例如 `getSteeringMessages()`、`ctx.ui.select()`），同一套 Agent 内核就能无缝接入：
- **TUI 终端**：订阅事件并用 ANSI 转义符局部刷新屏幕；
- **IDE / 桌面端**：通过 RPC / WebSocket 把同一套 JSON 事件流推给 Electron / Web 前端渲染成卡片；
- **IM 机器人**：把 `tool_execution_start` 折叠成“正在查询数据…”，只把最终 `agent_end` 推送到微信/飞书。

---

## 3. 交互层隐藏的三个“高阶能力”

判断一个智能体的交互层做得专不专业，不是看配色好不好看，而是看这三个工程能力：

1. **流式渲染与工具折叠（Streaming & Tool Renderers）**
   在 Pi 中，每个内置工具都有独立的渲染器（`core/tools/renderers/{bash,edit,read,write,grep}.js`）：`edit` 渲染为彩色 Unified Diff，`bash` 渲染为实时滚动的尾部输出窗口，而不是把 5 万字原始 JSON 砸在用户脸上。
2. **中途纠偏（Steering / Mid-flight Interruption）**
   当智能体正在跑第 7 轮工具调用时，用户发现它方向偏了，不需要硬杀进程。Pi 的 `agent-loop.js` 在每轮循环间隙都会轮询 `config.getSteeringMessages()`——你在它干活时敲下的新指令，会在下一轮思考前被优雅地注入上下文。
3. **非阻塞式审批弹窗（Permission UI Hook）**
   当第五层安全边界拦下高危操作（如加载不信任目录、执行删除命令）时，内核通过类似 `ctx.ui.select(..., { blockedKind: "permission" })` 的抽象接口挂起当前 `Promise`，等用户在交互层点击“允许/拒绝”后再恢复循环。

---

## 4. 一句话复盘

> 交互层解决的不是“AI 聪不聪明”，而是**如何以最低摩擦把人的意图和中途纠偏送进循环、把高密度的工具执行过程可视化地反馈给人类**。把 UI 与内核解耦为标准事件流，是现代狭义智能体得以同时衍生出 CLI、IDE、桌面端与 IM 多形态的架构前提。

---
**下一章**：[第二层：编排循环层（ReAct 源码、任务规划与子智能体）](./02-layer2-orchestration-loop.md)
