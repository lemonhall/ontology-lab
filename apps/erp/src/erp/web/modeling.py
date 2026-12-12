"""Model workbench, versions, lineage and quality."""

from __future__ import annotations

import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from ..engine import service
from ..engine.migrate import _fingerprint
from ..engine.models import MODELS
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


def _annotations(session):
    Annotation = MODELS["meta.annotation"]
    return list(session.execute(select(Annotation)).scalars())


def _latest_results(session):
    Result = MODELS["meta.quality_result"]
    rows = session.execute(
        select(Result).order_by(Result.checked_at.desc())
    ).scalars()
    latest = {}
    for row in rows:
        latest.setdefault(row.rule_id, row)
    return latest


def _snapshot():
    return {e.key: [f.name for f in e.fields] for e in REGISTRY.entities.values()}


def _release_diff(new, old) -> dict:
    added, removed = [], []
    for key, fields in new.items():
        if key not in old:
            added.append(key)
            continue
        for field in fields:
            if field not in old[key]:
                added.append(f"{key}.{field}")
    for key, fields in old.items():
        if key not in new:
            removed.append(key)
            continue
        for field in fields:
            if field not in new[key]:
                removed.append(f"{key}.{field}")
    return {"added": added, "removed": removed}


@router.get("/model")
def model_page(request: Request, entity: str = "",
               session=Depends(db_session), user=Depends(current_user)):
    if entity not in REGISTRY.entities:
        entity = next(iter(REGISTRY.entities))
    current = REGISTRY.get(entity)
    annotations = {
        a.field_name: a for a in _annotations(session)
        if a.entity_key == entity and a.field_name
    }
    Standard = MODELS["meta.standard"]
    standards = list(session.execute(select(Standard)).scalars())
    by_code = {std.code: std for std in standards}
    issues = []
    for field in current.fields:
        note = annotations.get(field.name)
        if note and note.standard_code:
            std = by_code.get(note.standard_code)
            if std is None:
                issues.append(f"{field.name}: 落标 {note.standard_code} 不存在")
            elif std.applies_type and field.type != std.applies_type:
                issues.append(f"{field.name}: 类型 {field.type} 不符合 {std.code}（要求 {std.applies_type}）")
            elif std.kind == "required" and not field.required:
                issues.append(f"{field.name}: {std.code} 要求必填，但字段未标 required")
        elif field.name in ("name", "phone", "email") and not note:
            issues.append(f"{field.name}: 疑似 PII，未标注")
    return render(request, session, "model.html",
                  entities=list(REGISTRY.entities.values()),
                  current=current, annotations=annotations,
                  standards=standards, issues=issues)


@router.post("/model/annotate")
async def model_annotate(request: Request, session=Depends(db_session),
                         user=Depends(current_user)):
    form = await request.form()
    entity_key = form.get("entity_key")
    entity = REGISTRY.entities.get(entity_key)
    if entity is None:
        return RedirectResponse("/model", status_code=303)
    existing = {a.field_name: a for a in _annotations(session)
                if a.entity_key == entity_key and a.field_name}
    for field in entity.fields:
        values = {
            "alias": (form.get(f"alias_{field.name}") or "").strip(),
            "description": (form.get(f"desc_{field.name}") or "").strip(),
            "tags": (form.get(f"tags_{field.name}") or "").strip(),
            "standard_code": (form.get(f"std_{field.name}") or "").strip(),
        }
        if not any(values.values()):
            continue
        if field.name in existing:
            service.update_object(session, "meta.annotation", existing[field.name].id,
                                  values, user.username)
        else:
            service.create_object(session, "meta.annotation",
                                  {"entity_key": entity_key, "field_name": field.name, **values},
                                  user.username)
    session.commit()
    return RedirectResponse(f"/model?entity={entity_key}", status_code=303)


@router.get("/model/versions")
def model_versions(request: Request, q: str = "",
                   session=Depends(db_session), user=Depends(current_user)):
    Release = MODELS["meta.model_release"]
    releases = list(session.execute(
        select(Release).order_by(Release.version.desc())
    ).scalars())
    diff = None
    if len(releases) >= 2:
        new = json.loads(releases[0].snapshot or "{}")
        old = json.loads(releases[1].snapshot or "{}")
        diff = _release_diff(new, old)

    impact = None
    if q:
        Rule = MODELS["meta.rule"]
        rules = [r for r in session.execute(select(Rule)).scalars()
                 if q in (r.condition or "")]
        notes = [a for a in _annotations(session)
                 if a.field_name == q or q in (a.tags or "")]
        Lineage = MODELS["meta.lineage"]
        lineage = [row for row in session.execute(select(Lineage)).scalars()
                   if row.source_field == q or row.target_field == q]
        impact = {"q": q, "rules": rules, "notes": notes, "lineage": lineage}
    return render(request, session, "model_versions.html",
                  releases=releases, diff=diff, impact=impact, q=q)


@router.post("/model/release")
def model_release(note: str = Form(""), session=Depends(db_session),
                  user=Depends(current_user)):
    Release = MODELS["meta.model_release"]
    latest = session.execute(
        select(Release).order_by(Release.version.desc())
    ).scalars().first()
    version = (latest.version or 0) + 1 if latest else 1
    service.create_object(session, "meta.model_release", {
        "version": version,
        "fingerprint": _fingerprint(),
        "summary": json.dumps(REGISTRY.summary(), ensure_ascii=False),
        "snapshot": json.dumps(_snapshot(), ensure_ascii=False),
        "note": note or f"版本 {version}",
        "released_by": user.username,
        "released_at": datetime.now(),
    }, user.username)
    session.commit()
    return RedirectResponse("/model/versions", status_code=303)


@router.get("/lineage")
def lineage_page(request: Request, q: str = "", entity: str = "", field: str = "",
                 session=Depends(db_session), user=Depends(current_user)):
    Lineage = MODELS["meta.lineage"]
    rows = list(session.execute(select(Lineage)).scalars())
    if q:
        rows = [r for r in rows if q in r.source_entity or q in r.target_entity
                or q in (r.source_field or "") or q in (r.target_field or "")]
    upstream = []
    downstream = []
    if entity and field:
        upstream = [r for r in rows if r.target_entity == entity and r.target_field == field]
        downstream = [r for r in rows if r.source_entity == entity and r.source_field == field]
    return render(request, session, "lineage.html", rows=rows, q=q,
                  entity=entity, field=field,
                  upstream=upstream, downstream=downstream,
                  entities=list(REGISTRY.entities.values()))


@router.get("/quality")
def quality_page(request: Request, profile: str = "",
                 session=Depends(db_session), user=Depends(current_user)):
    Rule = MODELS["meta.quality_rule"]
    rules = list(session.execute(select(Rule).order_by(Rule.name)).scalars())
    latest = _latest_results(session)

    stats = None
    if profile in REGISTRY.entities:
        entity = REGISTRY.get(profile)
        model = MODELS[profile]
        rows = list(session.execute(select(model)).scalars())
        stats = {"entity": entity, "total": len(rows), "fields": []}
        for field in entity.fields:
            values = [getattr(row, field.name) for row in rows]
            present = [v for v in values if v not in (None, "")]
            numbers = []
            for value in present:
                try:
                    numbers.append(float(value))
                except (TypeError, ValueError):
                    pass
            stats["fields"].append({
                "field": field,
                "nulls": len(values) - len(present),
                "distinct": len({str(v) for v in present}),
                "min": min(numbers) if numbers else None,
                "max": max(numbers) if numbers else None,
            })
    return render(request, session, "quality.html", rules=rules, latest=latest,
                  stats=stats, profile=profile,
                  entities=list(REGISTRY.entities.values()))


@router.post("/quality/new")
def quality_new(name: str = Form(...), entity_key: str = Form(...),
                field_name: str = Form(...), kind: str = Form("not_null"),
                params: str = Form(""), severity: str = Form("normal"),
                session=Depends(db_session), user=Depends(current_user)):
    service.create_object(session, "meta.quality_rule", {
        "name": name, "entity_key": entity_key, "field_name": field_name,
        "kind": kind, "params": params, "severity": severity, "enabled": True,
    }, user.username)
    session.commit()
    return RedirectResponse("/quality", status_code=303)


@router.post("/quality/run/{rule_id}")
def quality_run(rule_id: str, session=Depends(db_session),
                user=Depends(current_user)):
    service.apply_action(session, "meta.quality_rule", rule_id, "run", {}, user.username)
    session.commit()
    return RedirectResponse("/quality", status_code=303)


@router.post("/quality/scan")
def quality_scan(session=Depends(db_session), user=Depends(current_user)):
    Rule = MODELS["meta.quality_rule"]
    for rule in session.execute(select(Rule).where(Rule.enabled.is_(True))).scalars():
        service.apply_action(session, "meta.quality_rule", rule.id, "run", {}, user.username)
    session.commit()
    return RedirectResponse("/quality", status_code=303)


@router.post("/quality/assign/{result_id}")
def quality_assign(result_id: str, session=Depends(db_session),
                   user=Depends(current_user)):
    service.update_object(session, "meta.quality_result", result_id,
                          {"assignee": user.display_name, "status": "open"},
                          user.username)
    session.commit()
    return RedirectResponse("/quality", status_code=303)


@router.post("/quality/close/{result_id}")
def quality_close(result_id: str, session=Depends(db_session),
                  user=Depends(current_user)):
    service.apply_action(session, "meta.quality_result", result_id, "close", {},
                         user.username)
    session.commit()
    return RedirectResponse("/quality", status_code=303)
