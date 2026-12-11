"""Sales document flows: confirm → deliver → invoice → return."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from ..engine import repo
from ..engine.repo import OperationError
from ..engine.service import handler
from ..supply import available_to_promise, material_shortages, production_days
from ..traceability import available_lots
from .common import (
    ACCOUNTS, lines_of, post_journal, require_stock, stock_move, tax_rate,
)


def recalc_order(session, order) -> None:
    lines = lines_of(session, "sales.order_line", "order_id", order.id)
    total = sum(((l.qty or 0) * (l.unit_price or 0) for l in lines), Decimal("0"))
    qty = sum((l.qty or 0 for l in lines), Decimal("0"))
    order.total_amount = total.quantize(Decimal("0.01"))
    order.qty_total = qty.quantize(Decimal("0.001"))


def _open_ar(session, customer_id: str) -> Decimal:
    model = repo.MODELS["sales.invoice"]
    rows = session.execute(
        select(model).where(
            model.customer_id == customer_id,
            model.status.in_(("posted", "partially_paid")),
        )
    ).scalars().all()
    return sum(((r.total_amount or 0) - (r.paid_amount or 0)) for r in rows)


@handler("sales.quotation_promise")
def quotation_promise(ctx) -> dict:
    quote = ctx.row
    lines = lines_of(ctx.session, "sales.quotation_line", "quotation_id", quote.id)
    if not lines:
        raise OperationError("报价单没有明细，无法测算")

    plans = []
    shortfall_total = Decimal("0")
    worst_days = 0
    for line in lines:
        item = ctx.get("mdm.item", line.item_id)
        if item is None:
            continue
        qty = Decimal(str(line.qty or 0))
        atp = available_to_promise(ctx.session, item.id)
        gap = max(Decimal("0"), qty - max(Decimal("0"), atp["atp"]))
        materials = material_shortages(ctx.session, item, gap) if gap > 0 else []
        capacity = production_days(ctx.session, item, gap) if gap > 0 else {
            "days": 0, "centers": [], "minutes": Decimal("0"),
        }
        lead_days = capacity["days"] + (2 if gap > 0 else 0)
        worst_days = max(worst_days, lead_days)
        shortfall_total += gap
        plans.append({
            "item": item.code,
            "qty": str(qty),
            "on_hand": str(atp["on_hand"]),
            "in_production": str(atp["in_production"]),
            "committed": str(atp["committed"]),
            "atp": str(atp["atp"]),
            "shortfall": str(gap),
            "materials": [
                {"code": m["code"], "required": str(m["required"]),
                 "available": str(m["available"]), "shortage": str(m["shortage"])}
                for m in materials
            ],
            "capacity": {
                "days": capacity["days"],
                "centers": capacity["centers"],
            },
            "lead_days": lead_days,
        })

    promised = date.today() + timedelta(days=max(worst_days, 1))
    quote.promised_date = promised
    return {
        "promised_date": promised.isoformat(),
        "requested_date": quote.requested_date.isoformat() if quote.requested_date else None,
        "shortfall_total": str(shortfall_total),
        "lines": plans,
    }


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


@handler("sales.order_recalculate")
def order_recalculate(ctx) -> dict:
    recalc_order(ctx.session, ctx.row)
    return {
        "total_amount": str(ctx.row.total_amount or 0),
        "qty_total": str(ctx.row.qty_total or 0),
    }


@handler("sales.order_apply_discount")
def order_apply_discount(ctx) -> dict:
    percent = Decimal(str(ctx.param("pct", 0)))
    if percent <= 0:
        raise OperationError("折扣比例必须大于 0")
    factor = (Decimal("100") - percent) / Decimal("100")
    lines = lines_of(ctx.session, "sales.order_line", "order_id", ctx.row.id)
    if not lines:
        raise OperationError("订单没有明细，无法折扣")
    for line in lines:
        line.unit_price = (Decimal(str(line.unit_price or 0)) * factor).quantize(Decimal("0.01"))
    recalc_order(ctx.session, ctx.row)
    return {
        "pct": str(percent),
        "total_amount": str(ctx.row.total_amount or 0),
        "lines": len(lines),
    }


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
        remaining = qty
        if item is not None and item.lot_controlled:
            while remaining > 0:
                candidates = available_lots(ctx.session, line.item_id, delivery.warehouse_id)
                if not candidates:
                    raise OperationError(f"{item.code} 没有可用批次")
                lot, lot_qty = candidates[0]
                take = min(remaining, lot_qty)
                stock_move(
                    ctx,
                    date=delivery.delivery_date or date.today(),
                    kind="sales_out",
                    item_id=line.item_id,
                    warehouse_id=delivery.warehouse_id,
                    qty=-take,
                    unit_cost=item.standard_cost,
                    ref_type="sales.delivery",
                    ref_id=delivery.id,
                    lot_id=lot.id,
                )
                if not line.lot_id:
                    line.lot_id = lot.id
                remaining -= take
        else:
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
