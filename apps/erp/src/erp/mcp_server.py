"""MCP server over stdio.

Speaks newline-delimited JSON-RPC 2.0, which is what MCP clients (Claude
Desktop, DSH, etc.) expect for a stdio server. Tools are the same registry the
chat agent uses, so all three surfaces share one permission/validation path.

Run:
    python -m erp.mcp_server
"""

from __future__ import annotations

import json
import sys
from typing import Any

from .agent_tools import execute_tool, mcp_tools
from .db import from_env

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "ontology-lab-erp", "version": "0.1.0"}


def _result(msg_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle(db, message: dict):
    method = message.get("method")
    msg_id = message.get("id")

    if method == "initialize":
        return _result(msg_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": mcp_tools()})
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        with db.session() as session:
            ok, payload = execute_tool(session, name, arguments)
            session.commit()
        text = json.dumps(payload, ensure_ascii=False, default=str)
        return _result(msg_id, {
            "content": [{"type": "text", "text": text}],
            "isError": not ok,
        })
    return _error(msg_id, -32601, f"Method not found: {method}")


def main() -> int:
    db = from_env()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(db, message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
