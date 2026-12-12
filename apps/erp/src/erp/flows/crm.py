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
