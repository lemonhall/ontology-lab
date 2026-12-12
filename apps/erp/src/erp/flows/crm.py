"""CRM flows: lead conversion, pipeline progression, service tickets."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler


@handler("crm.lead_convert")
def lead_convert(ctx) -> dict:
    lead = ctx.row
    Customer = MODELS["mdm.customer"]
    customer = ctx.session.execute(
        select(Customer).where(Customer.name == lead.name)
    ).scalars().first()
    created = False
    if customer is None:
        customer = ctx.create(
            "mdm.customer",
            code=f"CRM-{lead.number.split('-')[-1]}",
            name=lead.name,
            type="company",
            contact=lead.contact_name,
            phone=lead.phone,
            email=lead.email,
            currency="CNY",
            salesperson=lead.owner,
            active=True,
        )
        created = True

    opportunity = ctx.create(
        "crm.opportunity",
        name=f"{lead.name} · 商机",
        customer_id=customer.id,
        lead_id=lead.id,
        amount=lead.estimated_value or 0,
        probability=10,
        expected_close_date=date.today() + timedelta(days=30),
        stage="prospecting",
        owner=lead.owner,
    )
    lead.converted_customer_id = customer.id
    lead.converted_opportunity_id = opportunity.id
    return {
        "customer": customer.name,
        "customer_created": created,
        "opportunity": opportunity.number,
        "opportunity_id": opportunity.id,
    }


def _set_probability(ctx, value: int) -> dict:
    ctx.row.probability = value
    return {"stage": ctx.row.status, "probability": value}


@handler("crm.opportunity_qualify")
def opportunity_qualify(ctx) -> dict:
    return _set_probability(ctx, 25)


@handler("crm.opportunity_propose")
def opportunity_propose(ctx) -> dict:
    return _set_probability(ctx, 50)


@handler("crm.opportunity_negotiate")
def opportunity_negotiate(ctx) -> dict:
    return _set_probability(ctx, 75)


@handler("crm.opportunity_win")
def opportunity_win(ctx) -> dict:
    return _set_probability(ctx, 100)


@handler("crm.opportunity_lose")
def opportunity_lose(ctx) -> dict:
    return _set_probability(ctx, 0)


@handler("crm.activity_complete")
def activity_complete(ctx) -> dict:
    ctx.row.done = True
    return {"done": True}


@handler("crm.ticket_resolve")
def ticket_resolve(ctx) -> dict:
    if not ctx.row.resolution:
        raise OperationError("请先填写解决方案")
    ctx.row.resolved_at = date.today()
    return {"resolved_at": ctx.row.resolved_at.isoformat()}

@handler("crm.customer_suggest")
def customer_suggest(ctx) -> dict:
    from ..crm360 import next_best_actions
    return {"suggestions": next_best_actions(ctx.session, ctx.row)}


@handler("crm.customer_create_lead")
def customer_create_lead(ctx) -> dict:
    customer = ctx.row
    title = str(ctx.param("title") or "").strip()
    if not title:
        raise OperationError("建议主题不能为空")
    lead = ctx.create(
        "crm.lead",
        name=customer.name,
        contact_name=customer.contact,
        phone=customer.phone,
        email=customer.email,
        source="referral",
        estimated_value=ctx.param("value") or 0,
        rating="warm",
        owner=customer.salesperson or "",
        note=title,
    )
    return {"lead": lead.number, "lead_id": lead.id, "title": title}


@handler("crm.customer_create_activity")
def customer_create_activity(ctx) -> dict:
    customer = ctx.row
    days = int(ctx.param("due_days") or 3)
    activity = ctx.create(
        "crm.activity",
        type=ctx.param("type") or "call",
        subject=str(ctx.param("subject") or "客户跟进"),
        customer_id=customer.id,
        due_date=date.today() + timedelta(days=days),
        owner=customer.salesperson or "",
    )
    return {"activity_id": activity.id, "subject": activity.subject}

@handler("crm.ticket_triage")
def ticket_triage(ctx) -> dict:
    from ..triage import triage_ticket
    return triage_ticket(ctx.session, ctx.row)


@handler("crm.ticket_apply_triage")
def ticket_apply_triage(ctx) -> dict:
    from ..triage import LEVELS, triage_ticket
    result = triage_ticket(ctx.session, ctx.row)
    if LEVELS.index(result["severity"]) > LEVELS.index(ctx.row.severity):
        ctx.row.severity = result["severity"]
    ctx.row.owner = result["owner"]
    return {
        **result,
        "applied_severity": ctx.row.severity,
        "applied_owner": ctx.row.owner,
    }
