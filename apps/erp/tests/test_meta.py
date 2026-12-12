"""Semantic layer and inference."""

from __future__ import annotations


def test_semantics_page(client):
    response = client.get("/semantics")
    assert response.status_code == 200
    assert "应收未收" in response.text
    assert "本体到表的映射" in response.text


def test_semantics_term_search(client):
    response = client.get("/semantics?q=停机")
    assert response.status_code == 200
    assert "mes.downtime" in response.text


def test_reasoning_scan_is_idempotent(client):
    before = client.get("/api/meta.finding?per=100").json()["total"]
    response = client.post("/reasoning/scan", follow_redirects=False)
    assert response.status_code == 303
    after = client.get("/api/meta.finding?per=100").json()["total"]
    assert after == before


def test_closed_finding_can_be_recreated(client):
    findings = client.get("/api/meta.finding?per=100").json()["rows"]
    finding = next(f for f in findings if f["status"] == "open")
    rule_id = finding["data"]["rule_id"]

    closed = client.post(f"/m/meta.finding/{finding['id']}/t/close", follow_redirects=False)
    assert closed.status_code == 303

    before = client.get("/api/meta.finding?per=100").json()["total"]
    run = client.post(f"/api/actions/meta.rule/{rule_id}/run")
    assert run.status_code == 200, run.text
    after = client.get("/api/meta.finding?per=100").json()["total"]
    assert after >= before
