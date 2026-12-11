"""Batch traceability across production, purchasing and sales.

The chain we need for a quality investigation:

    customer delivery → FG lot → production order → component lots → receipt → supplier

Every link already exists as a stock move with a lot_id, so tracing is a set of
joins rather than a new data structure.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select

from .engine import repo
from .engine.models import MODELS


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def lot_on_hand(session, lot_id: str, warehouse_id: str | None = None) -> Decimal:
    Move = MODELS["inv.move"]
    stmt = select(func.coalesce(func.sum(Move.qty), 0)).where(Move.lot_id == lot_id)
    if warehouse_id:
        stmt = stmt.where(Move.warehouse_id == warehouse_id)
    return _dec(session.execute(stmt).scalar_one())


def available_lots(session, item_id: str, warehouse_id: str) -> list[tuple[object, Decimal]]:
    """FIFO lots with positive quantity in a warehouse."""
    Lot = MODELS["inv.lot"]
    lots = session.execute(
        select(Lot).where(Lot.item_id == item_id, Lot.status == "available")
        .order_by(Lot.created_at.asc())
    ).scalars().all()
    out = []
    for lot in lots:
        qty = lot_on_hand(session, lot.id, warehouse_id)
        if qty > 0:
            out.append((lot, qty))
    return out


def _receipt_for_lot(session, lot_id: str):
    Line = MODELS["purchase.receipt_line"]
    Receipt = MODELS["purchase.receipt"]
    Order = MODELS["purchase.order"]
    Supplier = MODELS["mdm.supplier"]
    line = session.execute(
        select(Line).where(Line.lot_id == lot_id)
    ).scalars().first()
    if line is None:
        return None, None, None
    receipt = session.get(Receipt, line.receipt_id)
    order = session.get(Order, receipt.order_id) if receipt else None
    supplier = session.get(Supplier, order.supplier_id) if order else None
    return receipt, order, supplier


def trace_lot(session, lot_id: str) -> dict:
    Lot = MODELS["inv.lot"]
    Item = MODELS["mdm.item"]
    Order = MODELS["prod.order"]
    Move = MODELS["inv.move"]
    Delivery = MODELS["sales.delivery"]
    Customer = MODELS["mdm.customer"]

    lot = session.get(Lot, lot_id)
    if lot is None:
        raise ValueError("找不到批次")
    item = session.get(Item, lot.item_id)

    production = session.execute(
        select(Order).where(Order.output_lot_id == lot.id)
    ).scalars().first()

    components = []
    if production is not None:
        moves = session.execute(
            select(Move).where(
                Move.ref_type == "prod.order",
                Move.ref_id == production.id,
                Move.qty < 0,
                Move.lot_id.isnot(None),
            )
        ).scalars().all()
        for move in moves:
            component_lot = session.get(Lot, move.lot_id)
            component_item = session.get(Item, move.item_id)
            receipt, purchase_order, supplier = _receipt_for_lot(session, move.lot_id)
            source_order = None
            if receipt is None and component_lot is not None:
                source_order = session.execute(
                    select(Order).where(Order.output_lot_id == component_lot.id)
                ).scalars().first()
            components.append({
                "lot": component_lot.number if component_lot else move.lot_id,
                "item": component_item.code if component_item else move.item_id,
                "qty": abs(_dec(move.qty)),
                "receipt": receipt.number if receipt else None,
                "production_order": source_order.number if source_order else None,
                "purchase_order": purchase_order.number if purchase_order else None,
                "supplier": supplier.name if supplier else None,
            })

    deliveries = []
    moves = session.execute(
        select(Move).where(
            Move.lot_id == lot.id,
            Move.ref_type == "sales.delivery",
            Move.qty < 0,
        )
    ).scalars().all()
    for move in moves:
        delivery = session.get(Delivery, move.ref_id)
        customer = session.get(Customer, delivery.customer_id) if delivery else None
        deliveries.append({
            "delivery": delivery.number if delivery else move.ref_id,
            "customer": customer.name if customer else None,
            "qty": abs(_dec(move.qty)),
            "date": delivery.delivery_date.isoformat() if delivery and delivery.delivery_date else None,
        })

    return {
        "lot": {
            "id": lot.id,
            "number": lot.number,
            "item": item.code if item else lot.item_id,
            "item_name": item.name if item else "",
            "status": lot.status,
            "mfg_date": lot.mfg_date.isoformat() if lot.mfg_date else None,
        },
        "production": {
            "order": production.number,
            "status": production.status,
            "qty": str(production.qty_completed or production.qty_planned or 0),
        } if production else None,
        "components": components,
        "deliveries": deliveries,
        "remaining": lot_on_hand(session, lot.id),
    }
