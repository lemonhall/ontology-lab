"""Ripple analysis: what one material shortage does to stock, supply, production, sales."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from .engine import repo
from .engine.models import MODELS


def find_item(session, value: str):
    Item = MODELS["mdm.item"]
    if not value:
        return None
    item = session.get(Item, value)
    if item is not None:
        return item
    return session.execute(select(Item).where(Item.code == value)).scalars().first()


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def _active_bom(session, item_id: str):
    Bom = MODELS["mdm.bom"]
    return session.execute(
        select(Bom).where(Bom.item_id == item_id, Bom.status == "released")
        .order_by(Bom.created_at.desc())
    ).scalars().first()


def bom_qty_per(session, parent_item_id: str, component_id: str) -> Decimal:
    """How much of the component one unit of the parent consumes."""
    bom = _active_bom(session, parent_item_id)
    if bom is None:
        return Decimal("0")
    BomLine = MODELS["mdm.bom_line"]
    total = Decimal("0")
    for line in session.execute(select(BomLine).where(BomLine.bom_id == bom.id)).scalars():
        if line.component_id == component_id:
            total += _dec(line.qty) * (1 + _dec(line.scrap_pct) / 100)
    return total / _dec(bom.base_qty or 1)


def position(session, item, exclude_supplier_id: str | None = None) -> dict:
    """Everything known about one item's supply/demand balance."""
    on_hand = repo.stock_on_hand(session, item.id)
    safety = _dec(item.safety_stock)

    in_transit = []
    POL = MODELS["purchase.order_line"]
    PO = MODELS["purchase.order"]
    for line in session.execute(select(POL).where(POL.item_id == item.id)).scalars():
        order = session.get(PO, line.order_id)
        if order is None or order.status not in ("ordered", "partially_received"):
            continue
        remaining = _dec(line.qty) - _dec(line.received_qty)
        if remaining <= 0:
            continue
        in_transit.append({
            "ref_type": "purchase.order", "ref_id": order.id,
            "label": order.number, "qty": remaining,
            "due_date": order.expected_date,
            "note": f"供应商 {order.supplier_id[:8]} · 状态 {order.status}",
        })

    production = []
    Comp = MODELS["prod.order_component"]
    Prod = MODELS["prod.order"]
    for comp in session.execute(select(Comp).where(Comp.item_id == item.id)).scalars():
        order = session.get(Prod, comp.order_id)
        if order is None or order.status not in ("released", "in_progress"):
            continue
        remaining = _dec(comp.qty_required) - _dec(comp.qty_issued)
        if remaining <= 0:
            continue
        production.append({
            "ref_type": "prod.order", "ref_id": order.id,
            "label": order.number, "qty": remaining,
            "due_date": order.due_date, "note": "生产订单组件需求",
        })

    sales = []
    SOL = MODELS["sales.order_line"]
    SO = MODELS["sales.order"]
    for line in session.execute(select(SOL)).scalars():
        order = session.get(SO, line.order_id)
        if order is None or order.status not in ("confirmed", "partially_delivered"):
            continue
        if line.item_id == item.id:
            per = Decimal("1")
        else:
            per = bom_qty_per(session, line.item_id, item.id)
        if per <= 0:
            continue
        remaining = (_dec(line.qty) - _dec(line.shipped_qty)) * per
        if remaining <= 0:
            continue
        sales.append({
            "ref_type": "sales.order", "ref_id": order.id,
            "label": order.number, "qty": remaining,
            "due_date": order.delivery_date,
            "note": f"客户订单 {order.customer_id[:8]} 的承诺需求",
        })

    in_transit_total = sum((row["qty"] for row in in_transit), Decimal("0"))
    production_total = sum((row["qty"] for row in production), Decimal("0"))
    sales_total = sum((row["qty"] for row in sales), Decimal("0"))
    net = on_hand + in_transit_total - production_total - sales_total - safety

    Supplier = MODELS["mdm.supplier"]
    alternates = [
        {"code": s.code, "name": s.name, "lead_time_days": s.lead_time_days}
        for s in session.execute(
            select(Supplier).where(Supplier.active.is_(True))
        ).scalars()
        if s.id != exclude_supplier_id
    ][:8]

    return {
        "item": {"id": item.id, "code": item.code, "name": item.name,
                 "uom": item.uom_id, "standard_cost": str(item.standard_cost or 0)},
        "on_hand": on_hand, "safety": safety,
        "in_transit": in_transit, "in_transit_total": in_transit_total,
        "production": production, "production_total": production_total,
        "sales": sales, "sales_total": sales_total,
        "net": net, "alternates": alternates,
    }
