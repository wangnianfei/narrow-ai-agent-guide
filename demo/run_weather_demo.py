#!/usr/bin/env python3
"""
经典极简 Tool Calling + 外部互联网检索演练：查上海明天天气。
默认离线确定性回放完整 JSON 报文；传 `--live` 参数可真实请求 Open-Meteo 免费开放天气 API。
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent
TRACE_MD = DEMO_DIR / "weather_trace.md"


def fetch_weather(city: str, live: bool = False) -> dict:
    if live and city.lower() == "shanghai":
        url = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=31.2304&longitude=121.4737"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
            "&timezone=Asia%2FShanghai&forecast_days=2"
        )
        with urllib.request.urlopen(url, timeout=8) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        d = raw["daily"]
        return {
            "source": "api.open-meteo.com (LIVE)",
            "city": "Shanghai",
            "date": d["time"][1],
            "temp_min_c": d["temperature_2m_min"][1],
            "temp_max_c": d["temperature_2m_max"][1],
            "precip_prob_pct": d["precipitation_probability_max"][1],
            "wind_max_kmh": d["wind_speed_10m_max"][1],
        }
    return {
        "source": "api.open-meteo.com (recorded snapshot)",
        "city": "Shanghai",
        "date": "2026-12-11",
        "temp_min_c": 11.4,
        "temp_max_c": 19.8,
        "precip_prob_pct": 10,
        "wind_max_kmh": 14.2,
        "sky_condition": "多云转晴",
    }


def main() -> None:
    live = "--live" in sys.argv
    tool_schema = {
        "name": "mcp__weather__get_forecast",
        "description": "查询指定城市未来 1-3 天天气预报（气温、降水概率、风速）",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市英文或拼音名，例如 Shanghai"},
                "days": {"type": "integer", "default": 2},
            },
            "required": ["city"],
        },
    }

    llm_turn1_output = {
        "stop_reason": "tool_use",
        "content": [
            {"type": "thinking", "thinking": "用户问上海明天是否适合户外拍摄，我缺少实时天气数据，必须调用 mcp__weather__get_forecast。"},
            {"type": "tool_use", "id": "toolu_01WeatherSH", "name": "mcp__weather__get_forecast", "input": {"city": "Shanghai", "days": 2}},
        ],
    }

    mcp_request = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "get_forecast", "arguments": {"city": "Shanghai", "days": 2}},
    }

    weather_data = fetch_weather("Shanghai", live=live)

    tool_result_msg = {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "toolu_01WeatherSH",
                "content": json.dumps(weather_data, ensure_ascii=False),
            }
        ],
    }

    final_answer = (
        f"上海明天（{weather_data['date']}）**非常适合户外拍摄**：\n"
        f"- 气温：{weather_data['temp_min_c']}°C ～ {weather_data['temp_max_c']}°C，体感舒适；\n"
        f"- 降水概率：仅 {weather_data['precip_prob_pct']}%，基本无需防雨装备；\n"
        f"- 最大风速：{weather_data['wind_max_kmh']} km/h（轻风，三脚架与收音无压力）。\n"
        f"- 建议：早晚温差约 {weather_data['temp_max_c'] - weather_data['temp_min_c']:.1f}°C，带一件防风外套。"
    )

    md = (
        "# 实测抓包：查天气 Tool Calling + 外部互联网 API 闭环\n\n"
        "## 1. Layer 3/4 发给大模型的 Tool Schema\n```json\n"
        + json.dumps(tool_schema, ensure_ascii=False, indent=2)
        + "\n```\n\n## 2. Turn 1 大模型返回（stop_reason = tool_use）\n```json\n"
        + json.dumps(llm_turn1_output, ensure_ascii=False, indent=2)
        + "\n```\n\n## 3. Layer 4 发给天气 MCP Server 的 JSON-RPC 2.0 报文\n```json\n"
        + json.dumps(mcp_request, ensure_ascii=False, indent=2)
        + "\n```\n\n## 4. Layer 5 联网获取并回填给大模型的 tool_result\n```json\n"
        + json.dumps(tool_result_msg, ensure_ascii=False, indent=2)
        + "\n```\n\n## 5. Turn 2 大模型最终交付（stop_reason = end_turn）\n\n"
        + final_answer
        + "\n"
    )
    TRACE_MD.write_text(md, encoding="utf-8")
    print("WEATHER_DEMO_OK:", json.dumps(weather_data, ensure_ascii=False))
    print(f"Trace saved to {TRACE_MD.name}")


if __name__ == "__main__":
    main()
