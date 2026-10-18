"""Minimal MCP server over HTTP (JSON-RPC 2.0: initialize, tools/list, tools/call), shared by the VIPA demo and the
AutoCAB capability endpoints. Transport is a single POST; enough for MCP clients that speak streamable HTTP
without sessions, and for the in-process chat, which calls the same tool functions directly."""
from __future__ import annotations

import json
from typing import Any, Callable

PROTOCOL_VERSION = "2024-11-05"


def handle(message: dict, server_name: str, tools: list[dict], call: Callable[[str, dict], Any]) -> dict | None:
    """One JSON-RPC message -> response (None for notifications)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method, mid, params = message["method"], message.get("id"), message.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "serverInfo": {"name": server_name, "version": "demo"},
                  "capabilities": {"tools": {"listChanged": False}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tools}
    elif method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if name not in {t["name"] for t in tools}:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Unknown tool {name}"}}
        try:
            output = call(name, arguments)
        except (KeyError, ValueError, LookupError) as error:
            output = {"error": str(error)}
        is_error = isinstance(output, dict) and "error" in output
        result = {"content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False, default=str)}], "isError": is_error}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}
