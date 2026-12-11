# 扒开 Claude Code、Pi、Codex、反重力的底裤：狭义智能体的五层真实架构与源码实测

> **阅读提示**：本文不是泛泛而谈“AI 智能体像人类助手”的入门比喻贴，而是面向**具备一定大语言模型基础的进阶读者**的硬核拆解。我们直接翻开了本机真实安装的 **Pi v1.8.0、Codex、OpenClaw、Claude Code、Antigravity（反重力）** 的源码、配置和数据库，并附带了一套零依赖可运行的 Python 复现实验。

---

## 一、先破除一个最常见的认知误区：狭义智能体离开大模型还能转吗？

很多人对智能体（Agent）的第一直觉是：“它就是一个极好的沟通渠道，一边连着人和大模型，一边连着我本地电脑的软件和数据。”

这个直觉在**工程形态**上非常敏锐，但要讲准本质，必须先把**广义智能体**和**狭义智能体**切开：
- **广义智能体**比大模型早诞生几十年（空调恒温器、扫地机器人、AlphaGo、自动驾驶），它们靠规则、搜索或强化学习也能跑“感知→决策→执行→修正”闭环；
- **狭义智能体**——也就是我们今天装在电脑里的 **Pi、Codex、Claude Code、Antigravity（反重力）、WorkBuddy、OpenClaw**——**彻底寄生于大模型之上**。

**拔掉大模型的插头，装在你电脑里的这些软件当场就会“瘫痪”，连一步自主任务都完不成。**

因为本地安装的程序本体，本质上是一个 **Agent Harness（智能体脚手架/外骨骼）**。但千万别小看这个“壳”：把同一个顶级大模型放进糟糕的外壳里，它会像人工智障；放进顶级的五层架构外壳里，它的生产力会被放大到 120%。

![狭义智能体五层架构全景图](../assets/01-five-layer-architecture.png)

如果把市面上所有狭义智能体（无论是命令行派 Pi/Claude Code/Codex、IDE 派 Antigravity/Cursor、职场桌面派 WorkBuddy/Claude Cowork，还是 IM 派 OpenClaw、云端派 Manus）剥掉皮肤，它们的底层几乎全部收敛到了同一套**五层架构**。

---

## 二、第一层：交互层（CLI、IDE、桌面端、IM 只是不同皮肤）

以本机开源架构极其干净的 **Pi v1.8.0**（`~/.pi/agent/install/releases/1.8.0/node_modules/@earendil-works/`）为例，它直接把终端界面独立拆成了一个完全不知道大模型存在的包 `@earendil-works/pi-tui`，而核心循环 `@earendil-works/pi-agent-core` 只负责向外发射标准事件：

- `agent_start` / `turn_start` / `message_update` / `tool_execution_start` / `tool_execution_end` / `agent_end`

**这种事件解耦设计的威力在于**：同一颗内核，换一套事件订阅器就能同时长出 CLI 终端、IDE Diff 面板、WorkBuddy 式的办公任务卡片，或是 OpenClaw 式的远程聊天机器人。真正决定交互层上限的不是皮肤，而是三个隐形机制：**工具专属渲染器（把 JSON 变成彩色 Diff）、中途纠偏（Steering）和非阻塞式权限审批弹窗**。

---

## 三、第二层：编排循环层（ReAct 源码、规划与子智能体）

所谓“自主思考与纠错闭环”，在代码里既不是玄学，也不是什么独立模型，而是一个**由大模型 `stopReason` 驱动的双层 `while` 循环**。

直接看本机 Pi 的 `@earendil-works/pi-agent-core/dist/agent-loop.js`（第 84–213 行）：
- **内层 `while (hasMoreToolCalls || pendingMessages.length > 0)`**：
  1. 调大模型流式生成 `message`；
  2. 提取 `message.content.filter(c => c.type === "toolCall")`；
  3. **高阶防呆细节**：如果 `message.stopReason === "length"`（回复撞上输出上限被截断），绝不执行可能残缺的 JSON 参数，直接调用 `failToolCallsFromTruncatedMessage()` 把报错喂回模型要求重试；
  4. 否则通过 `executeToolCalls()` 用 `Promise.all` **并发执行**工具（同文件写操作走串行锁），把结果或 `stderr` 报错堆栈追加进 `currentContext.messages`，进入下一轮推理；
  5. 只要模型不再发 `toolCall`（返回 `stopReason === "stop"`），内层循环结束。
- **外层 `while (true)`**：内层停下时检查有没有排队中的后续任务（`getFollowUpMessages`），有则续跑，无则完工。

![ReAct 双层循环与子智能体分治](../assets/02-react-loop-sequence.png)

### 任务规划与子智能体在代码里长什么样？
- **任务规划**并非神秘模块：轻量派（Claude Code、Antigravity）直接给模型配一个“更新待办清单”工具，把计划显式钉在上下文末尾对抗遗忘；重量派（如本机实测的 Codex）则直接用 `~/.codex/goals_1.sqlite` 和 `queue_1.sqlite` 持久化目标状态机。
- **子智能体（Subagent）**的代码本质极其优雅：**就是把 `runAgentLoop()` 包装成父智能体的一个普通工具**。当主任务需要翻查 50 个文件时，派子智能体在**全新的独立上下文**里消耗 8 万 Token 干脏活，最后只把 300 字精炼结论作为 `toolResult` 回传，主脑丝毫不受污染。查看本机 `~/.codex/state_5.sqlite`，甚至能直接看到记录父子派生拓扑的 `thread_spawn_edges` 表。

---

## 四、第三层：上下文与记忆层（现代 Agent 最核心的工程壁垒）

大语言模型在 API 层面是完全**无状态**的。跑长程任务时，最大的敌人叫**上下文腐烂（Context Rot）**——信息越堆越多、注意力被废话稀释、模型越聊越笨、费用指数飙升。

![上下文拼装、懒加载、压缩与四款智能体记忆对比](../assets/03-context-memory-pipeline.png)

扒开本机四款智能体，能看到全行业已经收敛出四套硬核工程手法：

1. **XML 分槽拼装 + 死守 KV Cache 前缀**
   在 Pi 的 `core/system-prompt.js` 中，系统提示词按 `preamble` → `<tools>` → `<rules>` → `<project_context>` → `<skills>` → `<cwd>` 从静态到动态排列；在 `pi-ai/dist/api/anthropic-messages.js`（L1433）里，程序精准地把 `cache_control` 断点打在**最后一个工具定义末尾**。只要静态前缀字节不动，大模型推理端直接命中 KV Cache，响应提速且输入费用直降 **75%～90%**。
2. **两阶段渐进式懒加载（Progressive Disclosure）**
   装了 30 个 Skills 不能全塞进 Prompt。Pi 的 `core/skills.js` 启动时**只解析 `SKILL.md` 顶部的 YAML Frontmatter（`name` + `description`）**，甚至专门写了一个 `copyString` 避免 V8 引擎把整篇文件锁在内存里；注入 Prompt 的只有 `<available_skills>` 目录卡片，正文直到模型匹配到任务后，才自己调用 `read` 工具按需读入。
3. **三段式自动压缩（Compaction）与文件账本**
   在 Pi 的 `compaction/compaction.js` 中，触发公式写得明明白白：
   - `reserveTokens = 16384`，`keepRecentTokens = 20000`；
   - 当 `contextTokens > contextWindow - 16384` 时，把早期对话浓缩成交接备忘录，**保留最近 20K Token 原始热对话**，同时用确定性代码抽出 `<read-files>` 和 `<modified-files>` 账本附在摘要尾部，确保压缩后依然记得改过哪些文件。
4. **长短期记忆存储：四款本机智能体的真实流派分化**
   - **Pi** (`~/.pi/agent/sessions/*.jsonl`)：极简 JSONL 对话树（带 `id`/`parentId`，支持分叉回溯）；
   - **OpenClaw** (`~/.openclaw/workspace/`)：全套 Git 可版本化的 Markdown 记忆工作区（`SOUL.md`、`IDENTITY.md`、`USER.md`、`AGENTS.md`、`DREAMS.md`、`memory/`），人类随时可打开直接纠偏；
   - **Codex** (`~/.codex/memories_1.sqlite`)：关系型 SQLite 数据库 + 两阶段后台巩固流水线（`stage1_outputs` → `consolidation_progress`）；
   - **Claude Code** (`~/.claude/`)：按代码仓库强隔离会话 JSONL + 项目级 `CLAUDE.md` 规范。

---

## 五、第四层：标准接口层（Tool Calling、MCP 与 Skill 到底啥关系？）

这三个词在坊间经常被混为一谈，其实它们处于完全不同的层次，缺一不可：

![Tool Calling、MCP 协议与 Skills 黄金三角](../assets/04-mcp-vs-skills-architecture.png)

1. **Tool Calling（大模型 API 原生协议）**：把工具定义转成 JSON Schema（如 Pi `read.js` 的 `{path, offset, limit}`），由模型输出 `stop_reason: "tool_use"` 声明调用意图，Agent 执行后紧跟着回填匹配 `tool_use_id` 的 `tool_result`。
2. **MCP（Model Context Protocol，工具通信协议）**：本质是跑在 **Stdio 子进程管道** 或 **Streamable HTTP** 之上的 **JSON-RPC 2.0 协议**。
   看看本机真实生效的 `~/.pi/agent/mcp.json`（仅 15 行，同时包含两种传输方式）：
   ```json
   {
     "mcpServers": {
       "plotcase": {
         "url": "http://127.0.0.1:17890/mcp",
         "exposure": "direct"
       },
       "top-journal-figures": {
         "command": "node",
         "args": ["/Applications/顶刊美图社.app/Contents/Resources/app/mcp-server/server.js"],
         "exposure": "direct"
       }
     }
   }
   ```
   Pi 启动时通过 `@earendil-works/pi-mcp` 完成 `initialize` → `tools/list` 握手，给工具自动加上 `mcp__<server>__<tool>` 命名空间，翻译成标准 Tool Calling Schema 喂给模型。**对大模型来说，它根本不知道底层是本地函数还是 MCP 进程。** Pi 甚至还为 MCP 设计了 4 种暴露模式（`direct` / `deferred` / `codemode` / `hidden`）进一步省 Token。
3. **Skill（`SKILL.md`，专业经验 SOP 手册）**：MCP 给了你“插上外部软件的插头”，Skill 则教会大模型“按行业专家的规矩组合使用这些工具”。本机 `~/.agents/skills/top-journal-figures/SKILL.md` 只有 37 行，却清晰规定了：先 `preview_data` 看数据 → 再 `recommend_templates_by_data` 选模板 → 再 `get_template` 取完整 R 代码 → 本地改编且严禁编造统计结论。

---

## 六、第五层：执行与安全层（绝不要靠 Prompt 守安全）

大模型是概率模型，且天然容易遭受**间接提示词注入**（比如读一篇暗藏恶意指令的网页或陌生仓库 README）。因此，成熟的狭义智能体在第五层普遍布下了**四重纵深防线**：

![第五层执行安全与四重防线](../assets/05-security-defense-layers.png)

1. **项目信任闸门**：Pi 的 `project-trust.js` 在进入陌生目录前强制询问是否信任，无 UI 后台模式默认 `Fail-Closed`（返回 `false`），防止自动加载恶意扩展。
2. **人在回路审批（HITL）与守门模型**：L0 只读放行，L2 删文件/联网/`git push` 强制挂起审批；命令中出现 `$(...)`、`$VAR`、`eval` 时自动禁用前缀白名单；Codex 甚至在 `state_5.sqlite` 里记录了 `guardian_review_feedback` 守门审查机制。
3. **OS 内核沙盒 & WASM 微沙盒**：通过 macOS Seatbelt / Linux 容器在内核层面锁死工作区白名单与断网策略（越权直接内核报 `Operation not permitted`）；Pi 还引入了基于 `quickjs-wasi` 的 `pi-codemode`，把轻量脚本放进无宿主权限的 WASM 微沙盒里执行。
4. **进程树强杀、文件写锁与输出截断**：Pi 的 `bash.js` 用 `detached: true` 给每条命令建独立进程组，超时按负 PID（`kill(-pid)`）杀整棵进程树防僵尸进程；用 `file-mutation-queue.js` 对同文件并发写串行加锁；用 `truncate.js` 把回传模型的单次输出硬性截断在 **2000 行 / 50KB** 以内（完整日志溢写落盘）。

---

## 七、眼见为实：280 行零依赖代码一键跑通完整五层架构

为了避免“纸上谈兵”，本项目的 `demo/` 目录附带了一套**零第三方依赖、不花一分钱 API 费**的纯 Python 实测工程：
- `demo/mock_mcp_server.py`：真实的 JSON-RPC 2.0 Stdio MCP Server；
- `demo/mini_agent.py`：完整实现五层架构的极简狭义智能体内核；
- `demo/skills/data-audit/SKILL.md`：符合规范的教学 Skill；
- `demo/run_demo.py`：一键跑完 **MCP 握手 → Skill 懒加载 → MCP 调用 → 越权访问 `/etc/passwd` 被沙盒拦截 → `write_file` 触发人工审批 → 上下文自动 Compaction 压缩** 全链路，完整原始抓包见 [`demo/sample_trace.md`](../demo/sample_trace.md)。

---

## 八、写在最后

回到开头的问题：狭义智能体到底是什么？

它不是神奇的新物种，而是一套**以大语言模型为唯一推理核心、用确定性软件工程包裹不确定性智能的精密五层系统**——交互层决定人机带宽，循环层提供自治韧性，上下文与记忆层决定智商与成本，标准接口层打开生态边界，执行与安全层守住现实世界的底线。

看懂了这五层，以后不管市面上再冒出多少新名字的 Agent，你打开它的配置目录翻三分钟，就能一眼看透它的底色。
