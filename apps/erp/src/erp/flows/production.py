"""Production flows: BOM explosion on release, material issue + cost on completion."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from ..engine import repo
from ..engine.repo import OperationError
from ..engine.service import handler
from ..traceability import available_lots
from .common import ACCOUNTS, lines_of, post_journal, require_stock, stock_move


def _active_bom(session, item_id: str):
    model = repo.MODELS["mdm.bom"]
    return session.execute(
        select(model).where(model.item_id == item_id, model.status == "released")
        .order_by(model.created_at.desc())
    ).scalars().first()


def _active_routing(session, item_id: str):
    model = repo.MODELS["mdm.routing"]
    return session.execute(
        select(model).where(model.item_id == item_id, model.status == "released")
        .order_by(model.created_at.desc())
    ).scalars().first()


def _labor_cost(session, order) -> Decimal:
    total = Decimal("0")
    for report in lines_of(session, "prod.report", "order_id", order.id):
        wc = repo.get(session, "mdm.work_center", report.work_center_id) if report.work_center_id else None
        rate = Decimal(str(wc.cost_rate or 0)) if wc else Decimal("0")
        total += Decimal(str(report.hours or 0)) * rate
    return total


@handler("production.order_release")
def order_release(ctx) -> None:
    order = ctx.row
    qty = Decimal(str(order.qty_planned or 0))
    if qty <= 0:
        raise OperationError("计划数量必须大于 0")

    bom = ctx.get("mdm.bom", order.bom_id) or _active_bom(ctx.session, order.item_id)
    if bom is None:
        raise OperationError("该物料没有生效的 BOM，无法下达")
    routing = ctx.get("mdm.routing", order.routing_id) or _active_routing(ctx.session, order.item_id)

    # Re-release safety: drop any previously exploded components.
    for existing in lines_of(ctx.session, "prod.order_component", "order_id", order.id):
        ctx.session.delete(existing)
    ctx.session.flush()

    ratio = qty / Decimal(str(bom.base_qty or 1))
    material = Decimal("0")
    for bom_line in lines_of(ctx.session, "mdm.bom_line", "bom_id", bom.id):
        needed = (Decimal(str(bom_line.qty or 0)) * ratio
                  * (1 + Decimal(str(bom_line.scrap_pct or 0)) / 100))
        ctx.create(
            "prod.order_component",
            order_id=order.id,
            line_no=bom_line.line_no,
            item_id=bom_line.component_id,
            qty_required=needed,
            qty_issued=0,
        )
        component = ctx.get("mdm.item", bom_line.component_id)
        material += needed * (Decimal(str(component.standard_cost or 0)) if component else Decimal("0"))

    labor = Decimal("0")
    if routing is not None:
        for op in lines_of(ctx.session, "mdm.routing_operation", "routing_id", routing.id):
            wc = ctx.get("mdm.work_center", op.work_center_id)
            minutes = Decimal(str(op.setup_min or 0)) + Decimal(str(op.run_min_per_unit or 0)) * qty
            labor += (minutes / 60) * (Decimal(str(wc.cost_rate or 0)) if wc else Decimal("0"))

    order.standard_cost = material + labor


@handler("production.order_complete")
def order_complete(ctx) -> None:
    order = ctx.row
    components = lines_of(ctx.session, "prod.order_component", "order_id", order.id)
    if not components:
        raise OperationError("该生产订单没有组件，不能完工")

    qty_done = Decimal(str(order.qty_completed or order.qty_planned or 0))
    if qty_done <= 0:
        raise OperationError("完工数量必须大于 0")

    material = Decimal("0")
    for component in components:
        issue = Decimal(str(component.qty_required or 0)) - Decimal(str(component.qty_issued or 0))
        item = ctx.get("mdm.item", component.item_id)
        unit_cost = Decimal(str(item.standard_cost or 0)) if item else Decimal("0")
        if issue > 0:
            issue_warehouse = (item.default_warehouse_id if item and item.default_warehouse_id
                               else order.warehouse_id)
            require_stock(ctx.session, component.item_id, issue_warehouse, issue)
            remaining = issue
            if item is not None and item.lot_controlled:
                while remaining > 0:
                    candidates = available_lots(ctx.session, component.item_id, issue_warehouse)
                    if not candidates:
                        raise OperationError(f"{item.code} 没有可用批次")
                    lot, lot_qty = candidates[0]
                    take = min(remaining, lot_qty)
                    stock_move(
                        ctx,
                        date=order.start_date or date.today(),
                        kind="consumption",
                        item_id=component.item_id,
                        warehouse_id=issue_warehouse,
                        qty=-take,
                        unit_cost=unit_cost,
                        ref_type="prod.order",
                        ref_id=order.id,
                        lot_id=lot.id,
                    )
                    remaining -= take
            else:
                stock_move(
                    ctx,
                    date=order.start_date or date.today(),
                    kind="consumption",
                    item_id=component.item_id,
                    warehouse_id=issue_warehouse,
                    qty=-issue,
                    unit_cost=unit_cost,
                    ref_type="prod.order",
                    ref_id=order.id,
                )
            component.qty_issued = Decimal(str(component.qty_issued or 0)) + issue
        material += Decimal(str(component.qty_required or 0)) * unit_cost

    labor = _labor_cost(ctx.session, order)
    total = material + labor
    order.qty_completed = qty_done
    order.actual_cost = total

    out_item = ctx.get("mdm.item", order.item_id)
    out_lot = None
    if out_item is not None and out_item.lot_controlled:
        expiry = None
        if out_item.shelf_life_days:
            expiry = date.today() + timedelta(days=int(out_item.shelf_life_days))
        out_lot = ctx.create(
            "inv.lot", item_id=out_item.id, mfg_date=date.today(),
            expiry_date=expiry, status="available",
            note=f"生产订单 {order.number}",
        )
        order.output_lot_id = out_lot.id

    stock_move(
        ctx,
        date=order.due_date or date.today(),
        kind="production_in",
        item_id=order.item_id,
        warehouse_id=((out_item.default_warehouse_id or order.warehouse_id)
                      if out_item is not None else order.warehouse_id),
        qty=qty_done,
        unit_cost=(total / qty_done) if qty_done else 0,
        ref_type="prod.order",
        ref_id=order.id,
        lot_id=out_lot.id if out_lot else None,
    )

    entries = [(ACCOUNTS["fg"], total, 0)]
    if material > 0:
        entries.append((ACCOUNTS["raw"], 0, material))
    if labor > 0:
        entries.append((ACCOUNTS["salary"], 0, labor))
    balance = total - material - labor
    if balance != 0:
        entries.append((ACCOUNTS["overhead"], 0, balance) if balance > 0
                       else (ACCOUNTS["overhead"], -balance, 0))
    post_journal(
        ctx,
        date=order.due_date or date.today(),
        memo=f"生产完工 {order.number}",
        source_type="prod.order",
        source_id=order.id,
        lines=entries,
    )

@handler("production.order_delay")
def order_delay(ctx) -> dict:
    days = int(ctx.param("days") or 0)
    if days <= 0:
        raise OperationError("顺延天数必须大于 0")
    order = ctx.row
    if order.start_date:
        order.start_date = order.start_date + timedelta(days=days)
    if order.due_date:
        order.due_date = order.due_date + timedelta(days=days)
    return {
        "days": days,
        "start_date": order.start_date.isoformat() if order.start_date else None,
        "due_date": order.due_date.isoformat() if order.due_date else None,
    }
