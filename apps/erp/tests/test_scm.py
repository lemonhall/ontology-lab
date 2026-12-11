"""Supply disruption: assess the ripple, then mitigate with a draft PO."""

from __future__ import annotations


def _event(client) -> str:
    suppliers = client.get("/api/mdm.supplier?per=100").json()["rows"]
    supplier = next(row for row in suppliers if row["data"]["code"] == "S-002")
    items = client.get("/api/mdm.item?per=100").json()["rows"]
    item = next(row for row in items if row["data"]["code"] == "RM-BEARING-6206")
    response = client.post("/m/scm.disruption/new", data={
        "supplier_id": supplier["id"], "item_id": item["id"],
        "qty_short": "100", "expected_date": "2026-12-01", "delay_days": "7",
        "severity": "high", "reason": "测试断供",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    event_id = response.headers["location"].split("?")[0].rsplit("/", 1)[-1]
    client.post(f"/m/scm.disruption/{event_id}/t/submit")
    return event_id


def test_seeded_disruption_exists(client):
    rows = client.get("/api/scm.disruption").json()["rows"]
    assert rows
    assert any(row["status"] in ("open", "assessed") for row in rows)


def test_assess_writes_impact_rows(client):
    event_id = _event(client)
    response = client.post(f"/api/actions/scm.disruption/{event_id}/assess")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert int(result["rows"]) >= 2
    assert "net" in result

    rows = client.get(f"/api/scm.impact?disruption_id={event_id}&per=50").json()["rows"]
    kinds = {row["data"]["kind"] for row in rows}
    assert {"stock", "summary"} <= kinds

    detail = client.get(f"/api/scm.disruption/{event_id}").json()
    assert detail["status"] == "assessed"


def test_expedite_creates_draft_purchase_order(client):
    event_id = _event(client)
    client.post(f"/api/actions/scm.disruption/{event_id}/assess")
    response = client.post(
        f"/api/actions/scm.disruption/{event_id}/expedite",
        json={"supplier_code": "S-004", "qty": 50},
    )
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["purchase_order"].startswith("PO-")

    order = client.get(f"/api/purchase.order/{result['purchase_order_id']}").json()
    assert order["status"] == "draft"
    assert float(order["data"]["total_amount"] or 0) >= 0


def test_expedite_rejects_unknown_supplier(client):
    event_id = _event(client)
    response = client.post(
        f"/api/actions/scm.disruption/{event_id}/expedite",
        json={"supplier_code": "NOPE"},
    )
    assert response.status_code == 400
    assert "找不到供应商" in response.json()["error"]


def test_inventory_position_tool(client):
    response = client.post("/tools/run", json={
        "name": "inventory_position",
        "args": {"item": "RM-BEARING-6206"},
    })
    assert response.status_code == 200, response.text
    body = response.json()["result"]
    assert body["item"]["code"] == "RM-BEARING-6206"
    assert "on_hand" in body and "net" in body
    assert isinstance(body["alternates"], list)


def test_disruption_page_renders(client):
    rows = client.get("/api/scm.disruption").json()["rows"]
    response = client.get(f"/m/scm.disruption/{rows[0]['id']}")
    assert response.status_code == 200
    assert "断供事件" in response.text
