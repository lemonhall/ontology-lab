"""CRM pipeline dashboard."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from ..crm360 import customer_360
from ..engine.models import MODELS
from .deps import current_user, db_session
from .templating import render

router = APIRouter()

STAGES = [
    ("prospecting", "初步接触"), ("qualification", "需求确认"),
    ("proposal", "方案报价"), ("negotiation", "商务谈判"),
    ("won", "赢单"), ("lost", "输单"),
]


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


@router.get("/crm")
def crm_dashboard(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Opportunity = MODELS["crm.opportunity"]
    Customer = MODELS["mdm.customer"]
    Lead = MODELS["crm.lead"]
    Ticket = MODELS["crm.ticket"]

    customers = {c.id: c for c in session.execute(select(Customer)).scalars()}
    opportunities = list(session.execute(
        select(Opportunity).order_by(Opportunity.amount.desc())
    ).scalars())

    columns = {key: [] for key, _ in STAGES}
    for opp in opportunities:
        columns.setdefault(opp.status, []).append(opp)

    open_pipeline = sum(
        (_dec(o.amount) for o in opportunities if o.status not in ("won", "lost")), Decimal("0")
    )
    weighted = sum(
        (_dec(o.amount) * Decimal(str(o.probability or 0)) / 100
         for o in opportunities if o.status not in ("won", "lost")), Decimal("0")
    )
    won = sum((_dec(o.amount) for o in opportunities if o.status == "won"), Decimal("0"))

    leads = list(session.execute(select(Lead)).scalars())
    tickets = list(session.execute(select(Ticket)).scalars())
    open_tickets = [t for t in tickets if t.status in ("new", "in_progress")]

    return render(
        request, session, "crm.html",
        columns=[(key, label, columns[key]) for key, label in STAGES],
        customers=customers,
        open_pipeline=open_pipeline,
        weighted=weighted,
        won=won,
        lead_count=len([l for l in leads if l.status not in ("converted", "lost")]),
        ticket_count=len(open_tickets),
        urgent_tickets=len([t for t in open_tickets if t.severity in ("high", "urgent")]),
    )


@router.get("/crm/customers")
def customer_list(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Customer = MODELS["mdm.customer"]
    Invoice = MODELS["sales.invoice"]
    Opportunity = MODELS["crm.opportunity"]
    Ticket = MODELS["crm.ticket"]

    customers = list(session.execute(select(Customer).order_by(Customer.code)).scalars())
    invoices = list(session.execute(select(Invoice)).scalars())
    opportunities = list(session.execute(select(Opportunity)).scalars())
    tickets = list(session.execute(select(Ticket)).scalars())

    def open_ar(customer_id):
        return sum(
            (_dec(i.total_amount) - _dec(i.paid_amount)
             for i in invoices
             if i.customer_id == customer_id and i.status in ("posted", "partially_paid")),
            Decimal("0"),
        )

    rows = []
    for customer in customers:
        rows.append({
            "customer": customer,
            "open_ar": open_ar(customer.id),
            "open_opps": len([o for o in opportunities
                              if o.customer_id == customer.id and o.status not in ("won", "lost")]),
            "open_tickets": len([t for t in tickets
                                 if t.customer_id == customer.id and t.status in ("new", "in_progress")]),
        })
    return render(request, session, "crm_customers.html", rows=rows)


@router.get("/crm/customer/{customer_id}")
def customer_detail(customer_id: str, request: Request,
                    session=Depends(db_session), user=Depends(current_user)):
    Customer = MODELS["mdm.customer"]
    customer = session.get(Customer, customer_id)
    if customer is None:
        return render(request, session, "error.html", status_code=404,
                      code=404, message="客户不存在")
    return render(request, session, "crm_customer.html", **customer_360(session, customer))


@router.get("/crm/triage")
def triage_inbox(request: Request, session=Depends(db_session), user=Depends(current_user)):
    from ..triage import LEVELS, triage_ticket
    Ticket = MODELS["crm.ticket"]
    tickets = list(session.execute(
        select(Ticket).where(Ticket.status.in_(("new", "in_progress")))
        .order_by(Ticket.opened_at.asc())
    ).scalars())
    rows = []
    for ticket in tickets:
        suggestion = triage_ticket(session, ticket)
        rows.append({
            "ticket": ticket,
            "suggestion": suggestion,
            "raised": suggestion["score"] > LEVELS.index(ticket.severity),
        })
    rows.sort(key=lambda row: row["suggestion"]["score"], reverse=True)
    Customer = MODELS["mdm.customer"]
    customers = {c.id: c for c in session.execute(select(Customer)).scalars()}
    return render(request, session, "crm_triage.html", rows=rows, customers=customers)
