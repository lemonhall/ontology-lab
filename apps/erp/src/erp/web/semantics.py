"""Semantic layer and reasoning pages."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from ..engine import service
from ..engine.models import MODELS
from ..semantics import metric_values, ontology_mapping, search_terms
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


@router.get("/semantics")
def semantics_page(request: Request, q: str = "",
                   session=Depends(db_session), user=Depends(current_user)):
    return render(
        request, session, "semantics.html",
        q=q,
        terms=search_terms(session, q),
        metrics=metric_values(session),
        mapping=ontology_mapping(session),
    )


@router.get("/reasoning")
def reasoning_page(request: Request, session=Depends(db_session),
                   user=Depends(current_user)):
    Rule = MODELS["meta.rule"]
    Finding = MODELS["meta.finding"]
    rules = list(session.execute(select(Rule).order_by(Rule.name)).scalars())
    findings = list(session.execute(
        select(Finding).order_by(Finding.found_at.desc(), Finding.number.desc())
    ).scalars())
    open_findings = [f for f in findings if f.status == "open"]
    return render(request, session, "reasoning.html",
                  rules=rules, findings=findings, open_count=len(open_findings))


@router.post("/reasoning/scan")
def reasoning_scan(session=Depends(db_session), user=Depends(current_user)):
    Rule = MODELS["meta.rule"]
    rules = list(session.execute(
        select(Rule).where(Rule.enabled.is_(True))
    ).scalars())
    for rule in rules:
        service.apply_action(session, "meta.rule", rule.id, "run", "web")
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)


@router.post("/reasoning/run/{rule_id}")
def reasoning_run(rule_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.rule", rule_id, "run", "web")
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)
