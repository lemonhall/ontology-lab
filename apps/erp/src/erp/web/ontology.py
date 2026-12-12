"""Ontology overview: taxonomy, inference, health, competency questions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from ..engine.models import MODELS
from ..inference import ancestors, descendants, infer
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


def _taxonomy():
    roots = [e for e in REGISTRY.entities.values() if e.abstract and not e.parent]
    return [
        {"root": root, "children": [REGISTRY.get(key) for key in descendants(root.key)]}
        for root in roots
    ]


def _health(session):
    concrete = [e for e in REGISTRY.entities.values() if not e.abstract]
    inbound = {e.key: 0 for e in REGISTRY.entities.values()}
    outbound = {e.key: 0 for e in REGISTRY.entities.values()}
    for e in REGISTRY.entities.values():
        for f in e.fields:
            if f.type == "ref" and f.ref in inbound:
                outbound[e.key] += 1
                inbound[f.ref] += 1

    issues = []
    orphans = [e.key for e in concrete if inbound[e.key] == 0 and outbound[e.key] == 0]
    if orphans:
        issues.append({"kind": "孤立实体", "rows": orphans,
                       "hint": "没有任何引用关系，考虑补关系或删掉"})

    no_rows = []
    for e in concrete:
        model = MODELS.get(e.key)
        if model is not None and session.execute(
            select(func.count()).select_from(model)
        ).scalar_one() == 0:
            no_rows.append(e.key)
    if no_rows:
        issues.append({"kind": "有类无实例", "rows": no_rows,
                       "hint": "声明了但没有数据"})

    Annotation = MODELS.get("meta.annotation")
    annotated = set()
    if Annotation is not None:
        for row in session.execute(select(Annotation)).scalars():
            annotated.add((row.entity_key, row.field_name))
    missing = [
        f"{e.key}.{f.name}" for e in concrete for f in e.fields
        if (e.key, f.name) not in annotated
    ]
    if missing:
        issues.append({"kind": "未标注字段", "rows": missing[:20],
                       "hint": f"共 {len(missing)} 个字段没有业务标注"})

    cycles = []
    graph = {e.key: [f.ref for f in e.fields
                     if f.type == "ref" and f.ref in REGISTRY.entities]
             for e in concrete}

    def walk(node, path):
        for nxt in graph.get(node, ()):
            if nxt in path:
                cycles.append(" → ".join(path + [nxt]))
            elif len(path) < 6:
                walk(nxt, path + [nxt])

    for node in graph:
        walk(node, [node])
    if cycles:
        issues.append({"kind": "引用环", "rows": sorted(set(cycles))[:5],
                       "hint": "环不一定是错，但要知道"})

    return issues


@router.get("/ontology/overview")
def ontology_overview(request: Request, session=Depends(db_session),
                      user=Depends(current_user)):
    Inference = MODELS["meta.inference"]
    facts = list(session.execute(
        select(Inference).order_by(Inference.predicate).limit(60)
    ).scalars())
    CQ = MODELS["meta.competency_question"]
    questions = list(session.execute(select(CQ).order_by(CQ.code)).scalars())
    relations = []
    for entity in REGISTRY.entities.values():
        for field in entity.fields:
            if field.type == "ref" and (field.inverse or field.transitive):
                relations.append({"entity": entity, "field": field})
    return render(request, session, "ontology_overview.html",
                  taxonomy=_taxonomy(), issues=_health(session),
                  facts=facts, total_facts=session.execute(
                      select(func.count()).select_from(Inference)).scalar_one(),
                  questions=questions, relations=relations)


@router.post("/ontology/infer")
def ontology_infer(session=Depends(db_session), user=Depends(current_user)):
    infer(session, user.username)
    session.commit()
    return RedirectResponse("/ontology/overview", status_code=303)
