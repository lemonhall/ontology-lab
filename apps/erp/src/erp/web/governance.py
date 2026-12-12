"""Governance scorecard: coverage, compliance, quality, findings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from ..engine.models import MODELS
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


@router.get("/governance")
def governance_page(request: Request, session=Depends(db_session),
                    user=Depends(current_user)):
    concrete = [e for e in REGISTRY.entities.values() if not e.abstract]
    fields = [(e.key, f.name) for e in concrete for f in e.fields]

    Annotation = MODELS["meta.annotation"]
    annotations = list(session.execute(select(Annotation)).scalars())
    annotated = {(a.entity_key, a.field_name) for a in annotations if a.field_name}
    coverage = len(annotated & set(fields)) / len(fields) * 100 if fields else 0

    Standard = MODELS["meta.standard"]
    standards = list(session.execute(select(Standard)).scalars())
    by_code = {s.code: s for s in standards}
    violations = []
    for a in annotations:
        std = by_code.get(a.standard_code or "")
        entity = REGISTRY.entities.get(a.entity_key)
        field = entity.field(a.field_name) if entity and a.field_name else None
        if std and field and std.applies_type and field.type != std.applies_type:
            violations.append(f"{a.entity_key}.{a.field_name}")

    Result = MODELS["meta.quality_result"]
    latest = {}
    for row in session.execute(select(Result).order_by(Result.checked_at.desc())).scalars():
        latest.setdefault(row.rule_id, row)
    passed = sum(1 for r in latest.values() if not r.failed)

    Finding = MODELS["meta.finding"]
    open_findings = session.execute(
        select(func.count()).select_from(Finding).where(Finding.status == "open")
    ).scalar_one()
    stale = session.execute(
        select(func.count()).select_from(Finding).where(Finding.stale.is_(True))
    ).scalar_one()

    inbound = {e.key: 0 for e in REGISTRY.entities.values()}
    outbound = {e.key: 0 for e in REGISTRY.entities.values()}
    for e in REGISTRY.entities.values():
        for f in e.fields:
            if f.type == "ref" and f.ref in inbound:
                outbound[e.key] += 1
                inbound[f.ref] += 1
    orphans = [e.key for e in concrete if inbound[e.key] == 0 and outbound[e.key] == 0]

    return render(request, session, "governance.html",
                  coverage=coverage, annotated=len(annotated & set(fields)),
                  fields_total=len(fields), standards=len(standards),
                  violations=violations, quality_total=len(latest),
                  quality_passed=passed, open_findings=open_findings,
                  stale=stale, orphans=orphans,
                  annotations=len(annotations))
