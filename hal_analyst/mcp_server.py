import json
import sys

from .service import latest_forecast, performance, run_analysis

SERVER_INFO = {"name": "hal-stock-analyst", "version": "0.1.0"}
TOOLS = [
    {
        "name": "hal_run_analysis",
        "description": "Fetch current HAL market/news data, create a next-session research forecast, and evaluate matured forecasts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force": {"type": "boolean", "description": "Run outside NSE market hours."}
            },
        },
    },
    {
        "name": "hal_latest_forecast",
        "description": "Read the most recently stored HAL next-session forecast.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "hal_forecast_performance",
        "description": "Read evaluated forecast count, direction accuracy, Brier score, and recent outcomes.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _call_tool(name, arguments):
    if name == "hal_run_analysis":
        return run_analysis(force=bool(arguments.get("force", False)))
    if name == "hal_latest_forecast":
        return latest_forecast()
    if name == "hal_forecast_performance":
        return performance()
    raise ValueError(f"Unknown tool: {name}")


def _handle(message):
    method = message.get("method")
    request_id = message.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        params = message.get("params", {})
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        try:
            result = _call_tool(params.get("name"), params.get("arguments") or {})
            text = json.dumps(result, default=str)
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": False},
            }
        except Exception as error:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [{"type": "text", "text": str(error)}],
                    "isError": True,
                },
            }
    if request_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def main():
    for line in sys.stdin:
        try:
            response = _handle(json.loads(line))
        except (json.JSONDecodeError, TypeError) as error:
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Invalid JSON-RPC request: {error}"},
            }
        if response is not None:
            sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
