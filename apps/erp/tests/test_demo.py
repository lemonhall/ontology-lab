"""Guided demo: the walkthrough must be deterministic and must not touch real data."""

from __future__ import annotations

from sqlalchemy import func, select

from erp.engine.models import MODELS


def _goto(client, step: int) -> dict:
    response = client.post("/demo/api/goto", json={"step": step})
    assert response.status_code == 200, response.text
    return response.json()


def test_demo_page_renders(client):
    response = client.get("/demo")
    assert response.status_code == 200
    assert "演示模式" in response.text
    assert "自动播放" in response.text


def test_demo_steps_have_content(client):
    expectations = {
        0: "本体",
        1: "scm.disruption",
        2: "已上报",
        3: "净缺口",
        4: "写入明细",
        5: "影响明细",
        6: "草稿",
        7: "审计",
    }
    for step, needle in expectations.items():
        data = _goto(client, step)
        assert data["step"] == step
        assert needle in data["html"], f"step {step} missing {needle}"


def test_demo_does_not_touch_real_database(client):
    before = client.get("/api/purchase.order?per=100").json()["total"]
    _goto(client, 7)
    after = client.get("/api/purchase.order?per=100").json()["total"]
    assert after == before

    demo_db = client.app.state.demo_db
    with demo_db.session() as session:
        demo_count = session.execute(
            select(func.count()).select_from(MODELS["purchase.order"])
        ).scalar_one()
    assert demo_count == before + 1


def test_demo_is_deterministic(client):
    first = _goto(client, 6)["html"]
    second = _goto(client, 6)["html"]
    assert first == second


def test_demo_audit_shows_demo_agent(client):
    data = _goto(client, 7)
    assert "demo-agent" in data["html"]
