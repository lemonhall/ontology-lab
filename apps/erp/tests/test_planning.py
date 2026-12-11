"""Planning actions: promise date, supplier risk, production delay."""

from __future__ import annotations


def _row(client, key, **match):
    rows = client.get(f"/api/{key}?per=100").json()["rows"]
    for row in rows:
        if all(row["data"].get(k) == v for k, v in match.items()):
            return row
    raise AssertionError(f"{key} not found for {match}")


def test_quotation_promise_writes_date(client):
    quote = _row(client, "sales.quotation")
    response = client.post(f"/api/actions/sales.quotation/{quote['id']}/promise")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["promised_date"]
    assert result["shortfall_total"] is not None
    refreshed = client.get(f"/api/sales.quotation/{quote['id']}").json()
    assert refreshed["data"]["promised_date"]


def test_supplier_assess_risk_writes_score(client):
    supplier = _row(client, "mdm.supplier", code="S-002")
    response = client.post(f"/api/actions/mdm.supplier/{supplier['id']}/assess_risk")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert 0 <= result["rating"] <= 100
    assert result["risk_level"] in ("low", "normal", "high", "critical")

    refreshed = client.get(f"/api/mdm.supplier/{supplier['id']}").json()
    assert float(refreshed["data"]["rating"]) == result["rating"]
    assert refreshed["data"]["risk_level"] == result["risk_level"]


def test_production_delay_shifts_dates(client):
    order = next(row for row in client.get("/api/prod.order?per=100").json()["rows"]
                 if row["data"]["status"] in ("released", "in_progress"))
    before = client.get(f"/api/prod.order/{order['id']}").json()["data"]
    response = client.post(f"/api/actions/prod.order/{order['id']}/delay", json={"days": 3})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["days"] == 3
    after = client.get(f"/api/prod.order/{order['id']}").json()["data"]
    if before.get("due_date") and after.get("due_date"):
        assert after["due_date"] > before["due_date"]
