"""Guided demos: scenarios render, are deterministic, and never touch real data."""

from __future__ import annotations

from sqlalchemy import func, select

from erp.engine.models import MODELS


def _goto(client, scenario: str, step: int) -> dict:
    response = client.post(f"/demo/api/{scenario}/goto", json={"step": step})
    assert response.status_code == 200, response.text
    return response.json()


def _count_orders(client) -> int:
    return client.get("/api/purchase.order?per=100").json()["total"]


def test_demo_index_lists_scenarios(client):
    response = client.get("/demo")
    assert response.status_code == 200
    for key in ("supply", "atp", "supplier"):
        assert f"/demo/{key}" in response.text


def test_each_scenario_renders_all_steps(client):
    expectations = {
        "supply": {0: "断供", 3: "净缺口", 6: "草稿", 7: "审计"},
        "atp": {0: "急单", 2: "可承诺", 4: "承诺交期", 5: "审计"},
        "supplier": {0: "供应商", 2: "迟到", 4: "评分", 5: "审计"},
    }
    for scenario, steps in expectations.items():
        page = client.get(f"/demo/{scenario}")
        assert page.status_code == 200
        for step, needle in steps.items():
            data = _goto(client, scenario, step)
            assert data["step"] == step
            assert needle in data["html"], f"{scenario} step {step} missing {needle}"


def test_demos_do_not_touch_real_database(client):
    before = _count_orders(client)
    _goto(client, "supply", 7)
    assert _count_orders(client) == before

    demo_db = client.app.state.demo_db
    with demo_db.session() as session:
        demo_count = session.execute(
            select(func.count()).select_from(MODELS["purchase.order"])
        ).scalar_one()
    assert demo_count == before + 1

    _goto(client, "supplier", 5)
    assert _count_orders(client) == before


def test_demo_is_deterministic(client):
    first = _goto(client, "atp", 4)["html"]
    second = _goto(client, "atp", 4)["html"]
    assert first == second


def test_demo_shows_demo_agent(client):
    data = _goto(client, "supplier", 5)
    assert "demo-agent" in data["html"]
