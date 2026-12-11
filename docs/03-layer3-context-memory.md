# 第三层：上下文与记忆层（Context Engineering & Memory）

> **核心结论**：大语言模型在 API 层面是彻底**无状态（Stateless）**的——每次请求都像“金鱼的 7 秒记忆”，必须由智能体把全部相关背景重新拼装进 Context Window。因此，**提示词如何分层拼装、如何懒加载省 Token、满载时如何无损压缩、以及长短期记忆分别存在哪**，直接决定了一个狭义智能体的智商上限。

![上下文拼装、懒加载、压缩与长短记忆存储对比](../assets/03-context-memory-pipeline.png)

---

## 1. 提示词如何拼装？——扒开 Pi 的 `system-prompt.js`

很多人以为系统提示词就是一段写死的文本。实际打开本机 **Pi v1.8.0** 的 `@earendil-works/pi-coding-agent/dist/core/system-prompt.js`（第 68–150 行），你会发现系统提示词是被拆成**多个独立的 XML 语义槽位（Sections）**动态拼装的：

```js
// 来源：@earendil-works/pi-coding-agent/dist/core/system-prompt.js (L68-L150 精简版)
export function buildSystemPromptSections(input) {
    const promptSections = {};
    // 1. 身份前导声明（不加 XML 标签，固定在最头部以最大化命中 KV Cache）
    promptSections.preamble =
        "You are a coding assistant running inside pi, a coding agent harness...";
    // 2. 当前可见工具的简短摘要（默认仅 read / bash / edit / write）
    promptSections.tools = visibleTools.map(name => `- ${name}: ${toolSnippets[name]}`).join("\n");
    // 3. 行为准则（按当前启用的工具动态生成规则，去重拼接）
    promptSections.rules = buildRules(declaredTools, toolGuidelines, promptGuidelines);
    // 4. 自省文档指针（告诉模型：只有用户问起扩展/SDK 时再去读文档，平时别乱读）
    promptSections.docs = `Pi documentation (read only when the user asks about...)`;
    // 5. 项目级指令文件（如 AGENTS.md / CLAUDE.md）
    if (contextFiles.length > 0)
        promptSections.project_context = renderProjectContext(contextFiles);
    // 6. 技能目录（仅注入名称、描述、路径——即“懒加载索引”，绝不塞入正文！）
    if (skillFileReadTool && skills.length > 0)
        promptSections.skills = formatSkillsForPrompt(skills, skillFileReadTool).trim();
    // 7. 当前工作目录
    promptSections.cwd = cwd.replace(/\\/g, "/");

    // 除 preamble 外，全部包裹为独立 XML 块：<tools>...</tools> <rules>...</rules> ...
    const sections = { preamble: promptSections.preamble };
    for (const [name, content] of Object.entries(promptSections)) {
        if (name !== "preamble") sections[name] = `<${name}>\n${content}\n</${name}>`;
    }
    return sections;
}

// 【极关键的缓存工程】：增量比对 diff，只在某段变化时发补丁，不破坏前缀 KV Cache！
export function diffSystemPromptSections(previous, current) { /* ... */ }
```

### 为什么几乎所有顶级 Agent 都在“死守前缀稳定性”？

大模型的推理引擎（Anthropic / OpenAI / Gemini / DeepSeek）都支持 **Prompt Caching（KV Cache 复用）**。
只要发给模型的请求**前缀字节完全一致**，推理端就无需重新计算注意力矩阵：
- 首字延迟（TTFT）下降 50%～80%；
- 输入 Token 计费直接降价 **75%～90%**。

因此所有主流智能体都会严格按**“从静态到动态”**的顺序拼装上下文：
`[1. 固定系统提示词 & 工具 Schema（打上 cache_control 断点）]` → `[2. 项目规范 & Skill 索引目录]` → `[3. 历史对话与工具结果（只往末尾 Append，不改中间）]` → `[4. 最新一轮用户输入]`。

（你可以在 `@earendil-works/pi-ai/dist/api/anthropic-messages.js` 第 1433 行亲眼看到这一行代码：`...(cacheControl && index === tools.length - 1 ? { cache_control: cacheControl } : {})`——精准把缓存断点插在最后一个工具定义末尾！）

---

## 2. 什么是“懒加载 / 渐进式披露（Progressive Disclosure）”？

如果你的电脑装了 30 个 Skills、50 个 MCP 工具，开机把所有说明书（动辄 5～10 万 Token）全塞进 System Prompt，会发生两场灾难：
1. 还没干活，每轮对话先烧掉几毛钱；
2. 引发**上下文腐烂（Context Rot）**——模型在海量无关指令里迷失，工具选择准确率暴跌。

**解法：两阶段懒加载（Two-Stage Lazy Loading）**。

### 实测源码 1：Pi 如何懒加载 Skills（`skills.js` L208–308）

打开 `@earendil-works/pi-coding-agent/dist/core/skills.js`：
- **启动阶段（只读元数据）**：扫描目录里的 `SKILL.md`，只解析文件最顶部的 YAML Frontmatter（`name` 和 `description`，限制最大长度 64 / 1024 字符）。甚至为了防止 V8 引擎的字符串切片机制把整篇 `SKILL.md` 正文锁在内存里，作者还专门写了一个 `copyString` 技巧：
  ```js
  // 来源：@earendil-works/pi-coding-agent/dist/core/skills.js (L267-271)
  // V8 keeps long substrings as slices of their parent, so a parsed name or description
  // would keep the whole SKILL.md alive for as long as the skill lives.
  function copyString(value) { return ` ${value}`.slice(1); }
  ```
- **注入 Prompt 阶段（只给目录卡片）**：`formatSkillsForPrompt()` 生成一段极简 XML，**完全不包含正文操作步骤**，而是明明白白告诉模型——“需要时你自己用 `read` 工具去读它的 `SKILL.md`”：
  ```xml
  The following skills provide specialized instructions for specific tasks.
  Use the read tool to load a skill's file when the task matches its description.

  <available_skills>
    <skill>
      <name>top-journal-figures</name>
      <description>从顶刊美图社模板库检索科研绘图模板（R 代码）并本地改编...</description>
      <location>/Users/xxx/.agents/skills/top-journal-figures/SKILL.md</location>
    </skill>
  </available_skills>
  ```
- **按需加载阶段**：只有当用户真的说“帮我画一张 Nature 风格的瀑布图”，模型才匹配到描述，主动发起一次 `read(path=".../SKILL.md")`，此时正文才进入上下文！

### 实测源码 2：Pi 如何懒加载 MCP 工具（`mcp-servers.js` L41）

在 `@earendil-works/pi-coding-agent/dist/core/mcp-servers.js` 中，MCP 工具甚至细分为 **4 种暴露策略（Exposure Modes）**：
```js
export const MCP_EXPOSURES = ["codemode", "deferred", "direct", "hidden"];
```
- `direct`：直接把该 MCP 工具的完整 JSON Schema 塞进首轮 Prompt（适合高频核心工具）；
- `deferred`：**延迟加载**（类似 Antigravity 的 `Lazy` MCP 工具：首轮只列工具名，模型先查 Schema 文件，再通过通用代理调用）；
- `codemode`：**代码模式**（把一批 MCP 工具生成轻量 TypeScript 声明，让模型写一段沙盒脚本批量编排，极大节省往返 Token）；
- `hidden`：隐藏工具，仅允许通过脚本间接调用。

---

## 3. 上下文快满时怎么压缩（Compaction）？——看 Pi 的硬核参数

跑长程任务（比如重构一个复杂模块）时，40 轮工具调用轻轻松松就会吃掉 150K+ Token。一旦逼近模型上下文窗口上限，智能体必须自动执行**上下文压缩（Compaction）**。

直接看本机 Pi 的 `@earendil-works/pi-coding-agent/dist/core/compaction/compaction.js`（第 53–177 行）与 `utils.js` 的真实工业级实现：

```js
// 来源：@earendil-works/pi-coding-agent/dist/core/compaction/compaction.js
export const DEFAULT_COMPACTION_SETTINGS = {
    enabled: true,
    reserveTokens: 16384,     // 至少给下一轮回复 + 压缩摘要预留 16K Token 缓冲带
    keepRecentTokens: 20000,  // 压缩时保留最近 20K Token 的完整原始对话，绝不“一刀切”
};

// 触发条件：当前估算上下文 Token > 模型窗口上限 - 预留缓冲带
export function shouldCompact(contextTokens, contextWindow, settings) {
    if (!settings.enabled) return false;
    return contextTokens > contextWindow - settings.reserveTokens;
}
```

### 压缩过程中做了哪 4 件极聪明的事？（`compaction/utils.js`）

1. **三段式切分（Cut Point Detection）**：
   - 最前面：系统提示词（保留不动）；
   - 中间老旧历史：打包序列化，交给大模型生成一份结构化“交接备忘录”；
   - 最近 `20,000 Tokens` 的新鲜对话：原封不动保留，保证当前正在改的代码行号、报错细节绝不丢失。
2. **文件操作账本（FileOps Audit Trail）**：
   压缩前，程序用确定性代码遍历所有历史 `read` / `edit` / `write` 工具调用，自动抽出两个精确清单附在摘要尾部：
   ```xml
   <read-files>
   src/agent-loop.js
   src/skills.js
   </read-files>
   <modified-files>
   src/compaction.js
   </modified-files>
   ```
   这样哪怕聊了 100 轮，模型压缩完依然精准记得**读过哪些文件、改过哪些文件**！
3. **摘要前预剪枝**：`TOOL_RESULT_MAX_CHARS = 2000`——把喂给摘要模型的历史工具输出先截断到 2000 字符，避免“摘要请求本身爆窗口”。
4. **主动丢弃 Thinking 块**：源码注释明确指出——历史推理链（Thinking）通常比可见结论长得多且已过时，序列化时直接剔除，只保留用户意图、工具调用与工具结果。

此外，在**工具输出入口**还有一道前置防线（`core/tools/truncate.js`）：
- `DEFAULT_MAX_LINES = 2000`（最多返回 2000 行）；
- `DEFAULT_MAX_BYTES = 50 * 1024`（最多返回 50KB）；
- 超出上限的内容**不直接扔掉，而是自动溢写到临时文件**，返回 `truncated: true` 和 `full_output_path`，让模型按需分段读取。

---

## 4. 长期记忆 vs. 短期记忆：本机四款智能体的实测存储对比

很多文章把“记忆”讲得很玄乎，实际上扒开本机四款真实安装智能体的本地目录，你会发现**不同厂商走了完全不同的存储工程路线**：

| 智能体（本机实测路径） | 短期记忆（当前会话） | 长期记忆（跨会话持久化） | 存储格式与架构哲学 |
|---|---|---|---|
| **Pi** (`~/.pi/agent/`) | `sessions/*.jsonl`（带 `id` / `parentId` 的 **JSONL 对话树**，支持分支回溯与 `compaction` 节点） | 项目内 `AGENTS.md` + 全局 `settings.json` + 外部文件 | **极简文件树派**：追加写 JSONL，零数据库依赖，天然支持会话分叉（Branching）与分支摘要 |
| **OpenClaw** (`~/.openclaw/workspace/`) | `state/` 与会话状态库 | **全套人类可读 Markdown 记忆工作区**：`SOUL.md`（人格）、`IDENTITY.md`（身份）、`USER.md`（用户画像）、`AGENTS.md`（工作流）、`DREAMS.md`（夜间反思整合）、`memory/` 目录 | **显式文件认知派**：把长期记忆完全外化为 Git 可版本控制的 Markdown 文件，人类随时可直接打开编辑、纠偏 |
| **Codex** (`~/.codex/`) | `state_5.sqlite`（`threads`、`thread_sections`、`thread_attachments`） | `memories_1.sqlite`（含 `stage1_outputs`、`consolidation_progress`、`jobs` 表）+ `goals_1.sqlite` | **数据库流水线派**：采用关系型 SQLite 数据库 + 两阶段后台异步记忆巩固（Stage-1 提取 → Consolidation 合并） |
| **Claude Code** (`~/.claude/`) | `projects/<proj>/*.jsonl` + `sessions/` | `history.jsonl` + 项目/用户级 `CLAUDE.md` + `memory` 文件 | **分层规则派**：按项目目录强隔离会话，用 `CLAUDE.md` 承载确定性长期工程规范 |

### 工程选型启示：短期记忆和长期记忆到底各记什么？

- **短期记忆（Working Memory / Session）**：存**当前任务的完整推理轨迹**（消息树、工具调用参数、工具返回结果、压缩节点），生命周期随任务结束而归档。
- **长期记忆（Long-Term Memory）**：绝不能把原始聊天记录全塞进去，只沉淀三类高价值信息：
  1. **语义记忆（Semantic）**：用户身份偏好、项目技术栈、常用路径与约定（如 OpenClaw 的 `USER.md`）；
  2. **程序性记忆（Procedural）**：做某类任务踩过的坑和固定套路（最终往往升华为 `Skills` 或 `AGENTS.md` 规则）；
  3. **情景记忆（Episodic）**：历史关键决策及其原因（如 Codex 的异步巩固表或决策日志）。

---

## 5. 一句话复盘

> 上下文工程的最高境界，不是把窗口撑到 100 万 Token，而是**用最克制的 Token 密度，在最精准的时刻，把最相关的信息放进大模型的注意力焦点里**——靠静态前缀吃透 KV Cache，靠懒加载隔绝噪音，靠三段式压缩延续长程生命，靠外部文件/SQLite 沉淀跨会话记忆。

---
**上一章**：[第二层：编排循环层](./02-layer2-orchestration-loop.md) | **下一章**：[第四层：标准接口层（Tool Calling、MCP 与 Skill 源码实测）](./04-layer4-interfaces-mcp-skills.md)
