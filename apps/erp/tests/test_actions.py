"""Action layer: discovery, typed parameters, guards and audit."""

from __future__ import annotations

import pytest


def _first(client, key: str) -> dict:
    return client.get(f"/api/{key}?per=1").json()["rows"][0]


def _new_order(client, qty: str = "2", price: str = "100") -> str:
    customer = _first(client, "mdm.customer")["id"]
    response = client.post("/m/sales.order/new", data={
        "customer_id": customer, "order_date": "2026-03-01",
    }, follow_redirects=False)
    assert response.status_code == 303
    order_id = response.headers["location"].split("?")[0].rsplit("/", 1)[-1]

    item = next(row for row in client.get("/api/mdm.item?per=100").json()["rows"]
                if row["data"]["type"] == "fg")
    line = client.post("/m/sales.order_line/new", data={
        "order_id": order_id, "line_no": "10", "item_id": item["id"],
        "qty": qty, "unit_price": price,
    }, follow_redirects=False)
    assert line.status_code == 303
    client.post(f"/api/actions/sales.order/{order_id}/recalculate", json={})
    return order_id


def test_action_catalog(client):
    catalog = client.get("/api/actions/sales.order").json()
    by_name = {a["name"]: a for a in catalog["actions"]}
    assert {"confirm", "recalculate", "apply_discount"} <= set(by_name)
    assert by_name["confirm"]["kind"] == "transition"
    discount = by_name["apply_discount"]
    assert discount["kind"] == "action"
    assert discount["params"][0]["name"] == "pct"
    assert discount["params"][0]["max"] == 50


def test_object_actions_reflect_state(client):
    order_id = _new_order(client)
    data = client.get(f"/api/actions/sales.order/{order_id}").json()
    assert data["status"] == "draft"
    assert "apply_discount" in data["enabled"]
    assert "recalculate" in data["enabled"]

    client.post(f"/api/actions/sales.order/{order_id}/confirm")
    data = client.get(f"/api/actions/sales.order/{order_id}").json()
    assert data["status"] == "confirmed"
    assert "apply_discount" in data["enabled"]

    invoiced = next(row for row in client.get("/api/sales.order?per=100").json()["rows"]
                    if row["status"] == "invoiced")
    data = client.get(f"/api/actions/sales.order/{invoiced['id']}").json()
    assert "apply_discount" not in data["enabled"]
    reason = {a["name"]: a["reason"] for a in data["actions"]}
    assert reason["apply_discount"]


def test_apply_discount_changes_total_and_audits(client):
    order_id = _new_order(client, qty="2", price="100")
    before = client.get(f"/api/sales.order/{order_id}").json()["data"]["total_amount"]
    assert before == pytest.approx(200.0)

    response = client.post(f"/api/actions/sales.order/{order_id}/apply_discount",
                           json={"pct": 10})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["kind"] == "action"
    assert body["result"]["pct"] == "10.00"

    after = client.get(f"/api/sales.order/{order_id}").json()["data"]["total_amount"]
    assert after == pytest.approx(180.0)

    detail = client.get(f"/m/sales.order/{order_id}")
    assert "action:apply_discount" in detail.text


def test_discount_param_validation(client):
    order_id = _new_order(client)
    out_of_range = client.post(f"/api/actions/sales.order/{order_id}/apply_discount",
                               json={"pct": 80})
    assert out_of_range.status_code == 422
    assert "pct" in out_of_range.json()["errors"]

    missing = client.post(f"/api/actions/sales.order/{order_id}/apply_discount", json={})
    assert missing.status_code == 422


def test_discount_guard_by_state(client):
    invoiced = next(row for row in client.get("/api/sales.order?per=100").json()["rows"]
                    if row["status"] == "invoiced")
    response = client.post(f"/api/actions/sales.order/{invoiced['id']}/apply_discount",
                           json={"pct": 10})
    assert response.status_code == 400
    assert "不允许" in response.json()["error"]


def test_recalculate_returns_totals(client):
    order_id = _new_order(client, qty="3", price="50")
    response = client.post(f"/api/actions/sales.order/{order_id}/recalculate", json={})
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["total_amount"] == "150.00"
    assert result["qty_total"] == "3.000"


def test_transition_runs_through_action_endpoint(client):
    order_id = _new_order(client)
    response = client.post(f"/api/actions/sales.order/{order_id}/confirm")
    assert response.status_code == 200
    assert response.json()["kind"] == "transition"
    assert client.get(f"/api/sales.order/{order_id}").json()["status"] == "confirmed"


def test_unknown_action_is_rejected(client):
    order_id = _new_order(client)
    response = client.post(f"/api/actions/sales.order/{order_id}/self_destruct", json={})
    assert response.status_code == 400
    assert "未知操作" in response.json()["error"]


def test_action_through_ui(client):
    order_id = _new_order(client, qty="2", price="100")
    response = client.post(f"/m/sales.order/{order_id}/a/apply_discount",
                           data={"pct": "10"}, follow_redirects=False)
    assert response.status_code == 303
    assert "error" not in response.headers["location"]
    assert client.get(f"/api/sales.order/{order_id}").json()["data"]["total_amount"] == pytest.approx(180.0)
