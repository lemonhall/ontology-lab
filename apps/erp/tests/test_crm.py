"""CRM: lead conversion, pipeline dashboard, service tickets."""

from __future__ import annotations


def _new_lead(client):
    response = client.post("/m/crm.lead/new", data={
        "name": "测试转化客户", "contact_name": "测试联系人",
        "phone": "138 0000 0000", "source": "website", "industry": "测试",
        "region": "西安", "estimated_value": "120000", "rating": "warm",
        "owner": "李明",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    lead_id = response.headers["location"].split("?")[0].rsplit("/", 1)[-1]
    client.post(f"/m/crm.lead/{lead_id}/t/contact")
    client.post(f"/m/crm.lead/{lead_id}/t/qualify")
    return lead_id


def test_lead_convert_creates_customer_and_opportunity(client):
    lead_id = _new_lead(client)
    response = client.post(f"/api/actions/crm.lead/{lead_id}/convert")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["customer_created"] is True
    assert result["opportunity"].startswith("OP-")

    lead = client.get(f"/api/crm.lead/{lead_id}").json()
    assert lead["status"] == "converted"
    assert lead["data"]["converted_customer_id"]

    opportunity = client.get(f"/api/crm.opportunity/{result['opportunity_id']}").json()
    assert opportunity["status"] == "prospecting"
    assert opportunity["data"]["customer_id"] == lead["data"]["converted_customer_id"]


def test_opportunity_stages_are_ordered(client):
    lead_id = _new_lead(client)
    converted = client.post(f"/api/actions/crm.lead/{lead_id}/convert").json()["result"]
    opp_id = converted["opportunity_id"]
    # 跳级应该被拒绝：prospecting 不能直接 propose
    response = client.post(f"/api/actions/crm.opportunity/{opp_id}/propose")
    assert response.status_code == 400
    assert "当前状态不允许" in response.json()["error"]


def test_opportunity_advances_and_wins(client):
    lead_id = _new_lead(client)
    converted = client.post(f"/api/actions/crm.lead/{lead_id}/convert").json()["result"]
    opp_id = converted["opportunity_id"]

    for event, expected in (("qualify", "qualification"), ("propose", "proposal"),
                            ("negotiate", "negotiation"), ("win", "won")):
        response = client.post(f"/api/actions/crm.opportunity/{opp_id}/{event}")
        assert response.status_code == 200, response.text
        assert client.get(f"/api/crm.opportunity/{opp_id}").json()["status"] == expected

    probability = client.get(f"/api/crm.opportunity/{opp_id}").json()["data"]["probability"]
    assert probability == 100


def test_crm_dashboard_renders(client):
    response = client.get("/crm")
    assert response.status_code == 200
    assert "CRM 看板" in response.text
    assert "在谈管道" in response.text


def test_ticket_resolve_requires_resolution(client):
    response = client.post("/m/crm.ticket/new", data={
        "customer_id": client.get("/api/mdm.customer?per=1").json()["rows"][0]["id"],
        "subject": "测试工单", "description": "测试", "severity": "normal",
        "owner": "马涛",
    }, follow_redirects=False)
    assert response.status_code == 303
    ticket_id = response.headers["location"].split("?")[0].rsplit("/", 1)[-1]
    client.post(f"/m/crm.ticket/{ticket_id}/t/start")

    failed = client.post(f"/m/crm.ticket/{ticket_id}/t/resolve", follow_redirects=False)
    assert failed.status_code == 303
    assert "error" in failed.headers["location"]

    client.post(f"/m/crm.ticket/{ticket_id}/edit", data={"resolution": "已更换密封件"})
    done = client.post(f"/m/crm.ticket/{ticket_id}/t/resolve")
    assert done.status_code in (200, 303)
    assert client.get(f"/api/crm.ticket/{ticket_id}").json()["status"] == "resolved"

def test_customer_360_renders(client):
    customer = client.get("/api/mdm.customer?per=1").json()["rows"][0]
    response = client.get(f"/crm/customer/{customer['id']}")
    assert response.status_code == 200
    assert "下一步建议" in response.text
    assert "时间线" in response.text

    listing = client.get("/crm/customers")
    assert listing.status_code == 200
    assert customer["data"]["code"] in listing.text


def test_customer_suggest_returns_rules(client):
    customer = client.get("/api/mdm.customer?per=1").json()["rows"][0]
    response = client.post(f"/api/actions/mdm.customer/{customer['id']}/suggest")
    assert response.status_code == 200, response.text
    suggestions = response.json()["result"]["suggestions"]
    assert isinstance(suggestions, list)
    for item in suggestions:
        assert item["action"] in ("create_lead", "create_activity")
        assert item["reason"]


def test_customer_create_lead_and_activity(client):
    customer = client.get("/api/mdm.customer?per=1").json()["rows"][0]
    lead = client.post(
        f"/api/actions/mdm.customer/{customer['id']}/create_lead",
        json={"title": "复购回访", "value": 50000},
    )
    assert lead.status_code == 200, lead.text
    assert lead.json()["result"]["lead"].startswith("LD-")

    activity = client.post(
        f"/api/actions/mdm.customer/{customer['id']}/create_activity",
        json={"type": "call", "subject": "催收电话", "due_days": 2},
    )
    assert activity.status_code == 200, activity.text
    assert activity.json()["result"]["subject"] == "催收电话"

def _smoking_ticket(client):
    tickets = client.get("/api/crm.ticket?per=50").json()["rows"]
    return next(t for t in tickets if t["data"]["subject"] == "设备冒烟")


def test_triage_suggests_urgent(client):
    ticket = _smoking_ticket(client)
    response = client.post(f"/api/actions/crm.ticket/{ticket['id']}/triage")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["severity"] == "urgent"
    assert any("紧急关键词" in reason for reason in result["reasons"])
    assert result["owner"] == "马涛"


def test_apply_triage_writes_back(client):
    ticket = _smoking_ticket(client)
    response = client.post(f"/api/actions/crm.ticket/{ticket['id']}/apply_triage")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    refreshed = client.get(f"/api/crm.ticket/{ticket['id']}").json()
    assert refreshed["data"]["severity"] == "urgent"
    assert refreshed["data"]["owner"] == result["applied_owner"]


def test_triage_page_renders(client):
    response = client.get("/crm/triage")
    assert response.status_code == 200
    assert "设备冒烟" in response.text
    assert "建议处理人" in response.text
