# 狭义的智能体相关知识：总体交互图谱、真实格式解析与五层源码实测

> **🌐 在线精美交互动画版（GitHub Pages）**：https://wangnianfei.github.io/narrow-ai-agent-guide/  
> 一份面向**具备大语言模型基础的进阶读者与开发者**的深度技术科普与实测项目。  
> 严格遵循**“先见森林（总体四向交互 + 五层接驳数据流 + 真实格式报文 + 动态演练），再看树木（五层本机源码深潜）”**的工程叙事逻辑——直接拆解本机真实安装的 **Pi v1.8.0、Codex、OpenClaw、Claude Code、Antigravity**，并附带 **3 套零第三方依赖、一键可运行的本地实测演示**。

![Pi 总体交互全景图](./assets/06-pi-overall-interaction.png)

---

## 核心认知定位（先划清边界）

1. **本文只讨论“狭义智能体（LLM-Native Agents）”**：即安装在电脑或云端、以大语言模型为唯一推理核心、通过调用工具替人完成任务的现代软件（如 **Pi、Codex、Claude Code、Antigravity、WorkBuddy、OpenClaw、Claude Cowork、Manus**）。
2. **脱离大模型，狭义智能体寸步难行**：拔掉大模型插头，留在本地电脑里的只是一副精密的 **Agent Harness（五层脚手架/外骨骼）**——包含界面、工具箱、循环驱动器与安全护栏，但自己无法自主推理下一步。
3. **在线交互网页特色（打开 [index.html](https://wangnianfei.github.io/narrow-ai-agent-guide/)）**：
   - **总体交互图 + 五层接驳总图**：一眼看懂四向外部世界分别接在哪一层、数据如何跨层流动；
   - **四向交互关系图 + 逐行格式化代码解析器**：点击/悬停 `JSONL` / `HTTPS JSON+SSE` / `YAML+MD (SKILL.md)` / `MCP JSON-RPC 2.0` 关键行实时联动解析；
   - **两个带 SVG 数据流动画的动态演练**：① **让 Pi 生成科研曲线图（9 步跨层动画 + 真跑出的高清曲线图）**；② **查上海明天天气（6 步外部互联网 Tool Calling 动画）**。

---

## 项目目录与阅读导航（从整体到局部）

### Part 0 & 1：先见森林 —— 总体交互、四向关系图与格式文件解析

| 文档 | 核心剖析内容 |
|---|---|
| [00-overall-interaction-and-formats.md](./docs/00-overall-interaction-and-formats.md) | **总体交互全景图**（Pi ↔ 人 / 大模型 / 本地软件 / 外部互联网）、**五层接驳与数据流总图**、4 张独立交互关系图，以及 JSON / JSONL / YAML / MD / SSE / JSON-RPC 2.0 真实格式逐行剖析 |

### Part 2：眼见为实 —— 3 套零依赖可运行实测实验（`demo/`）

全部采用**纯 Python 标准库、零第三方依赖、无需消耗 API Key 即可一键运行**：

```bash
# 实验 1（核心）：五层狭义智能体 + 真实 Stdio JSON-RPC 2.0 MCP Server + Skill 懒加载 + 沙盒拦截 + 上下文压缩
python3 demo/run_demo.py

# 实验 2（曲线图演练）：真实读取 sensor_decay.csv → 写出 plot_curve.py → 实跑产出高清阻尼衰减科研曲线图
python3 demo/run_curve_plot_demo.py

# 实验 3（外部联网查天气）：完整演示 Tool Schema → tool_use → MCP → Open-Meteo 天气 JSON 闭环（加 --live 可实时联网）
python3 demo/run_weather_demo.py
```

![Pi 实跑生成的阻尼振荡科研曲线图](./assets/demo-curve-output.png)

### Part 3：再看树木 —— 五层架构源码级深潜（本机实测）

| 章节 | 对应层级 | 核心剖析内容与实测对象 |
|---|---|---|
| [01-layer1-interface.md](./docs/01-layer1-interface.md) | **第一层：交互层** | CLI/TUI、AI IDE、职场桌面端、IM 远程机器人；Pi `@earendil-works/pi-tui` 单向事件流解耦 |
| [02-layer2-orchestration-loop.md](./docs/02-layer2-orchestration-loop.md) | **第二层：编排循环层** | Pi `agent-loop.js` 双层 `while` ReAct 循环源码、并行工具调用、`max_tokens` 截断保护、Codex `thread_spawn_edges` 子智能体 |
| [03-layer3-context-memory.md](./docs/03-layer3-context-memory.md) | **第三层：上下文与记忆层** | Pi `system-prompt.js` XML 分槽与 KV Cache 断点、`skills.js` 懒加载、`compaction.js` 压缩账本、**4 款智能体长短记忆实测对比** |
| [04-layer4-interfaces-mcp-skills.md](./docs/04-layer4-interfaces-mcp-skills.md) | **第四层：标准接口层** | `pi-ai` Tool Calling Wire Format、本机真实 `mcp.json`（Stdio + Streamable HTTP）、本机真实 `SKILL.md` 剖析 |
| [05-layer5-execution-security.md](./docs/05-layer5-execution-security.md) | **第五层：执行与安全层** | Pi `bash.js` 进程组强杀与 `50KB/2000行` 截断、`project-trust.js`、OS 内核沙盒、QuickJS WASM 微沙盒、分级 HITL 审批 |
| [06-wechat-article-draft.md](./docs/06-wechat-article-draft.md) | **公众号科普长文成稿** | 可直接排版发布或拆分为上下篇的深度科普长文 |

### 第二篇幅（差异篇）：同输入、同模型下的五大智能体实测与架构分水岭

- **交互式对比网页**：[`part2.html`](./part2.html)（在线访问 `part2.html`，与 `index.html` 顶部/底部双向导航）
- **深度分析长文**：[07-agent-harness-comparison.md](./docs/07-agent-harness-comparison.md)
- **可复现最小测试靶标**：[`demo/harness_bench/`](./demo/harness_bench/)（`python3 demo/harness_bench/run_bench.py` 一键准备 5 个独立目录，对比 **Pi v1.9.1、OpenClaw 2026、Claude Code 2.1、Codex 0.175、Antigravity 1.5**，含 Pi vs OpenClaw 同跑 `deepseek/deepseek-flash` 严格控制变量实测）

### 全套高清图谱清单（`assets/`）

- [`00-hero-ecosystem-banner.jpg`](./assets/00-hero-ecosystem-banner.jpg) — Pi 四向交互等距概念主图（Gemini 生成）
- [`06-pi-overall-interaction.png`](./assets/06-pi-overall-interaction.png) — **总体交互全景图**（Pi ↔ 人/大模型/本地/互联网 + 底层格式）
- [`11-layer-dataflow-map.png`](./assets/11-layer-dataflow-map.png) — **五层接驳与跨层数据流总图**
- [`07-interaction-human.png`](./assets/07-interaction-human.png) — 交互图 ①：Agent ↔ 人（TUI + JSONL 会话树）
- [`08-interaction-llm.png`](./assets/08-interaction-llm.png) — 交互图 ②：Agent ↔ 大模型（HTTPS JSON + SSE）
- [`09-interaction-local.png`](./assets/09-interaction-local.png) — 交互图 ③：Agent ↔ 本地数据与软件（YAML+MD / Pipe / Stdio MCP）
- [`10-interaction-internet.png`](./assets/10-interaction-internet.png) — 交互图 ④：Agent ↔ 外部互联网（远程 MCP / REST API）
- [`demo-curve-output.png`](./assets/demo-curve-output.png) — 演练实跑产物：阻尼振荡传感器衰减科研曲线图
- [`01-five-layer-architecture.png`](./assets/01-five-layer-architecture.png) ～ [`05-security-defense-layers.png`](./assets/05-security-defense-layers.png) — 五层架构源码级细部图谱

---

## 本机实测数据安全声明

本项目引用的所有本地源码、配置文件与运行抓包均已严格核查与脱敏，**不包含任何 API Key、OAuth Token、私有业务数据或个人隐私路径**。
