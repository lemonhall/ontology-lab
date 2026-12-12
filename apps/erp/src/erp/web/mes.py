"""MES dashboard: today's output, downtime and WIP."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from ..engine.models import MODELS
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


@router.get("/mes")
def mes_dashboard(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Report = MODELS["prod.report"]
    Downtime = MODELS["mes.downtime"]
    Check = MODELS["mes.check"]
    Order = MODELS["prod.order"]
    WorkCenter = MODELS["mdm.work_center"]

    today = date.today()
    reports = list(session.execute(
        select(Report).where(Report.report_date == today).order_by(Report.created_at)
    ).scalars())
    downtimes = list(session.execute(select(Downtime).order_by(Downtime.started_at.desc())).scalars())
    checks = list(session.execute(
        select(Check).where(Check.checked_at == today)
    ).scalars())
    orders = list(session.execute(
        select(Order).where(Order.status.in_(("released", "in_progress")))
    ).scalars())

    now = datetime.now()
    open_downtimes = [d for d in downtimes if d.status == "open"]
    open_minutes = 0
    for record in open_downtimes:
        if record.started_at:
            open_minutes += max(0, int((now - record.started_at).total_seconds() // 60))

    good = sum((_dec(r.qty_good) for r in reports), Decimal("0"))
    scrap = sum((_dec(r.qty_scrap) for r in reports), Decimal("0"))
    hours = sum((_dec(r.hours) for r in reports), Decimal("0"))
    centers = {w.id: w for w in session.execute(select(WorkCenter)).scalars()}
    order_numbers = {o.id: o.number for o in session.execute(select(Order)).scalars()}

    return render(
        request, session, "mes.html",
        reports=reports, downtimes=downtimes[:8], open_downtimes=open_downtimes,
        checks=checks, orders=orders, centers=centers,
        good=good, scrap=scrap, hours=hours,
        order_numbers=order_numbers,
        open_minutes=open_minutes,
        quality=float(good / (good + scrap)) if (good + scrap) > 0 else 1.0,
    )
