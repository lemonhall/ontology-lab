"""Handlers for supply disruption: assess the ripple, then mitigate."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from ..engine import repo
from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler
from ..supply import position


def _clear_impacts(ctx, disruption) -> None:
    for row in ctx.lines("scm.impact", "disruption_id"):
        ctx.session.delete(row)
    ctx.session.flush()


def _write_impacts(ctx, disruption, pos) -> int:
    _clear_impacts(ctx, disruption)
    item = ctx.get("mdm.item", disruption.item_id)
    count = 0

    ctx.create(
        "scm.impact", disruption_id=disruption.id, kind="stock",
        label=item.code if item else disruption.item_id,
        qty=pos["on_hand"], note=f"安全库存 {pos['safety']}",
    )
    count += 1
    for row in pos["in_transit"]:
        ctx.create(
            "scm.impact", disruption_id=disruption.id, kind="in_transit",
            ref_type=row["ref_type"], ref_id=row["ref_id"], label=row["label"],
            qty=row["qty"], due_date=row["due_date"], note=row["note"],
        )
        count += 1
    for row in pos["production"]:
        ctx.create(
            "scm.impact", disruption_id=disruption.id, kind="production",
            ref_type=row["ref_type"], ref_id=row["ref_id"], label=row["label"],
            qty=row["qty"], due_date=row["due_date"], note=row["note"],
        )
        count += 1
    for row in pos["sales"]:
        ctx.create(
            "scm.impact", disruption_id=disruption.id, kind="sales",
            ref_type=row["ref_type"], ref_id=row["ref_id"], label=row["label"],
            qty=row["qty"], due_date=row["due_date"], note=row["note"],
        )
        count += 1

    ctx.create(
        "scm.impact", disruption_id=disruption.id, kind="summary",
        label="净缺口（现有+在途-生产-销售-安全库存）",
        qty=pos["net"],
        note="负数表示按当前供给会缺料",
    )
    return count + 1


@handler("scm.assess")
def assess(ctx) -> dict:
    disruption = ctx.row
    item = ctx.get("mdm.item", disruption.item_id)
    if item is None:
        raise OperationError("事件没有关联物料")
    pos = position(ctx.session, item, disruption.supplier_id)
    count = _write_impacts(ctx, disruption, pos)
    return {
        "item": item.code,
        "on_hand": str(pos["on_hand"]),
        "in_transit": str(pos["in_transit_total"]),
        "production_demand": str(pos["production_total"]),
        "sales_demand": str(pos["sales_total"]),
        "net": str(pos["net"]),
        "rows": count,
    }


@handler("scm.reassess")
def reassess(ctx) -> dict:
    disruption = ctx.row
    item = ctx.get("mdm.item", disruption.item_id)
    if item is None:
        raise OperationError("事件没有关联物料")
    pos = position(ctx.session, item, disruption.supplier_id)
    count = _write_impacts(ctx, disruption, pos)
    return {"net": str(pos["net"]), "rows": count}


@handler("scm.expedite")
def expedite(ctx) -> dict:
    disruption = ctx.row
    code = str(ctx.param("supplier_code") or "").strip()
    Supplier = MODELS["mdm.supplier"]
    supplier = ctx.session.execute(
        select(Supplier).where(Supplier.code == code)
    ).scalars().first()
    if supplier is None:
        raise OperationError(f"找不到供应商编码 {code}")

    item = ctx.get("mdm.item", disruption.item_id)
    if item is None:
        raise OperationError("事件没有关联物料")
    qty = Decimal(str(ctx.param("qty") or disruption.qty_short or 0))
    if qty <= 0:
        raise OperationError("补单数量必须大于 0")
    price = Decimal(str(ctx.param("price") or item.standard_cost or 0))

    warehouse = item.default_warehouse_id
    if not warehouse:
        Warehouse = MODELS["mdm.warehouse"]
        warehouse = ctx.session.execute(select(Warehouse)).scalars().first()
        warehouse = warehouse.id if warehouse else None
    if not warehouse:
        raise OperationError("没有可用仓库，无法补单")

    order_date = date.today()
    expected = order_date + timedelta(days=int(supplier.lead_time_days or 7))
    order = ctx.create(
        "purchase.order",
        supplier_id=supplier.id,
        order_date=order_date,
        expected_date=expected,
        currency="CNY",
        payment_term_id=supplier.payment_term_id,
        warehouse_id=warehouse,
        buyer="agent",
        note=f"断供补单，来源 {disruption.number}",
    )
    ctx.create(
        "purchase.order_line",
        order_id=order.id, line_no=10, item_id=item.id,
        qty=qty, unit_price=price, tax_code_id=item.tax_code_id,
    )
    return {
        "purchase_order": order.number,
        "purchase_order_id": order.id,
        "supplier": supplier.name,
        "qty": str(qty),
        "price": str(price),
        "expected_date": str(expected),
    }
