"""Contract review: run the three contract rules and materialise findings."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.service import handler
from ..reason import evaluate


@handler("contract.review")
def review(ctx) -> dict:
    contract = ctx.row
    Rule = MODELS["meta.rule"]
    Finding = MODELS["meta.finding"]
    rules = list(ctx.session.execute(
        select(Rule).where(Rule.subject == "contract.contract", Rule.enabled.is_(True))
    ).scalars())

    created = 0
    hits = 0
    for rule in rules:
        results = [hit for hit in evaluate(ctx.session, rule)
                   if hit["object_id"] == contract.id]
        hits += len(results)
        for hit in results:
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
    return {"contract": contract.number, "rules": len(rules), "hits": hits, "created": created}
