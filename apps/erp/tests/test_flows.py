"""End-to-end document flows on the seeded demo company."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import func, select

from erp.engine import repo, service
from erp.engine.models import MODELS
from erp.engine.repo import OperationError


def _first(session, key):
    return session.execute(select(MODELS[key])).scalars().first()


def _item(session, code):
    return session.execute(
        select(MODELS["mdm.item"]).where(MODELS["mdm.item"].code == code)
    ).scalars().one()


def _journal_totals(session):
    JL = MODELS["fin.journal_line"]
    J = MODELS["fin.journal"]
    debit, credit = session.execute(
        select(func.sum(JL.debit), func.sum(JL.credit))
        .join(J, JL.journal_id == J.id)
        .where(J.status == "posted")
    ).one()
    return Decimal(str(debit or 0)), Decimal(str(credit or 0))


def test_sales_order_to_cash(session):
    customer = _first(session, "mdm.customer")
    warehouse = session.execute(
        select(MODELS["mdm.warehouse"]).where(MODELS["mdm.warehouse"].code == "WH-FG")
    ).scalars().one()
    item = _item(session, "FG-GB-100")
    before = repo.stock_on_hand(session, item.id)

    order = repo.create(session, "sales.order", {
        "customer_id": customer.id, "order_date": "2026-02-02",
        "delivery_date": "2026-02-10", "warehouse_id": warehouse.id,
    }, "t")
    repo.create(session, "sales.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "2", "unit_price": "2350",
    }, "t")
    service.apply_transition(session, "sales.order", order.id, "confirm", "t")
    session.refresh(order)
    assert order.status == "confirmed"
    assert order.total_amount == Decimal("4700")

    delivery = repo.create(session, "sales.delivery", {
        "customer_id": customer.id, "order_id": order.id,
        "delivery_date": "2026-02-10", "warehouse_id": warehouse.id,
    }, "t")
    line = session.execute(
        select(MODELS["sales.order_line"]).where(MODELS["sales.order_line"].order_id == order.id)
    ).scalars().one()
    repo.create(session, "sales.delivery_line", {
        "delivery_id": delivery.id, "order_line_id": line.id,
        "item_id": item.id, "qty": "2",
    }, "t")
    service.apply_transition(session, "sales.delivery", delivery.id, "post", "t")

    assert repo.stock_on_hand(session, item.id) == before - 2
    session.refresh(order)
    assert order.status == "delivered"

    invoice = repo.create(session, "sales.invoice", {
        "customer_id": customer.id, "order_id": order.id, "delivery_id": delivery.id,
        "invoice_date": "2026-02-11", "due_date": "2026-03-13",
    }, "t")
    repo.create(session, "sales.invoice_line", {
        "invoice_id": invoice.id, "item_id": item.id, "qty": "2", "unit_price": "2350",
    }, "t")
    service.apply_transition(session, "sales.invoice", invoice.id, "post", "t")
    session.refresh(invoice)
    assert invoice.subtotal == Decimal("4700")
    assert invoice.tax_amount == Decimal("611.00")
    assert invoice.total_amount == Decimal("5311.00")

    bank = _first(session, "fin.bank_account")
    payment = repo.create(session, "fin.payment", {
        "direction": "in", "partner_type": "customer", "partner_id": customer.id,
        "partner_name": customer.name, "date": "2026-02-20", "amount": "5311",
        "method": "bank", "bank_account_id": bank.id,
        "ref_type": "sales.invoice", "ref_id": invoice.id,
    }, "t")
    service.apply_transition(session, "fin.payment", payment.id, "post", "t")
    session.refresh(invoice)
    assert invoice.status == "paid"

    debit, credit = _journal_totals(session)
    assert debit == credit


def test_delivery_cannot_oversell(session):
    customer = _first(session, "mdm.customer")
    warehouse = session.execute(
        select(MODELS["mdm.warehouse"]).where(MODELS["mdm.warehouse"].code == "WH-FG")
    ).scalars().one()
    item = _item(session, "FG-GB-100")
    order = repo.create(session, "sales.order", {
        "customer_id": customer.id, "order_date": "2026-02-02",
    }, "t")
    repo.create(session, "sales.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "9999", "unit_price": "1",
    }, "t")
    service.apply_transition(session, "sales.order", order.id, "confirm", "t")
    delivery = repo.create(session, "sales.delivery", {
        "customer_id": customer.id, "order_id": order.id,
        "delivery_date": "2026-02-10", "warehouse_id": warehouse.id,
    }, "t")
    line = session.execute(
        select(MODELS["sales.order_line"]).where(MODELS["sales.order_line"].order_id == order.id)
    ).scalars().one()
    repo.create(session, "sales.delivery_line", {
        "delivery_id": delivery.id, "order_line_id": line.id,
        "item_id": item.id, "qty": "9999",
    }, "t")
    with pytest.raises(OperationError):
        service.apply_transition(session, "sales.delivery", delivery.id, "post", "t")


def test_purchase_receipt_increases_stock(session):
    supplier = _first(session, "mdm.supplier")
    warehouse = session.execute(
        select(MODELS["mdm.warehouse"]).where(MODELS["mdm.warehouse"].code == "WH-RAW")
    ).scalars().one()
    item = _item(session, "RM-STEEL-45")
    before = repo.stock_on_hand(session, item.id)

    order = repo.create(session, "purchase.order", {
        "supplier_id": supplier.id, "order_date": "2026-02-02",
        "expected_date": "2026-02-09", "warehouse_id": warehouse.id,
    }, "t")
    repo.create(session, "purchase.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "100", "unit_price": "6.5",
    }, "t")
    for event in ("submit", "approve", "order"):
        service.apply_transition(session, "purchase.order", order.id, event, "t")

    receipt = repo.create(session, "purchase.receipt", {
        "supplier_id": supplier.id, "order_id": order.id,
        "receipt_date": "2026-02-09", "warehouse_id": warehouse.id,
    }, "t")
    order_line = session.execute(
        select(MODELS["purchase.order_line"])
        .where(MODELS["purchase.order_line"].order_id == order.id)
    ).scalars().one()
    repo.create(session, "purchase.receipt_line", {
        "receipt_id": receipt.id, "order_line_id": order_line.id,
        "item_id": item.id, "qty": "100",
    }, "t")
    service.apply_transition(session, "purchase.receipt", receipt.id, "post", "t")

    assert repo.stock_on_hand(session, item.id) == before + 100
    session.refresh(order_line)
    assert order_line.received_qty == Decimal("100")
    session.refresh(order)
    assert order.status == "received"

    invoice = repo.create(session, "purchase.invoice", {
        "supplier_id": supplier.id, "order_id": order.id, "receipt_id": receipt.id,
        "invoice_date": "2026-02-10", "due_date": "2026-03-12",
    }, "t")
    repo.create(session, "purchase.invoice_line", {
        "invoice_id": invoice.id, "item_id": item.id, "qty": "100", "unit_price": "6.5",
    }, "t")
    service.apply_transition(session, "purchase.invoice", invoice.id, "post", "t")
    session.refresh(invoice)
    assert invoice.total_amount == Decimal("734.50")

    debit, credit = _journal_totals(session)
    assert debit == credit


def test_purchase_invoice_three_way_match_blocks_overbilling(session):
    supplier = _first(session, "mdm.supplier")
    item = _item(session, "RM-STEEL-45")
    order = repo.create(session, "purchase.order", {
        "supplier_id": supplier.id, "order_date": "2026-02-02",
    }, "t")
    repo.create(session, "purchase.order_line", {
        "order_id": order.id, "item_id": item.id, "qty": "10", "unit_price": "6.5",
    }, "t")
    invoice = repo.create(session, "purchase.invoice", {
        "supplier_id": supplier.id, "order_id": order.id, "invoice_date": "2026-02-10",
    }, "t")
    repo.create(session, "purchase.invoice_line", {
        "invoice_id": invoice.id, "item_id": item.id, "qty": "10", "unit_price": "6.5",
    }, "t")
    with pytest.raises(OperationError):
        service.apply_transition(session, "purchase.invoice", invoice.id, "post", "t")


def test_production_release_and_complete(session):
    item = _item(session, "FG-FL-200")
    before = repo.stock_on_hand(session, item.id)
    steel = _item(session, "RM-STEEL-45")
    steel_before = repo.stock_on_hand(session, steel.id)
    warehouse = session.execute(
        select(MODELS["mdm.warehouse"]).where(MODELS["mdm.warehouse"].code == "WH-FG")
    ).scalars().one()

    order = repo.create(session, "prod.order", {
        "item_id": item.id, "qty_planned": "10", "start_date": "2026-02-02",
        "due_date": "2026-02-05", "warehouse_id": warehouse.id,
    }, "t")
    service.apply_transition(session, "prod.order", order.id, "release", "t")
    components = session.execute(
        select(MODELS["prod.order_component"])
        .where(MODELS["prod.order_component"].order_id == order.id)
    ).scalars().all()
    assert components, "release must explode the BOM"
    service.apply_transition(session, "prod.order", order.id, "start", "t")
    service.apply_transition(session, "prod.order", order.id, "complete", "t")

    assert repo.stock_on_hand(session, item.id) == before + 10
    assert repo.stock_on_hand(session, steel.id) < steel_before
    session.refresh(order)
    assert order.status == "completed"
    assert order.actual_cost > 0

    debit, credit = _journal_totals(session)
    assert debit == credit


def test_transition_out_of_order_is_rejected(session):
    item = _item(session, "FG-RD-50")
    warehouse = _first(session, "mdm.warehouse")
    order = repo.create(session, "prod.order", {
        "item_id": item.id, "qty_planned": "1", "warehouse_id": warehouse.id,
    }, "t")
    with pytest.raises(OperationError):
        service.apply_transition(session, "prod.order", order.id, "complete", "t")


def test_manual_journal_must_balance(session):
    journal = repo.create(session, "fin.journal", {
        "date": "2026-02-02", "memo": "测试",
    }, "t")
    account = session.execute(select(MODELS["mdm.account"])).scalars().first()
    repo.create(session, "fin.journal_line", {
        "journal_id": journal.id, "account_id": account.id, "debit": "100",
    }, "t")
    with pytest.raises(OperationError):
        service.apply_transition(session, "fin.journal", journal.id, "post", "t")
