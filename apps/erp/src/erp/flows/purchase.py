"""Procurement document flows: approve → receive → invoice → return."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler
from ..supply import supplier_metrics
from .common import (
    ACCOUNTS, inventory_account, lines_of, post_journal, stock_move, tax_rate,
)


@handler("purchase.requisition_approve")
def requisition_approve(ctx) -> None:
    pass


@handler("purchase.order_place")
def order_place(ctx) -> None:
    pass


@handler("purchase.supplier_assess_risk")
def supplier_assess_risk(ctx) -> dict:
    supplier = ctx.row
    metrics = supplier_metrics(ctx.session, supplier)
    supplier.rating = Decimal(str(metrics["rating"]))
    supplier.risk_level = metrics["risk_level"]
    return {
        "supplier": supplier.name,
        "deliveries": metrics["deliveries"],
        "on_time": metrics["on_time"],
        "on_time_rate": metrics["on_time_rate"],
        "passed": metrics["passed"],
        "failed": metrics["failed"],
        "quality_rate": metrics["quality_rate"],
        "rating": metrics["rating"],
        "risk_level": metrics["risk_level"],
    }


def _sync_order_status(session, order) -> None:
    lines = lines_of(session, "purchase.order_line", "order_id", order.id)
    if not lines:
        return
    ordered = sum((l.qty or 0) for l in lines)
    received = sum((l.received_qty or 0) for l in lines)
    if ordered <= 0 or received <= 0:
        return
    new_status = "received" if received >= ordered - Decimal("0.001") else "partially_received"
    if order.status in ("ordered", "partially_received", "received"):
        order.status = new_status


@handler("purchase.receipt_post")
def receipt_post(ctx) -> None:
    receipt = ctx.row
    lines = lines_of(ctx.session, "purchase.receipt_line", "receipt_id", receipt.id)
    if not lines:
        raise OperationError("收货单没有明细")
    if not receipt.warehouse_id:
        raise OperationError("收货单需要指定入库仓库")

    order = ctx.get("purchase.order", receipt.order_id)
    for line in lines:
        qty = Decimal(str(line.qty or 0))
        if qty <= 0:
            raise OperationError("收货数量必须大于 0")
        item = ctx.get("mdm.item", line.item_id)
        order_line = ctx.get("purchase.order_line", line.order_line_id)
        unit_cost = order_line.unit_price if order_line is not None else (item.standard_cost if item else 0)
        lot_id = line.lot_id
        if item is not None and item.lot_controlled and not lot_id:
            lot = ctx.create(
                "inv.lot",
                item_id=item.id,
                mfg_date=date.today(),
                status="available",
                note=f"收货 {receipt.number}",
            )
            lot_id = lot.id
            line.lot_id = lot_id
        stock_move(
            ctx,
            date=receipt.receipt_date or date.today(),
            kind="receipt",
            item_id=line.item_id,
            warehouse_id=receipt.warehouse_id,
            qty=qty,
            unit_cost=unit_cost,
            ref_type="purchase.receipt",
            ref_id=receipt.id,
            lot_id=lot_id,
        )
        if order_line is not None:
            order_line.received_qty = (order_line.received_qty or 0) + qty

    if order is not None:
        _sync_order_status(ctx.session, order)


def _check_three_way(ctx, invoice) -> None:
    order = ctx.get("purchase.order", invoice.order_id)
    if order is None:
        return
    received_by_item: dict[str, Decimal] = {}
    for order_line in lines_of(ctx.session, "purchase.order_line", "order_id", order.id):
        received_by_item[order_line.item_id] = (
            received_by_item.get(order_line.item_id, Decimal("0")) + (order_line.received_qty or 0)
        )
    for line in lines_of(ctx.session, "purchase.invoice_line", "invoice_id", invoice.id):
        received = received_by_item.get(line.item_id, Decimal("0"))
        if Decimal(str(line.qty or 0)) > received + Decimal("0.001"):
            item = ctx.get("mdm.item", line.item_id)
            code = item.code if item else line.item_id
            raise OperationError(
                f"三单匹配失败：物料 {code} 发票数量 {line.qty} 超过已收货 {received}"
            )


@handler("purchase.invoice_post")
def invoice_post(ctx) -> None:
    invoice = ctx.row
    lines = lines_of(ctx.session, "purchase.invoice_line", "invoice_id", invoice.id)
    if not lines:
        raise OperationError("发票没有明细")
    _check_three_way(ctx, invoice)

    subtotal = Decimal("0")
    tax = Decimal("0")
    stock_debit: dict[str, Decimal] = {}
    for line in lines:
        base = Decimal(str(line.qty or 0)) * Decimal(str(line.unit_price or 0))
        subtotal += base
        item = ctx.get("mdm.item", line.item_id)
        tax_code_id = line.tax_code_id or (item.tax_code_id if item else None)
        tax += base * tax_rate(ctx.session, tax_code_id) / 100
        code = inventory_account(item) if item else ACCOUNTS["raw"]
        stock_debit[code] = stock_debit.get(code, Decimal("0")) + base

    invoice.subtotal = subtotal
    invoice.tax_amount = tax
    invoice.total_amount = subtotal + tax

    entries = [(code, amount, 0) for code, amount in stock_debit.items()]
    entries.append((ACCOUNTS["tax"], tax, 0))
    entries.append((ACCOUNTS["ap"], 0, invoice.total_amount))
    post_journal(
        ctx,
        date=invoice.invoice_date or date.today(),
        memo=f"采购发票 {invoice.number}",
        source_type="purchase.invoice",
        source_id=invoice.id,
        lines=entries,
    )

    order = ctx.get("purchase.order", invoice.order_id)
    if order is not None and order.status in ("ordered", "partially_received", "received"):
        order.status = "invoiced"


@handler("purchase.invoice_void")
def invoice_void(ctx) -> None:
    invoice = ctx.row
    if invoice.status == "draft":
        return
    entries = [(ACCOUNTS["ap"], invoice.total_amount or 0, 0),
               (ACCOUNTS["tax"], 0, invoice.tax_amount or 0),
               (ACCOUNTS["raw"], 0, invoice.subtotal or 0)]
    post_journal(
        ctx,
        date=date.today(),
        memo=f"冲销采购发票 {invoice.number}",
        source_type="purchase.invoice",
        source_id=invoice.id,
        lines=entries,
    )
    invoice.status = "void"


@handler("purchase.return_ship")
def return_ship(ctx) -> None:
    ret = ctx.row
    qty = Decimal(str(ret.qty_total or 0))
    if qty <= 0:
        raise OperationError("退货数量必须大于 0")
    if not ret.warehouse_id:
        raise OperationError("退货单需要指定仓库")
    item = ctx.get("mdm.item", ret.item_id)
    stock_move(
        ctx,
        date=ret.return_date or date.today(),
        kind="purchase_return",
        item_id=ret.item_id,
        warehouse_id=ret.warehouse_id,
        qty=-qty,
        unit_cost=item.standard_cost if item else 0,
        ref_type="purchase.return",
        ref_id=ret.id,
    )
    amount = Decimal(str(ret.amount or 0))
    if amount > 0:
        post_journal(
            ctx,
            date=ret.return_date or date.today(),
            memo=f"采购退货 {ret.number}",
            source_type="purchase.return",
            source_id=ret.id,
            lines=[
                (ACCOUNTS["ap"], amount, 0),
                (ACCOUNTS["raw"], 0, amount),
            ],
        )
