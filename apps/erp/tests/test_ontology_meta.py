"""Ontology layer: taxonomy, inference, health and competency questions."""

from __future__ import annotations


def test_taxonomy_and_subclass_facts(client):
    page = client.get("/ontology/overview")
    assert page.status_code == 200
    assert "party.business_partner" in page.text
    assert "doc.sales_document" in page.text

    assert client.post("/ontology/infer", follow_redirects=False).status_code == 303
    facts = client.get("/api/meta.inference?per=1000").json()["rows"]
    subjects = {row["data"]["subject"] for row in facts
                if row["data"]["predicate"] == "subClassOf"}
    assert {"sales.order", "purchase.order", "mdm.customer", "fin.journal"} <= subjects


def test_inference_materialises_inverse_and_bom(client):
    client.post("/ontology/infer", follow_redirects=False)
    facts = client.get("/api/meta.inference?per=1000").json()["rows"]
    assert any(row["data"]["predicate"] == "orders" for row in facts)
    assert any(row["data"]["predicate"] == "dependsOn" for row in facts)


def test_health_and_competency_questions(client):
    page = client.get("/ontology/overview")
    assert "本体体检" in page.text
    assert "胜任力问题" in page.text
    assert "CQ-01" in page.text


def test_relations_have_semantics(client):
    order = client.get("/graph.json").json()
    assert any(edge["source"] == "sales.order" for edge in order["edges"])
    page = client.get("/ontology/overview")
    assert "orders" in page.text
