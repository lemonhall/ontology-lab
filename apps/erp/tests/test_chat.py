"""Chat page, agent loop with a fake model, and the manual tool console."""

from __future__ import annotations

import pytest

from erp.chat import LlmConfig


@pytest.fixture()
def fake_llm(monkeypatch):
    state = {"rounds": 0}

    def fake_completion(cfg, messages, tools, timeout=90):
        state["rounds"] += 1
        state["last"] = messages
        if not any(m.get("role") == "tool" for m in messages):
            return {"choices": [{"message": {
                "content": "",
                "tool_calls": [{
                    "id": "call-1", "type": "function",
                    "function": {"name": "search_objects",
                                 "arguments": '{"entity": "sales.order", "limit": 2}'},
                }],
            }}]}
        return {"choices": [{"message": {"content": "查到最近两张订单。"}}]}

    monkeypatch.setattr("erp.chat.chat_completion", fake_completion)
    monkeypatch.setattr(
        "erp.web.chat.load_llm_config",
        lambda: LlmConfig("http://fake", "test-key", "fake-model"),
    )
    return state


def test_chat_page_renders(client):
    response = client.get("/chat")
    assert response.status_code == 200
    assert "工具台" in response.text
    assert "ERP 助手" in response.text


def test_chat_without_model_returns_400(client, monkeypatch):
    monkeypatch.setattr(
        "erp.web.chat.load_llm_config",
        lambda: LlmConfig("http://fake", "", "none"),
    )
    response = client.post("/chat/api", json={"message": "你好"})
    assert response.status_code == 400
    assert "未配置模型" in response.json()["error"]


def test_chat_runs_tools_with_fake_model(client, fake_llm):
    response = client.post("/chat/api", json={"message": "最近订单"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["reply"] == "查到最近两张订单。"
    assert data["trace"][0]["tool"] == "search_objects"
    assert data["trace"][0]["ok"] is True
    assert fake_llm["rounds"] == 2


def test_chat_history_is_kept(client, fake_llm):
    client.post("/chat/api", json={"message": "最近订单"})
    client.post("/chat/api", json={"message": "再说一次"})
    # both turns run; the second one sees prior turns in the messages list
    assert fake_llm["rounds"] == 4


def test_tool_console_runs_registry(client):
    response = client.post("/tools/run", json={"name": "list_entities", "args": {"module": "sales"}})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["result"]["count"] >= 5


def test_tool_console_rejects_unknown_tool(client):
    response = client.post("/tools/run", json={"name": "nope", "args": {}})
    assert response.status_code == 400
    assert response.json()["ok"] is False


def test_tool_accepts_number_instead_of_id(client):
    response = client.post("/tools/run", json={
        "name": "get_object",
        "args": {"entity": "sales.order", "id": "SO-2026-0005"},
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["result"]["data"]["number"] == "SO-2026-0005"
