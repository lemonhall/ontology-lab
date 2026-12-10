"""The generic engine: numbering, validation, formulas, audit, delete guards."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from erp.engine import repo
from erp.engine.models import MODELS
from erp.engine.repo import OperationError, ValidationError


def _setup(session):
    uom = repo.create(session, "mdm.uom", {"code": "T-PCS", "name": "件", "decimals": 0}, "t")
    item = repo.create(session, "mdm.item", {
        "code": "T-ITEM-1", "name": "测试物料", "type": "raw",
        "uom_id": uom.id, "standard_cost": "10", "sale_price": "20",
    }, "t")
    return uom, item


def test_create_generates_number_and_defaults(session):
    uom, _item = _setup(session)
    order = repo.create(session, "sales.order", {
        "customer_id": _customer_id(session), "order_date": "2026-01-05",
    }, "tester")
    assert order.number.startswith("SO-")
    assert order.status == "draft"
    assert order.created_by == "tester"


def _customer_id(session):
    customer = session.execute(select(MODELS["mdm.customer"])).scalars().first()
    return customer.id


def test_validation_required_enum_unique(session):
    uom, _ = _setup(session)
    with pytest.raises(ValidationError) as exc:
        repo.create(session, "mdm.item", {"name": "缺编码", "type": "bogus", "uom_id": uom.id}, "t")
    errors = exc.value.errors
    assert "code" in errors
    assert "type" in errors

    with pytest.raises(ValidationError) as exc:
        repo.create(session, "mdm.item", {
            "code": "T-ITEM-1", "name": "重复编码", "type": "raw", "uom_id": uom.id,
        }, "t")
    assert "code" in exc.value.errors


def test_constraint_expression_blocks_bad_row(session):
    customer = _customer_id(session)
    order = repo.create(session, "sales.order", {"customer_id": customer, "order_date": "2026-01-05"}, "t")
    item = session.execute(select(MODELS["mdm.item"])).scalars().first()
    with pytest.raises(ValidationError):
        repo.create(session, "sales.order_line", {
            "order_id": order.id, "item_id": item.id, "qty": "0", "unit_price": "10",
        }, "t")


def test_formula_field_is_computed_not_stored(session):
    customer = _customer_id(session)
    order = repo.create(session, "sales.order", {"customer_id": customer, "order_date": "2026-01-05"}, "t")
    item = session.execute(select(MODELS["mdm.item"])).scalars().first()
    line = repo.create(session, "sales.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "3", "unit_price": "12.5",
    }, "t")
    view = repo.view(REGISTRY_line(), line, repo.RefIndex(session))
    assert view.raw["amount"] == Decimal("37.50")
    assert "amount" not in {c.name for c in line.__table__.columns}


def REGISTRY_line():
    from erp.onto import REGISTRY

    return REGISTRY.get("sales.order_line")


def test_update_is_audited(session):
    _uom, item = _setup(session)
    before = repo.audit_trail(session, "mdm.item", item.id)
    assert before[0].action == "create"
    repo.update(session, "mdm.item", item.id, {"sale_price": "33.5"}, "t2")
    trail = repo.audit_trail(session, "mdm.item", item.id)
    assert trail[0].action == "update"
    assert "sale_price" in trail[0].changes


def test_delete_blocked_by_children(session):
    customer = _customer_id(session)
    order = repo.create(session, "sales.order", {"customer_id": customer, "order_date": "2026-01-05"}, "t")
    item = session.execute(select(MODELS["mdm.item"])).scalars().first()
    repo.create(session, "sales.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "1", "unit_price": "10",
    }, "t")
    with pytest.raises(OperationError):
        repo.delete(session, "sales.order", order.id, "t")


def test_delete_referenced_record_is_blocked(session):
    supplier = session.execute(select(MODELS["mdm.supplier"])).scalars().first()
    with pytest.raises(OperationError):
        repo.delete(session, "mdm.supplier", supplier.id, "t")


def test_list_search_and_filter(session):
    rows, total = repo.list_rows(session, "mdm.item", q="齿轮箱")
    assert total >= 1
    assert all("齿轮箱" in r.label or "齿轮箱" in str(r.raw) for r in rows)
    rows, total = repo.list_rows(session, "mdm.item", filters={"type": "fg"})
    assert total >= 1
    assert all(r.raw["type"] == "fg" for r in rows)
