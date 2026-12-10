"""Small flows that do not deserve a file of their own."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from ..engine.service import handler
from .common import ACCOUNTS, post_journal


@handler("hr.payroll_pay")
def payroll_pay(ctx) -> None:
    payroll = ctx.row
    net = (Decimal(str(payroll.base or 0))
           + Decimal(str(payroll.allowance or 0))
           - Decimal(str(payroll.deduction or 0)))
    if net <= 0:
        return
    post_journal(
        ctx,
        date=date.today(),
        memo=f"工资发放 {payroll.period}",
        source_type="hr.payroll",
        source_id=payroll.id,
        lines=[(ACCOUNTS["admin"], net, 0), (ACCOUNTS["bank"], 0, net)],
    )


@handler("maintenance.work_order_done")
def work_order_done(ctx) -> None:
    order = ctx.row
    order.completed_date = order.completed_date or date.today()
    equipment = ctx.get("eam.equipment", order.equipment_id)
    if equipment is not None:
        equipment.last_maintenance = order.completed_date
        equipment.next_maintenance = (order.completed_date or date.today()) + timedelta(days=90)
        if equipment.status == "breakdown":
            equipment.status = "running"


@handler("workflow.approve")
def approve(ctx) -> None:
    ctx.row.decided_at = datetime.now()


@handler("workflow.reject")
def reject(ctx) -> None:
    ctx.row.decided_at = datetime.now()
