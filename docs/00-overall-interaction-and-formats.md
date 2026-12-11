# 第 0 章（先见森林）：总体交互全景、底层数据格式与五层接驳地图

> 在逐层拆解五层源码之前，先把“全景地图”立起来：搞清楚 **Pi 这类狭义智能体到底同时在和哪 4 个外部世界说话、每一条连线上传的是什么格式文件、以及每一层究竟接在哪一层**。

---

## 一、总体交互全景图：Pi 与四方外部世界

![Pi 总体交互全景图](../assets/06-pi-overall-interaction.png)

狭义智能体不是玄妙黑盒，它的底层全是最经典的工程数据格式，各司其职：

| 格式 | 典型文件 / 报文 | 主要交互链路 | 设计原因 |
|---|---|---|---|
| **JSON** | HTTPS 请求体、Tool Schema、`mcp.json`、JSON-RPC 2.0 | Agent ↔ 大模型 / MCP / REST API | 强契约结构，方便 Schema 校验与程序反序列化 |
| **JSONL** | `~/.pi/.../sessions/*.jsonl`、`~/.claude/history.jsonl` | Agent ↔ 人（会话落盘） | 每行独立 JSON，追加写防损坏，`id/parentId` 天然支持分叉 |
| **YAML + Markdown** | `SKILL.md`（顶部 YAML 头 + 正文 MD） | Agent ↔ 本地专家 SOP | YAML 做低成本开机索引，Markdown 做命中后按需懒加载 |
| **纯 Markdown** | `AGENTS.md`、`SOUL.md`、`CLAUDE.md`、终端渲染 | Agent ↔ 人 & 长期记忆 | 人类可直接打开编辑纠偏，支持 Git 版本控制 |
| **HTTP SSE** | `text/event-stream` 增量切片流 | 大模型 → Agent | 逐 Token 推回思考与参数，降低首字延迟 |
| **POSIX Pipe / 代码** | `stdin/stdout`、`.csv`、`.py`、`.png` | Agent ↔ 本地软件与 OS | 直接驱动本地 Python/R/Git/Bash 产出真实实体文件 |

---

## 二、五层接驳与跨层数据流总图

![五层接驳与数据流总图](../assets/11-layer-dataflow-map.png)

- **正向链路**：`人 → Layer 1（收指令）→ Layer 2（启 ReAct 循环）→ Layer 3（拼装 Prompt/控窗）→ 大模型（输出 tool_use）→ Layer 4（协议路由）→ Layer 5（审批与沙盒执行）`
- **闭环回流**：`Layer 5 截断后的真实输出 / 报错（Observation）→ 封装成 tool_result → 回流 Layer 2 → 追加进 Layer 3 上下文 → 驱动大模型下一轮推理`，直到返回 `stop_reason: "end_turn"` 交付给 Layer 1。

---

## 三、四向交互关系图与真实格式化数据解析

### 1. Agent ↔ 人（Layer 1：流式渲染 + JSONL 会话树）

![Agent 与人交互图](../assets/07-interaction-human.png)

```jsonl
{"type":"session","version":3,"id":"sess_8f2a","cwd":"~/project"}
{"id":"m1","parentId":null,"role":"user","text":"分析 sensor_decay.csv 并画曲线图"}
{"id":"m2","parentId":"m1","role":"assistant","toolCalls":[{"id":"c1","name":"read"}]}
{"id":"m3","parentId":"m2","role":"toolResult","toolCallId":"c1","ok":true}
{"id":"m4","parentId":"m3","type":"compaction","summary":"已读21行CSV并生成图表"}
```

### 2. Agent ↔ 大语言模型（Layer 2/3/4：HTTPS POST JSON + SSE 流）

![Agent 与大模型交互图](../assets/08-interaction-llm.png)

```json
{
  "model": "claude-sonnet-4",
  "stream": true,
  "tools": [
    {
      "name": "read",
      "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}},
      "cache_control": {"type": "ephemeral"}
    }
  ],
  "messages": [{"role": "user", "content": "读取 sensor_decay.csv 并画曲线图"}]
}
```

### 3. Agent ↔ 本地电脑数据与软件（Layer 4/5：YAML+MD / Pipe / 子进程）

![Agent 与本地软件交互图](../assets/09-interaction-local.png)

```markdown
---
name: top-journal-figures
description: 从顶刊美图社模板库检索科研绘图模板并本地改编。当用户想画发表级图形时使用。
---

## 工作流（开机仅加载上方 YAML 4 行；命中任务后才由模型 read 懒加载正文）
1. 先调 MCP `preview_data` 检查用户本地 CSV 列名与缺失值；
2. 再调 `recommend_templates_by_data` 选模板并本地写脚本出图。
```

### 4. Agent ↔ 外部互联网数据（Layer 4 MCP / Layer 5 联网出口）

![Agent 与外部互联网交互图](../assets/10-interaction-internet.png)

```json
// Layer 4 发给天气 MCP Server 的 JSON-RPC 2.0：
{"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "get_forecast", "arguments": {"city": "Shanghai", "days": 2}}}

// Layer 5 联网获取并清洗回填的 Observation JSON：
{"source": "api.open-meteo.com", "city": "Shanghai", "date": "2026-12-11", "temp_min_c": 11.4, "temp_max_c": 19.8, "precip_prob_pct": 10, "wind_max_kmh": 14.2}
```

---

## 四、两个端到端真实演练（网页版带动态 SVG 动画）

1. **让 Pi 从零生成一张科研曲线图**：运行 `python3 demo/run_curve_plot_demo.py`，真实读取 `demo/data/sensor_decay.csv`，写出 `demo/plot_curve.py` 并实跑生成高清曲线图：

![Pi 实跑生成的阻尼振荡科研曲线图](../assets/demo-curve-output.png)

2. **查上海明天天气（外部互联网 API 闭环）**：运行 `python3 demo/run_weather_demo.py`（加 `--live` 参数可真实请求 `api.open-meteo.com`），完整记录 Tool Schema → `tool_use` → MCP JSON-RPC → REST JSON → 最终自然语言回答的 6 步全链路。
