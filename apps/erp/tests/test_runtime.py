"""Runtime guarantees: preflight, execution events, idempotency, pending actions."""

from __future__ import annotations


def _new_downtime(client):
    wc = client.get("/api/mdm.work_center?per=1").json()["rows"][0]
    created = client.post("/m/mes.downtime/new", data={
        "work_center_id": wc["id"], "reason": "breakdown", "note": "runtime test",
    }, follow_redirects=False)
    assert created.status_code == 303
    return created.headers["location"].split("?")[0].rsplit("/", 1)[-1]


def test_preflight_returns_diff_without_persisting(client):
    record_id = _new_downtime(client)
    before = client.get(f"/api/mes.downtime/{record_id}").json()
    response = client.post(f"/api/actions/mes.downtime/{record_id}/close/validate")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["ok"] is True
    assert "status" in data["diff"]
    after = client.get(f"/api/mes.downtime/{record_id}").json()
    assert after["status"] == before["status"]
    assert after["data"]["minutes"] == before["data"]["minutes"]


def test_execution_is_recorded_and_replayed(client):
    record_id = _new_downtime(client)
    request_id = f"test-{record_id}"
    first = client.post(f"/api/actions/mes.downtime/{record_id}/close",
                        json={"_request_id": request_id})
    assert first.status_code == 200, first.text
    assert first.json()["kind"] == "transition"

    second = client.post(f"/api/actions/mes.downtime/{record_id}/close",
                         json={"_request_id": request_id})
    assert second.status_code == 200
    assert second.json().get("replay") is True

    executions = client.get("/api/meta.execution?per=100").json()["rows"]
    assert any(row["data"]["request_id"] == request_id for row in executions)


def test_pending_action_needs_confirmation(client):
    lot = client.get("/api/inv.lot?per=1").json()["rows"][0]
    response = client.post(f"/api/actions/inv.lot/{lot['id']}/block",
                           json={"reason": "runtime test"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["kind"] == "pending"
    assert data["pending_id"]

    confirmed = client.post(f"/api/actions/pending/{data['pending_id']}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    refreshed = client.get(f"/api/inv.lot/{lot['id']}").json()
    assert refreshed["data"]["status"] == "blocked"


def test_whatif_page(client):
    page = client.get("/whatif")
    assert page.status_code == 200
    assert "What-if" in page.text
    assert "最近执行" in page.text


def test_shacl_export(client):
    response = client.get("/ontology.shacl.ttl")
    assert response.status_code == 200
    assert "sh:NodeShape" in response.text
    assert "erp:sales_orderShape" in response.text


def test_findings_record_rule_version(client):
    findings = client.get("/api/meta.finding?per=100").json()["rows"]
    assert findings
    assert all(row["data"].get("rule_version") for row in findings)

def test_ontology_exports_parse_as_turtle(client):
    from rdflib import Graph

    for path in ("/ontology.ttl", "/ontology.shacl.ttl"):
        graph = Graph()
        graph.parse(data=client.get(path).text, format="turtle")
        assert len(graph) > 20, path

def test_form_create_and_update_are_recorded(client):
    wc = client.get("/api/mdm.work_center?per=1").json()["rows"][0]
    created = client.post("/m/mes.downtime/new", data={
        "work_center_id": wc["id"], "reason": "other", "note": "data entry",
    }, follow_redirects=False)
    assert created.status_code == 303
    record_id = created.headers["location"].split("?")[0].rsplit("/", 1)[-1]

    executions = client.get("/api/meta.execution?per=100").json()["rows"]
    assert any(row["data"]["kind"] == "create" and row["data"]["object_id"] == record_id
               for row in executions)

def test_additive_migration_adds_missing_column():
    import tempfile
    from pathlib import Path

    from sqlalchemy import inspect, text

    from erp.db import Database

    path = Path(tempfile.mkdtemp()) / "migrate.db"
    db = Database(path)
    db.create_all()
    with db.engine.begin() as conn:
        conn.execute(text('ALTER TABLE mes_downtime DROP COLUMN note'))
    assert "note" not in {c["name"] for c in inspect(db.engine).get_columns("mes_downtime")}

    db.create_all()
    assert "note" in {c["name"] for c in inspect(db.engine).get_columns("mes_downtime")}

def test_row_and_field_permissions(client):
    users = client.get("/api/auth.user?per=100").json()["rows"]
    sales02 = next(u for u in users if u["data"]["username"] == "sales02")

    scoped = client.__class__(client.app)
    scoped.cookies.set("erp_user", sales02["id"])
    orders = scoped.get("/api/sales.order?per=100").json()
    assert orders["total"] == 0

    customer = scoped.get("/api/mdm.customer?per=1").json()["rows"][0]
    assert "credit_limit" not in customer["data"]

    admin_customer = client.get("/api/mdm.customer?per=1").json()["rows"][0]
    assert "credit_limit" in admin_customer["data"]
