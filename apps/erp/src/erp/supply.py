"""Ripple analysis: what one material shortage does to stock, supply, production, sales."""

from __future__ import annotations

import math
from datetime import date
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


def available_to_promise(session, item_id: str) -> dict:
    """On hand + open production - committed sales."""
    on_hand = repo.stock_on_hand(session, item_id)

    Prod = MODELS["prod.order"]
    in_production = Decimal("0")
    for order in session.execute(select(Prod).where(Prod.item_id == item_id)).scalars():
        if order.status not in ("released", "in_progress"):
            continue
        in_production += max(
            Decimal("0"),
            _dec(order.qty_planned) - _dec(order.qty_completed),
        )

    SOL = MODELS["sales.order_line"]
    SO = MODELS["sales.order"]
    committed = Decimal("0")
    for line in session.execute(select(SOL).where(SOL.item_id == item_id)).scalars():
        order = session.get(SO, line.order_id)
        if order is None or order.status not in ("confirmed", "partially_delivered"):
            continue
        committed += max(Decimal("0"), _dec(line.qty) - _dec(line.shipped_qty))

    return {
        "on_hand": on_hand,
        "in_production": in_production,
        "committed": committed,
        "atp": on_hand + in_production - committed,
    }


def material_shortages(session, item, qty: Decimal) -> list[dict]:
    """Which components would run short if we built `qty` more."""
    bom = _active_bom(session, item.id)
    if bom is None:
        return []
    BomLine = MODELS["mdm.bom_line"]
    ratio = _dec(qty) / _dec(bom.base_qty or 1)
    out = []
    for line in session.execute(select(BomLine).where(BomLine.bom_id == bom.id)).scalars():
        required = _dec(line.qty) * ratio * (1 + _dec(line.scrap_pct) / 100)
        available = repo.stock_on_hand(session, line.component_id)
        if required > available:
            component = session.get(MODELS["mdm.item"], line.component_id)
            out.append({
                "code": component.code if component else line.component_id,
                "name": component.name if component else "",
                "required": required,
                "available": available,
                "shortage": required - available,
            })
    return out


def production_days(session, item, qty: Decimal) -> dict:
    """Rough capacity check: minutes by work center, then days at daily capacity."""
    routing = session.execute(
        select(MODELS["mdm.routing"]).where(
            MODELS["mdm.routing"].item_id == item.id,
            MODELS["mdm.routing"].status == "released",
        ).order_by(MODELS["mdm.routing"].created_at.desc())
    ).scalars().first()
    if routing is None:
        return {"minutes": Decimal("0"), "days": 0, "centers": []}

    RoutingOp = MODELS["mdm.routing_operation"]
    WorkCenter = MODELS["mdm.work_center"]
    by_center: dict[str, Decimal] = {}
    for op in session.execute(
        select(RoutingOp).where(RoutingOp.routing_id == routing.id)
    ).scalars():
        minutes = _dec(op.setup_min) + _dec(op.run_min_per_unit) * _dec(qty)
        by_center[op.work_center_id or "?"] = by_center.get(op.work_center_id or "?", Decimal("0")) + minutes

    centers = []
    worst = 0
    for center_id, minutes in by_center.items():
        center = session.get(WorkCenter, center_id) if center_id != "?" else None
        capacity = _dec(center.capacity_hours if center else 8) or Decimal("8")
        days = math.ceil(float(minutes / (capacity * 60)))
        centers.append({
            "code": center.code if center else "?",
            "name": center.name if center else "?",
            "hours": round(float(minutes / 60), 2),
            "capacity_hours": float(capacity),
            "days": days,
        })
        worst = max(worst, days)
    total_minutes = sum(by_center.values(), Decimal("0"))
    return {"minutes": total_minutes, "days": worst, "centers": centers}

def supplier_metrics(session, supplier) -> dict:
    """Delivery punctuality and incoming quality for one supplier."""
    Order = MODELS["purchase.order"]
    Receipt = MODELS["purchase.receipt"]
    Inspection = MODELS["qm.inspection"]

    orders = list(session.execute(select(Order).where(Order.supplier_id == supplier.id)).scalars())
    receipts = []
    receipt_ids: set[str] = set()
    deliveries = 0
    on_time = 0
    for order in orders:
        for receipt in session.execute(select(Receipt).where(Receipt.order_id == order.id)).scalars():
            late = bool(order.expected_date and receipt.receipt_date and receipt.receipt_date > order.expected_date)
            receipts.append({
                "order": order.number, "receipt": receipt.number,
                "receipt_date": receipt.receipt_date,
                "expected_date": order.expected_date,
                "late": late,
            })
            receipt_ids.add(receipt.id)
            deliveries += 1
            if not late:
                on_time += 1

    inspections = []
    passed = failed = 0
    for inspection in session.execute(select(Inspection)).scalars():
        if inspection.ref_type != "purchase.receipt" or inspection.ref_id not in receipt_ids:
            continue
        inspections.append({
            "number": inspection.number,
            "status": inspection.status,
            "date": inspection.inspection_date,
            "defect_qty": inspection.defect_qty,
        })
        if inspection.status == "pass":
            passed += 1
        elif inspection.status in ("fail", "partial"):
            failed += 1

    on_time_rate = on_time / deliveries if deliveries else 1.0
    quality_rate = passed / (passed + failed) if (passed + failed) else 1.0
    rating = round(100 * (0.6 * on_time_rate + 0.4 * quality_rate), 1)
    if rating >= 90:
        level = "low"
    elif rating >= 75:
        level = "normal"
    elif rating >= 60:
        level = "high"
    else:
        level = "critical"

    return {
        "supplier": supplier,
        "orders": orders,
        "receipts": receipts,
        "inspections": inspections,
        "deliveries": deliveries,
        "on_time": on_time,
        "on_time_rate": round(on_time_rate * 100, 1),
        "passed": passed,
        "failed": failed,
        "quality_rate": round(quality_rate * 100, 1),
        "rating": rating,
        "risk_level": level,
    }
