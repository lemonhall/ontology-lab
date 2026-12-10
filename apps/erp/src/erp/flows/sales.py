"""Sales document flows: confirm → deliver → invoice → return."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..engine import repo
from ..engine.repo import OperationError
from ..engine.service import handler
from .common import (
    ACCOUNTS, lines_of, post_journal, require_stock, stock_move, tax_rate,
)


def recalc_order(session, order) -> None:
    lines = lines_of(session, "sales.order_line", "order_id", order.id)
    order.total_amount = sum((l.qty or 0) * (l.unit_price or 0) for l in lines)
    order.qty_total = sum(l.qty or 0 for l in lines)


def _open_ar(session, customer_id: str) -> Decimal:
    model = repo.MODELS["sales.invoice"]
    rows = session.execute(
        select(model).where(
            model.customer_id == customer_id,
            model.status.in_(("posted", "partially_paid")),
        )
    ).scalars().all()
    return sum(((r.total_amount or 0) - (r.paid_amount or 0)) for r in rows)


@handler("sales.order_confirm")
def order_confirm(ctx) -> None:
    order = ctx.row
    recalc_order(ctx.session, order)
    customer = ctx.get("mdm.customer", order.customer_id)
    if customer and (customer.credit_limit or 0) > 0:
        used = _open_ar(ctx.session, customer.id)
        if used + (order.total_amount or 0) > customer.credit_limit:
            raise OperationError(
                f"超出客户信用额度：已占用 {used:,.2f}，本次 {order.total_amount:,.2f}，"
                f"额度 {customer.credit_limit:,.2f}"
            )


@handler("sales.order_close")
def order_close(ctx) -> None:
    _sync_order_status(ctx.session, ctx.row)


@handler("sales.order_cancel")
def order_cancel(ctx) -> None:
    pass


def _sync_order_status(session, order) -> None:
    lines = lines_of(session, "sales.order_line", "order_id", order.id)
    if not lines:
        return
    ordered = sum((l.qty or 0) for l in lines)
    shipped = sum((l.shipped_qty or 0) for l in lines)
    if ordered <= 0:
        return
    if shipped >= ordered - Decimal("0.001"):
        new_status = "delivered"
    elif shipped > 0:
        new_status = "partially_delivered"
    else:
        return
    if order.status in ("confirmed", "partially_delivered", "delivered"):
        order.status = new_status


@handler("sales.delivery_post")
def delivery_post(ctx) -> None:
    delivery = ctx.row
    if not delivery.warehouse_id:
        raise OperationError("发货单需要指定发货仓库")
    lines = lines_of(ctx.session, "sales.delivery_line", "delivery_id", delivery.id)
    if not lines:
        raise OperationError("发货单没有明细")

    order = ctx.get("sales.order", delivery.order_id)
    amount = Decimal("0")
    for line in lines:
        qty = Decimal(str(line.qty or 0))
        if qty <= 0:
            raise OperationError("发货数量必须大于 0")
        item = ctx.get("mdm.item", line.item_id)
        order_line = ctx.get("sales.order_line", line.order_line_id)
        require_stock(ctx.session, line.item_id, delivery.warehouse_id, qty)
        stock_move(
            ctx,
            date=delivery.delivery_date or date.today(),
            kind="sales_out",
            item_id=line.item_id,
            warehouse_id=delivery.warehouse_id,
            qty=-qty,
            unit_cost=item.standard_cost if item else 0,
            ref_type="sales.delivery",
            ref_id=delivery.id,
        )
        if order_line is not None:
            order_line.shipped_qty = (order_line.shipped_qty or 0) + qty
            amount += qty * (order_line.unit_price or 0)
        else:
            amount += qty * (item.sale_price if item else 0)

    delivery.amount = amount
    if order is not None:
        _sync_order_status(ctx.session, order)


@handler("sales.invoice_post")
def invoice_post(ctx) -> None:
    invoice = ctx.row
    lines = lines_of(ctx.session, "sales.invoice_line", "invoice_id", invoice.id)
    if not lines:
        raise OperationError("发票没有明细")

    subtotal = Decimal("0")
    tax = Decimal("0")
    for line in lines:
        base = Decimal(str(line.qty or 0)) * Decimal(str(line.unit_price or 0))
        subtotal += base
        item = ctx.get("mdm.item", line.item_id)
        tax_code_id = line.tax_code_id or (item.tax_code_id if item else None)
        tax += base * tax_rate(ctx.session, tax_code_id) / 100

    invoice.subtotal = subtotal
    invoice.tax_amount = tax
    invoice.total_amount = subtotal + tax

    post_journal(
        ctx,
        date=invoice.invoice_date or date.today(),
        memo=f"销售发票 {invoice.number}",
        source_type="sales.invoice",
        source_id=invoice.id,
        lines=[
            (ACCOUNTS["ar"], invoice.total_amount, 0),
            (ACCOUNTS["revenue"], 0, subtotal),
            (ACCOUNTS["tax"], 0, tax),
        ],
    )

    order = ctx.get("sales.order", invoice.order_id)
    if order is not None and order.status in ("confirmed", "partially_delivered", "delivered"):
        order.status = "invoiced"


@handler("sales.invoice_void")
def invoice_void(ctx) -> None:
    invoice = ctx.row
    if invoice.status == "draft":
        return
    post_journal(
        ctx,
        date=date.today(),
        memo=f"冲销销售发票 {invoice.number}",
        source_type="sales.invoice",
        source_id=invoice.id,
        lines=[
            (ACCOUNTS["revenue"], invoice.subtotal or 0, 0),
            (ACCOUNTS["tax"], invoice.tax_amount or 0, 0),
            (ACCOUNTS["ar"], 0, invoice.total_amount or 0),
        ],
    )
    invoice.status = "void"


@handler("sales.return_receive")
def return_receive(ctx) -> None:
    ret = ctx.row
    qty = Decimal(str(ret.qty_total or 0))
    if qty <= 0:
        raise OperationError("退货数量必须大于 0")
    item = ctx.get("mdm.item", ret.item_id)
    if not ret.warehouse_id:
        raise OperationError("退货单需要指定仓库")
    stock_move(
        ctx,
        date=ret.return_date or date.today(),
        kind="sales_return",
        item_id=ret.item_id,
        warehouse_id=ret.warehouse_id,
        qty=qty,
        unit_cost=item.standard_cost if item else 0,
        ref_type="sales.return",
        ref_id=ret.id,
    )
    amount = Decimal(str(ret.amount or 0))
    if amount > 0:
        post_journal(
            ctx,
            date=ret.return_date or date.today(),
            memo=f"销售退货 {ret.number}",
            source_type="sales.return",
            source_id=ret.id,
            lines=[
                (ACCOUNTS["revenue"], amount, 0),
                (ACCOUNTS["ar"], 0, amount),
            ],
        )
