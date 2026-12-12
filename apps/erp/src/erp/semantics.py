"""Semantic layer: business terms, metric definitions and their values."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select

from .engine import repo
from .engine.models import MODELS


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def search_terms(session, query: str) -> list:
    Term = MODELS["meta.term"]
    stmt = select(Term).order_by(Term.name)
    if query:
        like = f"%{query}%"
        stmt = stmt.where(or_(
            Term.name.like(like), Term.synonyms.like(like),
            Term.definition.like(like), Term.entity_key.like(like),
        ))
    return list(session.execute(stmt).scalars())


def metric_values(session) -> list[dict]:
    """Compute every metric declared in meta.metric; unknown keys are skipped."""
    Invoice = MODELS["sales.invoice"]
    Receipt = MODELS["purchase.receipt"]
    Order = MODELS["purchase.order"]
    Opportunity = MODELS["crm.opportunity"]
    Ticket = MODELS["crm.ticket"]
    Item = MODELS["mdm.item"]

    out: list[dict] = []

    invoices = list(session.execute(select(Invoice)).scalars())
    receivable = sum(
        (_dec(i.total_amount) - _dec(i.paid_amount)
         for i in invoices if i.status in ("posted", "partially_paid")),
        Decimal("0"),
    )

    inventory_value = Decimal("0")
    for item in session.execute(select(Item)).scalars():
        inventory_value += repo.stock_on_hand(session, item.id) * _dec(item.standard_cost)

    receipts = list(session.execute(select(Receipt)).scalars())
    orders = {o.id: o for o in session.execute(select(Order)).scalars()}
    on_time = 0
    for receipt in receipts:
        order = orders.get(receipt.order_id)
        if order is None or order.expected_date is None or receipt.receipt_date is None:
            continue
        if receipt.receipt_date <= order.expected_date:
            on_time += 1
    otif = (on_time / len(receipts) * 100) if receipts else 100.0

    opportunities = list(session.execute(
        select(Opportunity).where(Opportunity.status.notin_(("won", "lost")))
    ).scalars())
    weighted = sum(
        (_dec(o.amount) * _dec(o.probability) / 100 for o in opportunities),
        Decimal("0"),
    )

    today = date.today()
    tickets = list(session.execute(
        select(Ticket).where(Ticket.status.in_(("new", "in_progress")))
    ).scalars())
    overdue_tickets = len([t for t in tickets if t.sla_due and t.sla_due < today])

    values = {
        "receivable": (receivable, "元"),
        "inventory_value": (inventory_value, "元"),
        "otif": (round(otif, 1), "%"),
        "pipeline_weighted": (weighted, "元"),
        "overdue_tickets": (overdue_tickets, "个"),
    }

    Metric = MODELS["meta.metric"]
    for metric in session.execute(select(Metric).order_by(Metric.name)).scalars():
        value, unit = values.get(metric.code, (None, metric.unit or ""))
        out.append({
            "metric": metric,
            "value": value,
            "unit": unit,
            "missing": metric.code not in values,
        })
    return out


def ontology_mapping(session) -> list[dict]:
    from .onto import REGISTRY
    rows = []
    for entity in REGISTRY.entities.values():
        rows.append({
            "key": entity.key,
            "name": entity.name,
            "table": entity.table or "",
            "fields": len(entity.stored_fields()),
            "relations": len([f for f in entity.stored_fields() if f.ref]),
        })
    return sorted(rows, key=lambda row: row["key"])
