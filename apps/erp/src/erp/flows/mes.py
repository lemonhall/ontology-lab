"""MES flow: closing a downtime event and computing its duration."""

from __future__ import annotations

from datetime import datetime

from ..engine.service import handler


@handler("mes.downtime_close")
def downtime_close(ctx) -> dict:
    record = ctx.row
    now = datetime.now()
    if record.started_at is None:
        record.started_at = now
    record.ended_at = now
    delta = now - record.started_at
    record.minutes = max(1, int(delta.total_seconds() // 60))
    return {
        "minutes": record.minutes,
        "reason": record.reason,
        "work_center_id": record.work_center_id,
    }
