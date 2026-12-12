"""Semantic/reasoning flows: run one rule and materialise findings."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler
from ..reason import evaluate


@handler("meta.run_rule")
def run_rule(ctx) -> dict:
    rule = ctx.row
    if not rule.enabled:
        raise OperationError("规则未启用")
    if rule.status and rule.status != "published":
        raise OperationError("规则尚未发布，不能执行")
    today = date.today()
    if rule.effective_from and rule.effective_from > today:
        raise OperationError("规则尚未生效")
    if rule.effective_to and rule.effective_to < today:
        raise OperationError("规则已失效")
    hits = evaluate(ctx.session, rule)
    Finding = MODELS["meta.finding"]
    created = 0
    for hit in hits:
        exists = ctx.session.execute(
            select(Finding).where(
                Finding.rule_id == rule.id,
                Finding.object_id == hit["object_id"],
                Finding.status == "open",
            )
        ).scalars().first()
        if exists is not None:
            continue
        finding = ctx.create(
            "meta.finding",
            rule_id=rule.id,
            subject_key=rule.subject,
            object_id=hit["object_id"],
            message=hit["message"],
            severity=rule.severity,
            found_at=date.today(),
            status="open",
            rule_version=rule.version or 1,
        )
        for evidence in hit.get("evidence", []):
            ctx.create(
                "meta.evidence",
                subject_type="finding",
                subject_id=finding.id,
                **evidence,
            )
        created += 1
    rule.last_run = date.today()
    return {"rule": rule.name, "hits": len(hits), "created": created}
