"""Traceability: a complaint can be traced from lot to supplier."""

from __future__ import annotations


def _complaint(client):
    return next(row for row in client.get("/api/qm.ncr?per=50").json()["rows"]
                if row["data"]["source"] == "客户投诉")


def test_ncr_trace_returns_full_chain(client):
    ncr = _complaint(client)
    response = client.post(f"/api/actions/qm.ncr/{ncr['id']}/trace")
    assert response.status_code == 200, response.text
    chain = response.json()["result"]
    assert chain["lot"]["item"] == "FG-GB-100"
    assert chain["production"] is not None
    assert chain["components"], "components should be traced"
    assert any(row["supplier"] for row in chain["components"])
    assert chain["deliveries"]


def test_delivery_lines_carry_lots(client):
    lines = client.get("/api/sales.delivery_line?per=100").json()["rows"]
    assert any(row["data"]["lot_id"] for row in lines)


def test_production_order_has_output_lot(client):
    orders = client.get("/api/prod.order?per=100").json()["rows"]
    assert any(row["data"]["output_lot_id"] for row in orders)
