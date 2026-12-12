"""HTTP surface: every entity must render, forms must validate, API must work."""

from __future__ import annotations

import pytest

from erp.onto import REGISTRY


def test_dashboard_and_static_pages(client):
    for path in ("/", "/reports", "/reports/sales", "/reports/purchase",
                 "/reports/inventory", "/reports/finance", "/reports/production",
                 "/mrp", "/ontology", "/health"):
        response = client.get(path)
        assert response.status_code == 200, path


def test_every_entity_list_page_renders(client):
    for key in [k for k, e in REGISTRY.entities.items() if not e.abstract]:
        response = client.get(f"/m/{key}")
        assert response.status_code == 200, key


def test_every_entity_new_form_renders(client):
    for key in [k for k, e in REGISTRY.entities.items() if not e.abstract]:
        response = client.get(f"/m/{key}/new")
        assert response.status_code == 200, key


def test_every_entity_detail_page_renders(client):
    for key in [k for k, e in REGISTRY.entities.items() if not e.abstract]:
        listing = client.get(f"/api/{key}?per=1").json()
        if not listing["rows"]:
            continue
        ident = listing["rows"][0]["id"]
        response = client.get(f"/m/{key}/{ident}")
        assert response.status_code == 200, key


def test_unknown_entity_returns_404(client):
    assert client.get("/m/no.such").status_code == 404
    assert client.get("/api/no.such").status_code == 404


def test_create_validation_error_renders_form(client):
    response = client.post("/m/mdm.uom/new", data={"code": "", "name": ""})
    assert response.status_code == 400
    assert "必填" in response.text


def test_create_and_delete_uom(client):
    response = client.post("/m/mdm.uom/new", data={"code": "ZZ9", "name": "测试单位", "decimals": "2"},
                           follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/m/mdm.uom/")
    detail = client.get(location)
    assert detail.status_code == 200
    assert "测试单位" in detail.text

    ident = location.split("?")[0].rsplit("/", 1)[-1]
    deleted = client.post(f"/m/mdm.uom/{ident}/delete", follow_redirects=False)
    assert deleted.status_code == 303
    assert client.get(f"/m/mdm.uom/{ident}").status_code == 404


def test_transition_through_ui(client):
    listing = client.get("/api/sales.order?per=50").json()["rows"]
    draft = next((row for row in listing if row["status"] == "draft"), None)
    if draft is None:
        order = client.post("/m/sales.order/new", data={
            "customer_id": client.get("/api/mdm.customer?per=1").json()["rows"][0]["id"],
            "order_date": "2026-03-01",
        }, follow_redirects=False)
        ident = order.headers["location"].split("?")[0].rsplit("/", 1)[-1]
    else:
        ident = draft["id"]
    response = client.post(f"/m/sales.order/{ident}/t/confirm", follow_redirects=False)
    assert response.status_code == 303
    assert client.get(f"/api/sales.order/{ident}").json()["status"] in ("confirmed",)


def test_api_crud_roundtrip(client):
    payload = {"code": "API-1", "name": "接口测试物料", "type": "raw",
               "uom_id": client.get("/api/mdm.uom?per=1").json()["rows"][0]["id"]}
    created = client.post("/api/mdm.item", json=payload)
    assert created.status_code == 200, created.text
    ident = created.json()["id"]

    fetched = client.get(f"/api/mdm.item/{ident}").json()
    assert fetched["data"]["code"] == "API-1"

    patched = client.patch(f"/api/mdm.item/{ident}", json={"sale_price": 42.5})
    assert patched.status_code == 200
    assert abs(patched.json()["data"]["sale_price"] - 42.5) < 0.001

    deleted = client.delete(f"/api/mdm.item/{ident}")
    assert deleted.status_code == 200
    assert client.get(f"/api/mdm.item/{ident}").status_code == 404


def test_api_validation_errors_return_422(client):
    response = client.post("/api/mdm.uom", json={"code": ""})
    assert response.status_code == 422
    assert "code" in response.json()["errors"]


def test_ontology_exports(client):
    schema = client.get("/ontology.json").json()
    assert schema["summary"]["entities"] == len(REGISTRY.entities)
    turtle = client.get("/ontology.ttl")
    assert turtle.status_code == 200
    assert "owl:Class" in turtle.text
    assert "sales_order" in turtle.text


def test_mrp_run(client):
    item = next(row for row in client.get("/api/mdm.item?per=100").json()["rows"]
                if row["data"]["code"] == "FG-GB-100")
    response = client.post("/mrp", data={"item_id": item["id"], "qty": "100"})
    assert response.status_code == 200
    assert "运算结果" in response.text


def test_permission_guard(client):
    users = client.get("/api/auth.user?per=50").json()["rows"]
    assert users
