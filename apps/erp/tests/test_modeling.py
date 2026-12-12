"""Model workbench, versions, lineage and quality."""

from __future__ import annotations


def test_model_page_and_annotations(client):
    page = client.get("/model?entity=mdm.customer")
    assert page.status_code == 200
    assert "客户名称" in page.text

    saved = client.post("/model/annotate", data={
        "entity_key": "mdm.customer",
        "alias_name": "客户法定名称",
        "desc_name": "工商登记名称",
        "tags_name": "主数据,PII",
        "std_name": "PII-NAME",
    }, follow_redirects=False)
    assert saved.status_code == 303
    page = client.get("/model?entity=mdm.customer")
    assert "客户法定名称" in page.text


def test_release_and_diff(client):
    before = client.get("/api/meta.model_release?per=100").json()["total"]
    response = client.post("/model/release", data={"note": "测试版本"},
                           follow_redirects=False)
    assert response.status_code == 303
    after = client.get("/api/meta.model_release?per=100").json()["total"]
    assert after == before + 1
    page = client.get("/model/versions")
    assert "测试版本" in page.text


def test_lineage_upstream_and_downstream(client):
    page = client.get("/lineage?entity=sales.order&field=total_amount")
    assert page.status_code == 200
    assert "sales.order_line.qty" in page.text
    assert "sales.invoice.total_amount" in page.text


def test_quality_run_and_profile(client):
    rule = client.get("/api/meta.quality_rule?per=1").json()["rows"][0]
    response = client.post(f"/quality/run/{rule['id']}", follow_redirects=False)
    assert response.status_code == 303

    results = client.get("/api/meta.quality_result?per=100").json()["rows"]
    assert any(row["data"]["rule_id"] == rule["id"] for row in results)

    profile = client.get("/quality?profile=mdm.customer")
    assert profile.status_code == 200
    assert "字段剖析" in profile.text
