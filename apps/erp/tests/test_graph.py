"""Graph data: schema graph and instance neighborhood."""

from __future__ import annotations


def test_schema_graph_has_nodes_and_edges(client):
    data = client.get("/graph.json").json()
    assert len(data["nodes"]) >= 80
    assert any(edge["source"] == "contract.clause" and edge["target"] == "contract.contract"
               for edge in data["edges"])


def test_instance_graph_for_contract(client):
    contract = client.get("/api/contract.contract?per=1").json()["rows"][0]
    data = client.get(f"/graph/instance/contract.contract/{contract['id']}").json()
    assert len(data["nodes"]) >= 4
    assert data["center"] == f"contract.contract:{contract['id']}"
    assert any("第" in node["label"] for node in data["nodes"] if node["entity"] == "contract.clause")
    assert data["edges"]


def test_graph_page_renders(client):
    response = client.get("/graph")
    assert response.status_code == 200
    assert "知识图谱" in response.text
