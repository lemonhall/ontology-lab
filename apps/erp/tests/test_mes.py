"""MES: downtime closes with duration; dashboard and demo render."""

from __future__ import annotations


def test_downtime_close_computes_minutes(client):
    wc = client.get("/api/mdm.work_center?per=1").json()["rows"][0]
    created = client.post("/m/mes.downtime/new", data={
        "work_center_id": wc["id"], "reason": "breakdown", "note": "测试停机",
    }, follow_redirects=False)
    assert created.status_code == 303
    record_id = created.headers["location"].split("?")[0].rsplit("/", 1)[-1]

    response = client.post(f"/api/actions/mes.downtime/{record_id}/close")
    assert response.status_code == 200, response.text
    refreshed = client.get(f"/api/mes.downtime/{record_id}").json()
    assert refreshed["status"] == "closed"
    assert refreshed["data"]["minutes"] >= 1
    assert refreshed["data"]["ended_at"]


def test_mes_dashboard_renders(client):
    response = client.get("/mes")
    assert response.status_code == 200
    assert "MES 看板" in response.text
    assert "今日良品" in response.text


def test_mes_demo_renders(client):
    page = client.get("/demo/mes")
    assert page.status_code == 200
    for step in range(0, 6):
        response = client.post("/demo/api/mes/goto", json={"step": step})
        assert response.status_code == 200, response.text
        assert response.json()["step"] == step
