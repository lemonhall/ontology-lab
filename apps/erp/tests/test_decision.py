"""Decision, receipt and cross-module demo."""

from __future__ import annotations


def test_action_records_decision_and_receipt(client):
    rule = client.get("/api/meta.quality_rule?per=1").json()["rows"][0]
    client.post(f"/quality/run/{rule['id']}", follow_redirects=False)
    decisions = client.get("/api/meta.decision?per=100").json()["rows"]
    receipts = client.get("/api/meta.receipt?per=100").json()["rows"]
    assert any(d["data"]["action_key"] == "run" for d in decisions)
    assert any(r["data"]["action"] == "run" for r in receipts)


def test_spine_demo_renders_all_steps(client):
    for step in range(8):
        response = client.post("/demo/api/spine/goto", json={"step": step})
        assert response.status_code == 200
        assert response.json()["title"]


def test_contract_approval(client):
    client.post("/demo/api/contract/goto", json={"step": 6})
    response = client.post("/demo/contract/approve")
    assert response.json()["ok"] is True
    assert "已批准" in response.json()["html"]
