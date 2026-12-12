"""Contract ontology and the three review rules."""

from __future__ import annotations


def _contract(client):
    return client.get("/api/contract.contract?per=10").json()["rows"][0]


def test_contract_list_and_detail(client):
    contract = _contract(client)
    listing = client.get("/contracts")
    assert listing.status_code == 200
    assert contract["data"]["number"] in listing.text

    detail = client.get(f"/contracts/{contract['id']}")
    assert detail.status_code == 200
    assert "保密条款与知识产权再许可条款冲突" in detail.text
    assert "付款义务早于交付义务" in detail.text
    assert "对方可在未通知情况下转让合同" in detail.text


def test_contract_review_action(client):
    contract = _contract(client)
    response = client.post(f"/api/actions/contract.contract/{contract['id']}/review")
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["rules"] >= 3
    assert result["hits"] >= 3


def test_contract_demo_renders(client):
    page = client.get("/demo/contract")
    assert page.status_code == 200
    for step in range(0, 6):
        response = client.post("/demo/api/contract/goto", json={"step": step})
        assert response.status_code == 200, response.text
        assert response.json()["step"] == step
