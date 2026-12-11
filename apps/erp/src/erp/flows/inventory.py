"""Inventory flows: cycle counting posts the difference as adjustments."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..engine import repo
from ..engine.repo import OperationError
from ..engine.service import handler
from .common import lines_of, stock_move


@handler("inventory.count_post")
def count_post(ctx) -> None:
    count = ctx.row
    if not count.warehouse_id:
        raise OperationError("盘点单需要指定仓库")
    lines = lines_of(ctx.session, "inv.count_line", "count_id", count.id)
    if not lines:
        raise OperationError("盘点单没有明细")

    for line in lines:
        on_hand = repo.stock_on_hand(ctx.session, line.item_id, count.warehouse_id)
        line.system_qty = on_hand
        diff = Decimal(str(line.counted_qty or 0)) - on_hand
        if diff == 0:
            continue
        item = ctx.get("mdm.item", line.item_id)
        stock_move(
            ctx,
            date=count.count_date or date.today(),
            kind="adjust_in" if diff > 0 else "adjust_out",
            item_id=line.item_id,
            warehouse_id=count.warehouse_id,
            qty=diff,
            unit_cost=item.standard_cost if item else 0,
            ref_type="inv.count",
            ref_id=count.id,
            lot_id=line.lot_id,
            note=f"盘点差异 {count.number}",
        )

@handler("inventory.lot_block")
def lot_block(ctx) -> dict:
    lot = ctx.row
    reason = str(ctx.param("reason") or "").strip()
    if lot.status != "blocked":
        lot.status = "blocked"
    if reason:
        lot.note = f"{lot.note or ''}｜冻结：{reason}".strip("｜")
    return {"lot": lot.number, "status": "blocked", "reason": reason}
