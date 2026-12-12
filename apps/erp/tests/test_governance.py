"""Knowledge governance: evidence, validity, draft rules."""

from __future__ import annotations

from datetime import date, timedelta


def _create_rule(client, **overrides):
    payload = {
        "name": f"测试规则-{overrides.pop('suffix', 'x')}",
        "subject": "crm.ticket",
        "condition": "status == 'new'",
        "message": "测试结论",
        "severity": "normal",
        "enabled": True,
        "status": "published",
    }
    payload.update(overrides)
    response = client.post("/api/meta.rule", json=payload)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_contract_findings_have_evidence(client):
    findings = client.get("/api/meta.finding?per=100").json()["rows"]
    contract_findings = [
        f for f in findings
        if "合同" in f["data"]["message"] or "转让" in f["data"]["message"]
        or "付款" in f["data"]["message"]
    ]
    assert contract_findings

    evidence = client.get("/api/meta.evidence?per=100").json()["rows"]
    assert evidence
    assert any(e["data"]["locator"].startswith("第") for e in evidence)
    assert all(e["data"]["excerpt"] for e in evidence)


def test_draft_rule_cannot_run(client):
    rule_id = _create_rule(client, suffix="draft", status="draft")
    response = client.post(f"/api/actions/meta.rule/{rule_id}/run")
    assert response.status_code == 400
    assert "尚未发布" in response.json()["error"]


def test_future_rule_cannot_run(client):
    future = (date.today() + timedelta(days=30)).isoformat()
    rule_id = _create_rule(client, suffix="future", effective_from=future)
    response = client.post(f"/api/actions/meta.rule/{rule_id}/run")
    assert response.status_code == 400
    assert "尚未生效" in response.json()["error"]


def test_as_of_filters_rules(client):
    name = "测试规则-2099"
    _create_rule(client, suffix="2099", name=name,
                 effective_from="2099-01-01", status="published")
    now_page = client.get("/reasoning?as_of=2026-12-12")
    assert name not in now_page.text
    future_page = client.get("/reasoning?as_of=2099-06-01")
    assert name in future_page.text

def test_owner_can_publish_draft_rule(client):
    rules = client.get("/api/meta.rule?per=100").json()["rows"]
    draft = next(r for r in rules if r["status"] == "draft"
                 and r["data"]["name"].startswith("合同：草稿"))
    blocked = client.post(f"/api/actions/meta.rule/{draft['id']}/run")
    assert blocked.status_code == 400

    published = client.post(f"/api/actions/meta.rule/{draft['id']}/publish",
                            json={"_actor": "admin"})
    assert published.status_code == 200, published.text
    assert client.get(f"/api/meta.rule/{draft['id']}").json()["status"] == "published"

    ran = client.post(f"/api/actions/meta.rule/{draft['id']}/run")
    assert ran.status_code == 200
