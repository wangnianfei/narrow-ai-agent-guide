#!/usr/bin/env python3
"""
零依赖教学用真实 MCP Server（Stdio + JSON-RPC 2.0）
================================================
演示标准 MCP Server 的最小闭环实现：
  - initialize                握手协商协议版本与能力
  - notifications/initialized 就绪通知（无 id，不返回响应）
  - tools/list                暴露工具列表与 JSON Schema
  - tools/call                真正执行工具逻辑并返回标准 content 数组

与本机 Pi 的 @earendil-works/pi-mcp StdioTransport 通信协议完全同构。
"""

import json
import sys
from typing import Any, Dict

# 模拟一份本地业务数据集（实际生产中这里会连接 SQLite/PostgreSQL/本地应用）
MOCK_DATASET = [
    {"id": "ORD-001", "region": "华东", "amount": 12800.0, "status": "ok"},
    {"id": "ORD-002", "region": "华南", "amount": -450.0, "status": "anomaly_negative"},
    {"id": "ORD-003", "region": "华北", "amount": 9600.0, "status": "ok"},
    {"id": "ORD-004", "region": "华东", "amount": None, "status": "anomaly_missing"},
    {"id": "ORD-005", "region": "西南", "amount": 21500.0, "status": "ok"},
]

TOOLS = [
    {
        "name": "inspect_dataset",
        "description": "检查本地订单数据集的总行数、空值、负值异常以及合法订单总金额。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_name": {
                    "type": "string",
                    "description": "要检查的数据集名称，例如 orders_q4",
                }
            },
            "required": ["dataset_name"],
        },
    }
]


def handle_tool_call(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name != "inspect_dataset":
        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
        }

    dataset_name = arguments.get("dataset_name", "unknown")
    missing = [r["id"] for r in MOCK_DATASET if r["amount"] is None]
    negatives = [r["id"] for r in MOCK_DATASET if isinstance(r["amount"], (int, float)) and r["amount"] < 0]
    valid_amounts = [r["amount"] for r in MOCK_DATASET if isinstance(r["amount"], (int, float)) and r["amount"] >= 0]

    report = {
        "dataset": dataset_name,
        "total_rows": len(MOCK_DATASET),
        "valid_rows": len(valid_amounts),
        "valid_amount_sum": sum(valid_amounts),
        "missing_amount_ids": missing,
        "negative_amount_ids": negatives,
    }
    return {
        "content": [{"type": "text", "text": json.dumps(report, ensure_ascii=False, indent=2)}]
    }


def send(payload: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            send({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            })
            continue

        method = msg.get("method")
        req_id = msg.get("id")

        # JSON-RPC 通知没有 id，无需回复
        if req_id is None:
            continue

        if method == "initialize":
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": "local-metrics-mcp", "version": "0.1.0"},
                    "capabilities": {"tools": {}},
                },
            })
        elif method == "tools/list":
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": TOOLS},
            })
        elif method == "tools/call":
            params = msg.get("params", {})
            result = handle_tool_call(params.get("name", ""), params.get("arguments", {}))
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": result,
            })
        else:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })


if __name__ == "__main__":
    main()
