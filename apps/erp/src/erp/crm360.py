"""Customer 360: one customer's orders, money, service, pipeline and next actions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from .engine.models import MODELS


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def _open_ar(invoices) -> Decimal:
    return sum(
        (_dec(i.total_amount) - _dec(i.paid_amount)
         for i in invoices if i.status in ("posted", "partially_paid")),
        Decimal("0"),
    )


def customer_360(session, customer) -> dict:
    Order = MODELS["sales.order"]
    Invoice = MODELS["sales.invoice"]
    Ticket = MODELS["crm.ticket"]
    Opportunity = MODELS["crm.opportunity"]
    Activity = MODELS["crm.activity"]
    Contact = MODELS["crm.contact"]

    orders = list(session.execute(
        select(Order).where(Order.customer_id == customer.id)
        .order_by(Order.order_date.desc())
    ).scalars())
    invoices = list(session.execute(
        select(Invoice).where(Invoice.customer_id == customer.id)
        .order_by(Invoice.invoice_date.desc())
    ).scalars())
    tickets = list(session.execute(
        select(Ticket).where(Ticket.customer_id == customer.id)
        .order_by(Ticket.opened_at.desc())
    ).scalars())
    opportunities = list(session.execute(
        select(Opportunity).where(Opportunity.customer_id == customer.id)
        .order_by(Opportunity.created_at.desc())
    ).scalars())
    activities = list(session.execute(
        select(Activity).where(Activity.customer_id == customer.id)
        .order_by(Activity.created_at.desc())
    ).scalars())
    contacts = list(session.execute(
        select(Contact).where(Contact.customer_id == customer.id)
    ).scalars())

    posted = [i for i in invoices if i.status in ("posted", "partially_paid", "paid")]
    lifetime = sum((_dec(i.total_amount) for i in posted), Decimal("0"))
    open_ar = _open_ar(invoices)
    open_opps = [o for o in opportunities if o.status not in ("won", "lost")]
    open_tickets = [t for t in tickets if t.status in ("new", "in_progress")]

    timeline = []
    for order in orders[:12]:
        timeline.append({
            "date": order.order_date, "kind": "订单",
            "title": order.number, "text": f"{order.status} · {_dec(order.total_amount):,.0f}",
            "link": f"/m/sales.order/{order.id}",
        })
    for invoice in invoices[:12]:
        timeline.append({
            "date": invoice.invoice_date, "kind": "发票",
            "title": invoice.number,
            "text": f"{invoice.status} · {_dec(invoice.total_amount):,.0f}",
            "link": f"/m/sales.invoice/{invoice.id}",
        })
    for ticket in tickets[:12]:
        timeline.append({
            "date": ticket.opened_at, "kind": "工单",
            "title": ticket.number,
            "text": f"{ticket.subject} · {ticket.status}",
            "link": f"/m/crm.ticket/{ticket.id}",
        })
    for activity in activities[:12]:
        timeline.append({
            "date": activity.due_date, "kind": "活动",
            "title": activity.subject,
            "text": f"{activity.type} · {'已完成' if activity.done else '待完成'}",
            "link": f"/m/crm.activity/{activity.id}",
        })
    timeline = sorted([row for row in timeline if row["date"]], key=lambda row: row["date"], reverse=True)[:12]

    return {
        "customer": customer,
        "orders": orders,
        "invoices": invoices,
        "tickets": tickets,
        "opportunities": opportunities,
        "activities": activities,
        "contacts": contacts,
        "lifetime": lifetime,
        "open_ar": open_ar,
        "open_opps": open_opps,
        "open_tickets": open_tickets,
        "open_opp_amount": sum((_dec(o.amount) for o in open_opps), Decimal("0")),
        "timeline": timeline,
        "last_order": orders[0].order_date if orders else None,
        "suggestions": next_best_actions(session, customer),
    }


def next_best_actions(session, customer) -> list[dict]:
    """Deterministic rules over the customer's own objects. No model involved."""
    today = date.today()
    Invoice = MODELS["sales.invoice"]
    Order = MODELS["sales.order"]
    Ticket = MODELS["crm.ticket"]
    Opportunity = MODELS["crm.opportunity"]
    Activity = MODELS["crm.activity"]

    invoices = list(session.execute(
        select(Invoice).where(Invoice.customer_id == customer.id)
    ).scalars())
    orders = list(session.execute(
        select(Order).where(Order.customer_id == customer.id)
    ).scalars())
    tickets = list(session.execute(
        select(Ticket).where(Ticket.customer_id == customer.id)
    ).scalars())
    opportunities = list(session.execute(
        select(Opportunity).where(Opportunity.customer_id == customer.id)
    ).scalars())
    activities = list(session.execute(
        select(Activity).where(Activity.customer_id == customer.id)
    ).scalars())

    suggestions: list[dict] = []

    overdue = sum(
        (_dec(i.total_amount) - _dec(i.paid_amount)
         for i in invoices
         if i.status in ("posted", "partially_paid") and i.due_date and i.due_date < today),
        Decimal("0"),
    )
    if overdue > 0:
        suggestions.append({
            "kind": "collection",
            "title": "催收逾期应收",
            "reason": f"逾期应收 {overdue:,.0f} 元",
            "priority": "high",
            "action": "create_activity",
            "params": {"type": "call", "subject": "催收逾期应收", "due_days": 1},
        })

    urgent = [t for t in tickets if t.status in ("new", "in_progress") and t.severity in ("high", "urgent")]
    if urgent:
        suggestions.append({
            "kind": "service",
            "title": "跟进高优工单",
            "reason": f"{len(urgent)} 个高优工单未闭环：{urgent[0].subject}",
            "priority": "high",
            "action": "create_activity",
            "params": {"type": "call", "subject": "跟进高优工单", "due_days": 1},
        })

    open_opps = [o for o in opportunities if o.status not in ("won", "lost")]
    last_order = orders[0].order_date if orders else None
    if not open_opps and (last_order is None or (today - last_order).days > 180):
        suggestions.append({
            "kind": "reorder",
            "title": "复购回访",
            "reason": "没有在谈商机，且超过 180 天没有新订单",
            "priority": "normal",
            "action": "create_lead",
            "params": {"title": "复购回访", "value": 0},
        })

    if not activities or (today - activities[0].created_at.date()).days > 90:
        suggestions.append({
            "kind": "visit",
            "title": "安排客户拜访",
            "reason": "超过 90 天没有活动记录",
            "priority": "normal",
            "action": "create_activity",
            "params": {"type": "visit", "subject": "例行客户拜访", "due_days": 5},
        })

    for opp in open_opps:
        if opp.status == "negotiation" and (today - opp.updated_at.date()).days > 30:
            suggestions.append({
                "kind": "stale_opportunity",
                "title": f"推进商机：{opp.name}",
                "reason": "商务谈判超过 30 天没有更新",
                "priority": "high",
                "action": "create_activity",
                "params": {"type": "meeting", "subject": f"推进商机 {opp.number}", "due_days": 3},
            })

    return suggestions
