"""Quality flows: trace a complaint back through lots, then contain it."""

from __future__ import annotations

from ..engine.repo import OperationError
from ..engine.service import handler
from ..traceability import trace_lot


@handler("quality.ncr_trace")
def ncr_trace(ctx) -> dict:
    ncr = ctx.row
    if not ncr.lot_id:
        raise OperationError("不合格报告没有关联批次，无法追溯")
    return trace_lot(ctx.session, ncr.lot_id)


@handler("quality.ncr_contain")
def ncr_contain(ctx) -> dict:
    ncr = ctx.row
    if not ncr.lot_id:
        raise OperationError("不合格报告没有关联批次，无法围堵")
    chain = trace_lot(ctx.session, ncr.lot_id)
    lot = ctx.get("inv.lot", ncr.lot_id)
    if lot is None:
        raise OperationError("批次不存在")
    lot.status = "blocked"
    note = f"质量围堵 {ncr.number}"
    lot.note = f"{lot.note or ''}｜{note}".strip("｜")
    return {
        "lot": lot.number,
        "status": "blocked",
        "remaining": str(chain["remaining"]),
        "deliveries": chain["deliveries"],
        "components": chain["components"],
    }
