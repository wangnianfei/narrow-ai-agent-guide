# 狭义的智能体相关知识：从五层架构到本机源码实测

> **🌐 在线精美图文交互版（GitHub Pages）**：https://wangnianfei.github.io/narrow-ai-agent-guide/  
> 一份面向**具备大语言模型基础的进阶读者与开发者**的深度技术科普与实测项目。  
> 不空谈玄虚比喻——直接拆解本机真实安装的 **Pi v1.8.0、Codex、OpenClaw、Claude Code、Antigravity** 源码与配置，并附带一套**零外部依赖、可离线一键复现的“五层狭义智能体 + 真实 JSON-RPC 2.0 MCP Server”实验代码**。

![狭义智能体五层架构全景图](./assets/01-five-layer-architecture.png)

---

## 核心认知定位（先划清边界）

1. **本文只讨论“狭义智能体（LLM-Native Agents）”**：即安装在电脑或云端、以大语言模型为唯一推理核心、通过调用工具替人完成任务的现代软件（如 **Pi、Codex、Claude Code、Antigravity、WorkBuddy、OpenClaw、Claude Cowork、Manus**）。
2. **脱离大模型，狭义智能体寸步难行**：拔掉大模型插头，留在本地电脑里的只是一副装备精良的 **Agent Harness（智能体脚手架/外骨骼）**——包含界面、工具箱、循环驱动器和安全护栏，但自己无法完成任何一步自主推理。
3. **外壳为什么决定 120% 的战力？**：同一个大模型，装在不同的“五层架构外壳”里表现天差地别。真正拉开代差的，是**编排循环、上下文工程、标准接口生态与执行安全沙盒**。

---

## 项目目录与阅读导航

### 一、五层架构深度拆解（含本机源码与实测配置）

| 章节 | 对应层级 | 核心剖析内容与实测对象 |
|---|---|---|
| [01-layer1-interface.md](./docs/01-layer1-interface.md) | **第一层：交互层** | CLI/TUI、AI IDE、职场桌面端、IM 远程机器人四大门派；拆解 Pi 的 `@earendil-works/pi-tui` 与单向事件流解耦设计 |
| [02-layer2-orchestration-loop.md](./docs/02-layer2-orchestration-loop.md) | **第二层：编排循环层** | 逐行读 Pi `agent-loop.js` 双层 `while` ReAct 循环源码、并行工具调用、`max_tokens` 截断保护、任务规划与子智能体派生（Codex `thread_spawn_edges`） |
| [03-layer3-context-memory.md](./docs/03-layer3-context-memory.md) | **第三层：上下文与记忆层** | Pi `system-prompt.js` XML 分槽拼装与 KV Cache 前缀优化；`skills.js` 懒加载；`compaction.js` 压缩阈值与文件账本；**Pi / OpenClaw / Codex / Claude Code 四款智能体长短记忆存储实测对比** |
| [04-layer4-interfaces-mcp-skills.md](./docs/04-layer4-interfaces-mcp-skills.md) | **第四层：标准接口层** | `pi-ai` Tool Calling Wire Format 源码；MCP JSON-RPC 2.0 协议与本机真实 `mcp.json`（同时涵盖 Stdio 与 Streamable HTTP）；本机真实 `SKILL.md` 全景解剖与三者辨析 |
| [05-layer5-execution-security.md](./docs/05-layer5-execution-security.md) | **第五层：执行与安全层** | Pi `bash.js` 进程组管控与 `50KB/2000行` 截断；`project-trust.js` 信任闸门；OS 内核沙盒；QuickJS WASM 沙箱；分级人工审批（HITL） |

### 二、公众号深度科普成稿

- [06-wechat-article-draft.md](./docs/06-wechat-article-draft.md)：整合全部五层架构、本机实测证据与图表索引的微信公众号长文成稿，可直接排版发布或按系列拆成上下篇。

### 三、零依赖可运行实测实验（`demo/`）

为了让你亲眼看到五层架构如何在代码层面咬合运转，我们在 [`demo/`](./demo/) 目录下写了一套**纯 Python 标准库、零第三方依赖、无需消耗 API Key 即可跑通**的完整实验：

```text
demo/
├── mini_agent.py        # 完整实现五层架构的极简狭义智能体（含 ReAct 循环、懒加载、压缩、审批）
├── mock_mcp_server.py   # 真正的 JSON-RPC 2.0 Stdio MCP Server（支持 initialize / tools/list / tools/call）
├── skills/
│   └── data-audit/
│       └── SKILL.md     # 遵循 Agent Skills 规范的教学技能文件
├── run_demo.py          # 一键复现全链路实验：握手 → 懒加载 Skill → 调 MCP → 触发安全审批 → 触发上下文压缩
└── sample_trace.md      # 实际运行捕获的完整报文 Trace（可直接作为文章实测素材）
```

**一键运行实测：**
```bash
python3 demo/run_demo.py
```

### 四、高清架构图谱（`assets/`）

所有图谱均提供矢量源码（`.svg`）与高清位图（`.png`，适配公众号与 Markdown 双场景）：

- [`01-five-layer-architecture.png`](./assets/01-five-layer-architecture.png) — 狭义智能体五层架构全景图（含 Pi 源码包映射）
- [`02-react-loop-sequence.png`](./assets/02-react-loop-sequence.png) — ReAct 双层 `while` 循环与并行工具调用时序图
- [`03-context-memory-pipeline.png`](./assets/03-context-memory-pipeline.png) — 上下文拼装、渐进式懒加载、压缩与四款智能体记忆对比图
- [`04-mcp-vs-skills-architecture.png`](./assets/04-mcp-vs-skills-architecture.png) — Tool Calling、MCP 协议与 Skills 协作链路图
- [`05-security-defense-layers.png`](./assets/05-security-defense-layers.png) — 第五层执行与四重纵深安全防线图

---

## 本机实测数据安全声明

本项目引用的所有本地源码与配置（Pi v1.8.0、`mcp.json`、`SKILL.md`、Codex SQLite 表名、OpenClaw 目录结构）均已严格核查，**不包含任何 API Key、OAuth Token、私有业务数据或个人隐私内容**。
