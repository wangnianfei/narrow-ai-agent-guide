# 第二层：编排循环层（Orchestration & Agent Loop）

> **核心结论**：狭义智能体所谓的“自主思考与纠错闭环”，在代码层面并不是什么神秘算法，而是一个**由大模型 `stopReason` 驱动的双层 `while` 循环**，外加**任务规划状态机**与**子智能体上下文分治**。

![ReAct 双层循环与并行工具调用机制](../assets/02-react-loop-sequence.png)

---

## 1. 扒开源码看 ReAct：Pi 的双层 `while` 循环

理论课常把 ReAct 画成 `Thought → Action → Observation` 的三个方框，但真实生产环境要复杂得多——必须处理**流式输出、用户中途插话（Steering）、多工具并行、Token 截断保护、以及任务结束后的追问（Follow-up）**。

下面直接看本机安装的 **Pi v1.8.0** 中 `@earendil-works/pi-agent-core/dist/agent-loop.js`（第 84–213 行）的真实核心骨架（保留原结构与关键注释）：

```js
// 来源：@earendil-works/pi-agent-core/dist/agent-loop.js (L84-L213 精简标注版)
async function runLoop(initialContext, newMessages, initialConfig, signal, emit, streamFunction) {
    let currentContext = initialContext;
    let config = initialConfig;
    let pendingMessages = (await config.getSteeringMessages?.()) || [];

    // 【外层循环】：当智能体准备停下来时，检查有没有排队中的后续任务（Follow-up）
    while (true) {
        let hasMoreToolCalls = true;

        // 【内层循环】：真正的 ReAct 闭环——只要模型还在调用工具，或用户发了中途纠偏消息，就继续转
        while (hasMoreToolCalls || pendingMessages.length > 0) {
            // 1. 准备本轮上下文（可能在这里触发上下文压缩 compaction 或动态切模型）
            const requestUpdate = await config.prepareRequest?.({ context: currentContext, ... }, signal);

            // 2. 调用大模型流式生成响应（Reasoning）
            const message = await streamAssistantResponse(currentContext, config, signal, emit, streamFunction);
            newMessages.push(message);

            // 若遇到 API 报错或用户手动中断，立即退出循环
            if (message.stopReason === "error" || message.stopReason === "aborted") {
                await emit({ type: "agent_end", messages: newMessages });
                return;
            }

            // 3. 从模型回复中提取所有工具调用块（toolCall）
            const toolCalls = message.content.filter((c) => c.type === "toolCall");
            const toolResults = [];
            hasMoreToolCalls = false;

            if (toolCalls.length > 0) {
                // 【工程细节】如果 stopReason === "length"（达到输出上限被截断），
                // 绝不执行残缺的 JSON 参数，而是直接构造错误 Observation 让模型重试！
                const executedToolBatch = message.stopReason === "length"
                    ? await failToolCallsFromTruncatedMessage(toolCalls, emit)
                    : await executeToolCalls(currentContext, message, config, signal, emit);

                toolResults.push(...executedToolBatch.messages);
                hasMoreToolCalls = !executedToolBatch.terminate;

                // 4. 将工具执行结果（Observation）追加回上下文数组，进入下一轮内层循环
                for (const result of toolResults) {
                    currentContext.messages.push(result);
                    newMessages.push(result);
                }
            }

            // 5. 每轮结束检查用户是否在工具运行期间发了中途纠偏指令（Steering）
            pendingMessages = (await config.getSteeringMessages?.()) || [];
        }

        // 内层循环结束（模型未再调用工具）：检查是否有排队的 Follow-up 消息
        const followUpMessages = (await config.getFollowUpMessages?.()) || [];
        if (followUpMessages.length > 0) {
            pendingMessages = followUpMessages;
            continue;
        }
        break; // 彻底完工，退出外层循环
    }
    await emit({ type: "agent_end", messages: newMessages });
}
```

### 从这段真实代码里能看出哪 4 个教科书不会讲的真相？

1. **退出循环的开关掌握在大模型手里**：只要 `message.content` 里包含 `type === "toolCall"`，`hasMoreToolCalls` 就会保持 `true`，内层 `while` 就永不停歇；直到模型不再发 `toolCall`（返回纯文本 `stopReason === "stop"`），才跳出循环。
2. **输出截断保护（Truncated JSON Guard）**：当模型生成超长代码参数撞上 `max_tokens` 时，`stopReason === "length"`。流式 JSON 修复器可能拼出语法合法但内容残缺的参数。Pi 专门写了 `failToolCallsFromTruncatedMessage()`，直接拒绝执行并把报错喂回模型，让模型重新拆小步提交。
3. **并行与串行混合执行（`executeToolCalls`）**：翻看 `agent-loop.js` 第 372–461 行，当模型一轮吐出多个工具调用（例如同时 `read` 三个文件），如果工具未标记 `executionMode === "sequential"`，Pi 会用 `Promise.all` **并发执行**，再按原始顺序回填 `toolResult`，大幅压缩等待时间。
4. **动态工具变更声明（`declareToolChanges`）**：每次循环发请求前，Pi 会比对当前 `context.tools` 和历史记录里的工具集差异，按增量写入 `toolsAdded` / `toolsRemoved`，为动态加载/卸载工具提供精确状态回放。

```mermaid
sequenceDiagram
    participant U as 用户 (User)
    participant L as Agent Loop (第二层)
    participant M as 大语言模型 (LLM)
    participant T as 本地工具/MCP (第四/五层)

    U->>L: 下达自然语言目标
    loop 外层 while (Follow-up)
        loop 内层 while (hasMoreToolCalls || steering)
            L->>M: 发送 [SystemPrompt + Tools + Messages]
            M-->>L: 流式返回 Thinking + toolCall[] (stopReason="toolUse")
            alt stopReason == "length" (被截断)
                L->>L: 拒绝执行，构造报错 toolResult
            else 正常工具调用
                L->>T: 并行(Promise.all)或串行执行工具
                T-->>L: 返回 stdout / 文件内容 / 报错堆栈
            end
            L->>L: 将 toolResult 追加至 Messages
            L->>U: 推送 tool_execution_end 事件 & 轮询 Steering
        end
        M-->>L: 返回最终自然语言回复 (stopReason="stop")
    end
    L->>U: 触发 agent_end，交付最终结果
```

---

## 2. 什么是“任务规划（Task Planning）”？代码里怎么落地的？

很多初学者以为“任务规划”是一个独立的复杂 AI 模块。在现代狭义智能体中，**任务规划主要有三种工程落地形态**：

1. **轻量内嵌式（Todo / Checklist Tool）**
   代表：**Claude Code、Antigravity (`update_steps`)**。
   实现方式极其朴素：给模型提供一个类似 `update_plan` / `todo_write` 的普通工具，模型调用它来维护一份结构化的任务清单（`[{title, status: "pending" | "in_progress" | "done"}]`）。
   - **本质作用**：① 给用户提供实时进度 UI；② 把“我下一步该干嘛”显式写进上下文末尾（利用大模型对近期文本的强注意力，对抗长对话遗忘）。
2. **文件外挂式（Plan Artifact / `PLAN.md`）**
   代表：**Antigravity、Cursor Plan Mode、OpenClaw**。
   在做高风险改动前，强制让 Agent 先进入只读探索阶段，把架构设计与修改清单写成一个磁盘上的 Markdown 文件（如 `implementation_plan.md`），暂停循环等待人类审批通过后，再切换为执行模式照单施工。
3. **持久化状态机式（Goals / Threads DB）**
   本机实测 **Codex** 的配置目录 `~/.codex/` 时，可以看到它直接使用了专门的 SQLite 数据库：
   - `goals_1.sqlite`：持久化长期目标状态；
   - `queue_1.sqlite`：管理待执行的任务队列；
   - `state_5.sqlite`：记录所有会话线程（`threads`）与派生拓扑。

---

## 3. 子智能体（Subagent）是怎么被调用的？

当一个任务非常庞大（比如“同时审计前端、后端、数据库三个模块的安全漏洞”），单个 ReAct 循环会迅速面临**上下文爆炸**和**串行耗时过长**两个瓶颈。于是所有主流高端智能体（Claude Code、Antigravity、Codex、OpenClaw）都引入了**子智能体机制**。

### 代码层面的本质：把 `runLoop()` 包装成一个工具

子智能体在代码层面没有任何魔法——**它就是把“启动一个新的独立 `AgentLoop` 实例”注册成了父智能体的一个普通 Tool**（例如 `invoke_subagent` / `spawn_agent`）：

```js
// 子智能体调用的本质伪代码（与各大 Agent 实现高度一致）
const invokeSubagentTool = {
  name: "invoke_subagent",
  parameters: { role: "string", prompt: "string", workspace: "inherit | branch" },
  async execute({ role, prompt, workspace }) {
    // 1. 创建一个全新的、干净的上下文（不继承父智能体的几十万字历史！）
    const childContext = {
      systemPrompt: buildSubagentPrompt(role),
      messages: [{ role: "user", content: prompt }],
      tools: selectScopedTools(role), // 可收缩权限，例如只读研究型子智能体
    };

    // 2. 启动独立的 ReAct 循环（可同步 await，也可后台异步运行并通过消息队列通知父级）
    const childResult = await runAgentLoop(childContext, childConfig);

    // 3. 只把子智能体最终浓缩好的结论作为 toolResult 返回给父智能体
    return { content: extractFinalSummary(childResult) };
  }
};
```

### 实测证据：Codex 的子智能体血缘表

查看本机 `~/.codex/state_5.sqlite` 的表结构，可以直接看到这一机制在数据库里的真实倒影：
- `threads`：存储每一个独立运行的智能体线程；
- `thread_spawn_edges`：**父线程 → 子线程的派生有向边**（完整记录谁拉起了谁）；
- `thread_dynamic_tools`：为不同线程动态装配差异化工具集。

### 子智能体设计的三大核心价值

| 维度 | 单智能体硬扛 | 父子智能体分治（Subagent） |
|---|---|---|
| **上下文洁净度** | 搜索 50 个文件产生的垃圾文本全部堆在主上下文里，导致主脑“上下文腐烂” | 子智能体在独立上下文里翻箱倒柜，最后**只回传 300 字精炼结论**，主上下文丝毫不受污染 |
| **并发吞吐** | 只能串行逐个排查 | 父智能体一轮并发吐出 3 个 `invoke_subagent`，后台同时推进 |
| **权限与成本隔离** | 全程只能用最贵的大模型 + 最高读写权限 | 检索/阅读型子智能体可绑定**只读工具 + 轻量快速模型**，降低成本与误删风险 |

---

## 4. 一句话复盘

> 编排循环层的本质是**以确定性代码托管不确定性推理**：用双层 `while` 循环把离散的 LLM API 调用编织成连续的自主行动，用显式规划清单对抗长程遗忘，用“把循环封装为工具”的递归思路实现子智能体的并发与上下文隔离。

---
**上一章**：[第一层：交互层](./01-layer1-interface.md) | **下一章**：[第三层：上下文与记忆层](./03-layer3-context-memory.md)
