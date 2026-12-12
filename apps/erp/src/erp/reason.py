"""Forward-chaining rules over existing objects.

A rule is a row: subject entity + a Python condition. Running it evaluates the
condition against every object of that subject and materialises findings.
This is deliberately small: no OWL DL, no Rete network, just the part that is
useful for an operational demo.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from sqlalchemy import select

from .engine.models import MODELS
from .onto import REGISTRY


def _as_date(value):
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def _days_since(value) -> int:
    value = _as_date(value)
    if value is None:
        return 0
    return (date.today() - value).days


def _minutes_since(value) -> int:
    if value is None:
        return 0
    if isinstance(value, date) and not isinstance(value, datetime):
        return 0
    return int((datetime.now() - value).total_seconds() // 60)


def _contract_evidence(session, row, expression: str) -> list[dict]:
    Clause = MODELS["contract.clause"]
    kinds = set(re.findall(r"has_clause\('([^']+)'\)", expression))
    kinds |= set(re.findall(r"clause_contains\('([^']+)'", expression))
    if not kinds:
        return []
    clauses = session.execute(
        select(Clause).where(Clause.contract_id == row.id)
    ).scalars()
    out = []
    for clause in clauses:
        if clause.type not in kinds:
            continue
        out.append({
            "source_type": "contract.clause",
            "source_id": clause.id,
            "locator": f"第{clause.clause_no}条",
            "excerpt": (clause.text or "")[:120],
            "confidence": 100,
        })

    if "obligation_due" in expression:
        Obligation = MODELS["contract.obligation"]
        for ob in session.execute(
            select(Obligation).where(Obligation.contract_id == row.id)
        ).scalars():
            out.append({
                "source_type": "contract.obligation",
                "source_id": ob.id,
                "locator": f"{ob.party}/{ob.kind}",
                "excerpt": f"{ob.kind} due {ob.due_date}",
                "confidence": 100,
            })

    if "right_allows" in expression:
        Right = MODELS["contract.right"]
        for right in session.execute(
            select(Right).where(Right.contract_id == row.id)
        ).scalars():
            out.append({
                "source_type": "contract.right",
                "source_id": right.id,
                "locator": f"{right.party}/{right.kind}",
                "excerpt": f"allowed={right.allowed} notice={right.requires_notice}",
                "confidence": 100,
            })
    return out


def _generic_evidence(rule, row) -> list[dict]:
    """Fallback evidence: the object itself, with a compact field excerpt."""
    label = getattr(row, "number", None) or getattr(row, "code", None) or row.id[:8]
    parts = []
    for name in ("name", "subject", "status", "severity", "due_date", "sla_due"):
        value = getattr(row, name, None)
        if value not in (None, ""):
            parts.append(f"{name}={value}")
    return [{
        "source_type": rule.subject,
        "source_id": row.id,
        "locator": str(label),
        "excerpt": ", ".join(parts)[:120] or str(label),
        "confidence": 100,
    }]


def _make_helpers(session, row):
    def related(entity_key: str, fk_field: str):
        model = MODELS.get(entity_key)
        if model is None:
            return []
        return list(session.execute(
            select(model).where(getattr(model, fk_field) == row.id)
        ).scalars())

    def related_count(entity_key: str, fk_field: str, filters: dict | None = None) -> int:
        count = 0
        for obj in related(entity_key, fk_field):
            if filters and not _matches(obj, filters):
                continue
            count += 1
        return count

    def related_sum(entity_key: str, fk_field: str, value_field: str,
                    filters: dict | None = None) -> float:
        total = 0.0
        for obj in related(entity_key, fk_field):
            if filters and not _matches(obj, filters):
                continue
            total += float(getattr(obj, value_field, 0) or 0)
        return total

    def _clauses():
        Clause = MODELS["contract.clause"]
        return list(session.execute(
            select(Clause).where(Clause.contract_id == row.id)
        ).scalars())

    def has_clause(kind: str) -> bool:
        return any(c.type == kind for c in _clauses())

    def clause_contains(kind: str, text: str) -> bool:
        return any(c.type == kind and text in (c.text or "") for c in _clauses())

    def obligation_due(kind: str):
        Obligation = MODELS["contract.obligation"]
        items = list(session.execute(
            select(Obligation).where(
                Obligation.contract_id == row.id, Obligation.kind == kind,
            )
        ).scalars())
        return items[0].due_date if items else None

    def right_allows(kind: str, party: str) -> bool:
        Right = MODELS["contract.right"]
        items = list(session.execute(
            select(Right).where(
                Right.contract_id == row.id, Right.kind == kind, Right.party == party,
            )
        ).scalars())
        return bool(items and items[0].allowed)

    def right_requires_notice(kind: str, party: str) -> bool:
        Right = MODELS["contract.right"]
        items = list(session.execute(
            select(Right).where(
                Right.contract_id == row.id, Right.kind == kind, Right.party == party,
            )
        ).scalars())
        return bool(items and items[0].requires_notice)

    return {
        "related_count": related_count,
        "related_sum": related_sum,
        "has_clause": has_clause,
        "clause_contains": clause_contains,
        "obligation_due": obligation_due,
        "right_allows": right_allows,
        "right_requires_notice": right_requires_notice,
        "days_since": _days_since,
        "minutes_since": _minutes_since,
        "today": date.today(),
        "abs": abs, "min": min, "max": max, "round": round,
        "float": float, "int": int, "len": len,
    }


def _matches(obj, filters: dict) -> bool:
    for field, expected in filters.items():
        value = getattr(obj, field, None)
        if isinstance(expected, (tuple, list, set)):
            if value not in expected:
                return False
        elif value != expected:
            return False
    return True


def evaluate(session, rule) -> list[dict]:
    """Return hits for one rule: [{object_id, message}]."""
    model = MODELS.get(rule.subject)
    if model is None:
        return []
    expression = rule.condition or ""
    if "__" in expression:
        return []
    hits = []
    for row in session.execute(select(model)).scalars():
        context = {field.name: getattr(row, field.name) for field in REGISTRY.get(rule.subject).fields}
        context.update(_make_helpers(session, row))
        try:
            matched = bool(eval(expression, {"__builtins__": {}}, context))
        except Exception:
            continue
        if not matched:
            continue
        label = getattr(row, "number", None) or getattr(row, "code", None) or row.id[:8]
        evidence = (
            _contract_evidence(session, row, expression)
            if rule.subject == "contract.contract"
            else _generic_evidence(rule, row)
        )
        hits.append({
            "object_id": row.id,
            "message": f"{rule.message}（{label}）",
            "evidence": evidence,
        })
    return hits
