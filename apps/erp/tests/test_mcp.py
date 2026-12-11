"""MCP server over stdio: initialize, discover tools, call tools."""

from __future__ import annotations

import json
import os
import subprocess
import sys


def _start(db_path):
    env = os.environ.copy()
    env["ERP_DB"] = str(db_path)
    env["PYTHONUTF8"] = "1"
    return subprocess.Popen(
        [sys.executable, "-m", "erp.mcp_server"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", env=env,
    )


def _rpc(proc, payload: dict) -> dict:
    proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, "no response from MCP server"
    return json.loads(line)


def test_mcp_stdio_end_to_end(demo_db, client):
    order_id = client.get("/api/sales.order?per=1").json()["rows"][0]["id"]
    proc = _start(demo_db.path)
    try:
        init = _rpc(proc, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "pytest", "version": "0"}},
        })
        assert init["result"]["serverInfo"]["name"] == "ontology-lab-erp"
        assert init["result"]["capabilities"]["tools"] == {}

        listed = _rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert {"list_entities", "describe_entity", "search_objects",
                "get_object", "list_actions", "run_action"} <= names

        actions = _rpc(proc, {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "list_actions",
                       "arguments": {"entity": "sales.order", "id": order_id}},
        })
        payload = json.loads(actions["result"]["content"][0]["text"])
        assert "recalculate" in payload["enabled"]
        assert actions["result"]["isError"] is False

        run = _rpc(proc, {
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "run_action",
                       "arguments": {"entity": "sales.order", "id": order_id,
                                     "action": "recalculate"}},
        })
        assert run["result"]["isError"] is False
        result = json.loads(run["result"]["content"][0]["text"])
        assert result["kind"] == "action"

        unknown = _rpc(proc, {
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "no_such_tool", "arguments": {}},
        })
        assert unknown["result"]["isError"] is True
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_mcp_ping(demo_db):
    proc = _start(demo_db.path)
    try:
        pong = _rpc(proc, {"jsonrpc": "2.0", "id": 9, "method": "ping"})
        assert pong["result"] == {}
    finally:
        proc.terminate()
        proc.wait(timeout=5)
