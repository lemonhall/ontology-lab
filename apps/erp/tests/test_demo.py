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
        "quality": {0: "质量", 2: "组件批次", 3: "同批客户", 4: "冻结"},
        "crm": {0: "线索", 3: "客户", 4: "阶段", 5: "审计"},
        "mes": {0: "停机", 2: "停机", 4: "顺延", 5: "审计"},
        "contract": {0: "合同", 2: "条款", 4: "规则", 5: "体检"},
        "governance": {0: "证据", 2: "有效", 3: "Owner", 4: "候选区", 5: "发布"},
        "model": {1: "实体", 2: "落标", 3: "上游", 4: "版本", 5: "质量"},
        "ontology": {1: "业务伙伴", 2: "逆向", 3: "孤立", 4: "能答"},
        "spine": {1: "客户", 3: "发货", 5: "收款"},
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


def test_quality_containment_stays_in_demo(client):
    ncr = next(row for row in client.get("/api/qm.ncr?per=50").json()["rows"]
               if row["data"]["source"] == "客户投诉")
    lot_id = ncr["data"]["lot_id"]
    before = client.get(f"/api/inv.lot/{lot_id}").json()["data"]["status"]

    data = _goto(client, "quality", 4)
    assert "blocked" in data["html"]

    after = client.get(f"/api/inv.lot/{lot_id}").json()["data"]["status"]
    assert before == "available"
    assert after == "available"
