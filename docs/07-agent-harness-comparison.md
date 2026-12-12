# 第二篇（差异篇）：同输入、同模型，换个智能体结果会不同吗？—— 五大本机 Agent 实测与架构分水岭

> **配套交互式网页**：打开项目根目录下的 [`part2.html`](../part2.html)（与第一篇 [`index.html`](../index.html) 无缝双向切换）。  
> **可复现最小实验集**：[`demo/harness_bench/`](../demo/harness_bench/)（`scores.csv`、`calc.py`、`run_bench.py`）。

---

## 一、核心命题：为什么“固定输入 + 固定模型”，换个 Harness 结果仍必然不同？

大语言模型最终端到你面前的输出，由四个变量共同决定：

$$\text{Output} = f(\text{Model},\; \text{Params},\; \text{Harness},\; \text{UserInput})$$

即便把 **Model**、**Params** 与 **UserInput** 全部锁死，**外层 Agent Harness（脚手架）** 依然会在模型推理前与推理中施加五道决定性的“折射”：

1. **System Prompt 与认知/记忆注入**：从几千字符到两万多 Token 不等，直接改写模型的角色定位、审慎度与输出习惯；
2. **Tool Surface（工具粒度与命名）**：默认 4 个极简工具、26 个精细工程工具，还是 60 个懒加载全栈工具，会直接改变模型的动作序列；
3. **执行范式**：传统 Direct JSON Tool Calling、OpenClaw 的程序化 **Code Mode Bridge**，还是 Codex 的 **freeform `apply_patch` + `unified_exec`**；
4. **L5 安全护栏的运行时反馈**：沙盒/路径边界拦截后回填给模型的报错信息，会在下一轮 ReAct 里迫使模型切换完全不同的执行路径；
5. **通信与输出契约**：如 Codex 的行动前进度解说（Commentary）、Antigravity 的 `file://` 可点击行号链接、Claude Code 的 1 小时前缀缓存。

---

## 二、极简控制变量实测靶标

我们在 5 个完全隔离的目录里放入相同的两份极简文件，发送一字不差的同一句中文 Prompt：

> `请检查当前目录下的 scores.csv 和 calc.py，找出并修复 calc.py 里的计算 bug，运行验证后用中文给我一份简洁的修复结论（包含正确结果）。`

- `scores.csv`（6 行，故意埋下 2 处机关：`3,Charlie,` 空值与 `5,Evan,-10` 负分语义歧义）
- `calc.py`（16 行，原代码把 `count += 1` 写在判空之前导致错算为 `52.00`，且缺少除零保护）

---

## 三、实验组 A（严格控制变量）：Pi v1.9.1 vs OpenClaw 2026.12.8（同跑 `deepseek/deepseek-flash`）

本机中 Pi 与 OpenClaw 均接入了同一个 DeepSeek 模型，我们将两者同时锁定 `--model deepseek/deepseek-flash --thinking off`：

| 对比维度 | Pi v1.9.1 | OpenClaw 2026.12.8 | 架构差异根源 |
|---|---|---|---|
| **底层模型** | `deepseek/deepseek-flash` | `deepseek/deepseek-flash` | **100% 同一大脑** |
| **执行范式** | Direct JSON Tool Calling（5 轮，4 工具调用） | **`codeModeEngaged: true`**（4 轮，`bridgeCalls: 6` ⇒ 9 次工具调用） | OpenClaw 自动启用程序化代码桥接批处理 |
| **调用工具** | `bash`×3、`write`×1 | `read`、`exec`、`write` | Pi 无默认 `ls/glob` 且规则明示用 `bash`；OpenClaw Shell 名为 `exec` |
| **未缓存 Input Token** | **6,431**（首轮 5,454；System Prompt 仅 3,644 字符） | **9,922**（总 Token 36,928 vs Pi 31,244） | OpenClaw 额外加载 14.5KB 认知工作区（`SOUL/IDENTITY/USER/AGENTS/DREAMS.md`）+ Code Mode 契约 |
| **耗时与费用** | **14s** · `$0.00328` | **92s** · `$0.00405` | OpenClaw 需启动插件 spawn broker 与本机配置的 MCP 服务 |
| **修复代码与边界策略** | `row.get("score")` + `try/except ValueError`；`count==0` 返回 `0.0` | `row["score"]` 无 `ValueError` 捕获；`count==0` **抛出 `ValueError`** | 同大脑写出了完全不同的异常防御策略 |
| **汇报风格与审慎度** | 633 字，带修复前后对比表，**主动预警 Evan `-10` 的业务口径歧义（65.00 vs 90.00）** | 524 字，对话叙述体，直接定论 `65.00`，未提 `-10` 争议 | Harness 上下文密度与提示风格重塑了输出倾向 |

---

## 四、实验组 B：五大本机智能体全景横评

进一步将同一测试目录与同一句 Prompt 交给 Claude Code、Codex 与 Antigravity（各自默认模型）实跑：

| 智能体 & 版本 | 实测模型 | 注册工具面 | 实测动作链 | 上下文/Token 特征 | 算出结果 | 鲜明架构印记 |
|---|---|---|---|---|---|---|
| **Pi v1.9.1** | `deepseek-flash` | 默认 4 工具 | `bash`×2 → `write` → `bash` | 首轮 **5,454**（14s） | `65.00`（提示 `90.00`） | 极致轻量、XML 可增量 Diff、KV Cache 命中率高 |
| **OpenClaw 2026** | `deepseek-flash` | 全工具 + Code Mode | 4 轮 `bridgeCalls(6)` ⇒ 9 次 `read/exec/write` | 未缓存 **9,922**（92s） | `65.00` | 多通道网关、Code Mode、14.5KB 显式人格工作区 |
| **Claude Code 2.1** | `claude-opus-5-5` | **26 工具** + 19 Skills + 6 Subagents | `Bash` → `Bash`(被拒!) → `Edit` → `Bash` | 首轮 **21,327**（1h 缓存，18.5s） | **`90.00`** | **L5 拦截 `cp /tmp/calc.py.bak` 迫使模型切回 `Edit`**；引用行号 `calc.py:9-23` |
| **Codex 0.175** | `gpt-5.6-luna` | `unified_exec` + `apply_patch` | `zsh` → `zsh(git/rg)` → `apply_patch` → `zsh(assert)` | 总 Input **67,366** / Cached 52,224（47s） | **`90.00`** | Rust 原生、WebSockets 优先、**每步行动前发进度解说**、自动写 `assert` 校验、终稿仅 108 字 |
| **Antigravity 1.5** | Gemini（默认） | **60 注册工具**（懒加载） | `read_file`×2 → `run_command` → `edit_file` → `run_command` → `read_file` | 首轮 **10,538**（35.8s） | **`90.00`** | 60 工具懒加载省一半首轮税、**跨会话 Brain 目录物理隔离（13ms 阻断）**、强制 `file://` 行号链接 |

---

## 五、五大智能体的 6 大底层架构分水岭（本机源码与配置实证）

1. **Runtime 与进程拓扑**：Pi 单进程微内核 CLI；OpenClaw 常驻 Gateway 守护进程（Port 18789）+ 25+ IM 通道；Claude Code 单文件 Mach-O 原生二进制 + `/tmp/cc-socks/` Unix Socket；Codex Rust 原生二进制 + `app-server-daemon`；Antigravity CLI/IDE/Remote/ACP 四位一体原生平台。
2. **System Prompt 与首轮上下文税**：从 Pi 的 3.6KB（5.4K tok）到 Antigravity 60 工具懒加载（10.5K tok），再到 Claude Code 全家桶（21.3K tok，靠 1h Ephemeral Cache 摊薄）；Codex 更在 `~/.codex/models_cache.json` 中实现了**云端按模型下发 Harness 能力开关**（`apply_patch_tool_type: freeform`、`shell_type: unified_exec`、`truncation_policy`）。
3. **Tool Surface 与编辑范式**：Pi 靠 4 工具 + Bash 兜底；OpenClaw 引入 Code Mode 桥接；Claude Code 走 26 专用强类型工具；Codex 走 freeform `apply_patch` + `unified_exec`；Antigravity 集成浏览器控制与 Python `run_workflow` 编排。
4. **网络传输与对话通道**：Codex 默认 WebSockets 优先（失败再降级 HTTPS）+ 显式 Pre-Action Commentary 进度通道；Claude Code 支持 1h 缓存与跨终端后台 attach；Antigravity 强制可点击 `file://` 行号引用。
5. **记忆与状态存储底座**：Pi 纯 JSONL 会话树；Claude Code 仓库隔离 JSONL + `CLAUDE.md`；OpenClaw Git 友好认知 Markdown + SQLite/Postgres 五大数据库族；Codex **5 个独立 SQLite 数据库**（`state_5` / `memories_1` 两阶段异步巩固 / `goals_1` / `queue_1` / `logs_2`）；Antigravity 每会话独立 Brain/Artifact 沙盒目录。
6. **安全护栏与多智能体协同**：除各自 OS/WASM 沙盒外，Claude Code 具备 Shell AST 路径边界拦截与 6 角色 Subagent；Codex 提供 `--approve-for-me` Guardian 自动审查；Antigravity 提供前缀白名单优化、跨会话 Brain 隔离与 Swarm 共享看板。

---

## 六、结论

大模型决定了智能体的**智力上限**，而外层 Agent Harness 决定了它的**工程性格、安全下限、Token 经济性与任务完成率**。即使固定输入与模型，更换 Harness 依然会稳定产生不同结果——理解这六大架构分水岭，是从“会用智能体”迈向“Harness Engineering（驾驭与构建智能体）”的关键一跃。
