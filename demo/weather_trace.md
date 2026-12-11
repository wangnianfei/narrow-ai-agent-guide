# 实测抓包：查天气 Tool Calling + 外部互联网 API 闭环

## 1. Layer 3/4 发给大模型的 Tool Schema
```json
{
  "name": "mcp__weather__get_forecast",
  "description": "查询指定城市未来 1-3 天天气预报（气温、降水概率、风速）",
  "input_schema": {
    "type": "object",
    "properties": {
      "city": {
        "type": "string",
        "description": "城市英文或拼音名，例如 Shanghai"
      },
      "days": {
        "type": "integer",
        "default": 2
      }
    },
    "required": [
      "city"
    ]
  }
}
```

## 2. Turn 1 大模型返回（stop_reason = tool_use）
```json
{
  "stop_reason": "tool_use",
  "content": [
    {
      "type": "thinking",
      "thinking": "用户问上海明天是否适合户外拍摄，我缺少实时天气数据，必须调用 mcp__weather__get_forecast。"
    },
    {
      "type": "tool_use",
      "id": "toolu_01WeatherSH",
      "name": "mcp__weather__get_forecast",
      "input": {
        "city": "Shanghai",
        "days": 2
      }
    }
  ]
}
```

## 3. Layer 4 发给天气 MCP Server 的 JSON-RPC 2.0 报文
```json
{
  "jsonrpc": "2.0",
  "id": 7,
  "method": "tools/call",
  "params": {
    "name": "get_forecast",
    "arguments": {
      "city": "Shanghai",
      "days": 2
    }
  }
}
```

## 4. Layer 5 联网获取并回填给大模型的 tool_result
```json
{
  "role": "user",
  "content": [
    {
      "type": "tool_result",
      "tool_use_id": "toolu_01WeatherSH",
      "content": "{\"source\": \"api.open-meteo.com (recorded snapshot)\", \"city\": \"Shanghai\", \"date\": \"2026-12-11\", \"temp_min_c\": 11.4, \"temp_max_c\": 19.8, \"precip_prob_pct\": 10, \"wind_max_kmh\": 14.2, \"sky_condition\": \"多云转晴\"}"
    }
  ]
}
```

## 5. Turn 2 大模型最终交付（stop_reason = end_turn）

上海明天（2026-12-11）**非常适合户外拍摄**：
- 气温：11.4°C ～ 19.8°C，体感舒适；
- 降水概率：仅 10%，基本无需防雨装备；
- 最大风速：14.2 km/h（轻风，三脚架与收音无压力）。
- 建议：早晚温差约 8.4°C，带一件防风外套。
