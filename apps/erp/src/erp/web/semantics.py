"""Semantic layer and reasoning pages."""

from __future__ import annotations

from datetime import date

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
    User = MODELS["auth.user"]
    owners = {u.id: u.display_name for u in session.execute(select(User)).scalars()}
    return render(
        request, session, "semantics.html",
        q=q,
        terms=search_terms(session, q),
        metrics=metric_values(session),
        mapping=ontology_mapping(session),
        owners=owners,
    )


@router.get("/reasoning")
def reasoning_page(request: Request, as_of: str = "",
                   session=Depends(db_session), user=Depends(current_user)):
    Rule = MODELS["meta.rule"]
    Finding = MODELS["meta.finding"]
    try:
        day = date.fromisoformat(as_of) if as_of else date.today()
    except ValueError:
        day = date.today()
    all_rules = list(session.execute(select(Rule).order_by(Rule.name)).scalars())
    rules = [
        r for r in all_rules
        if (not r.effective_from or r.effective_from <= day)
        and (not r.effective_to or r.effective_to >= day)
    ]
    findings = list(session.execute(
        select(Finding).order_by(Finding.found_at.desc(), Finding.number.desc())
    ).scalars())
    open_findings = [f for f in findings if f.status == "open"]
    return render(request, session, "reasoning.html",
                  rules=rules, findings=findings, open_count=len(open_findings),
                  as_of=day.isoformat())


@router.post("/reasoning/scan")
def reasoning_scan(session=Depends(db_session), user=Depends(current_user)):
    Rule = MODELS["meta.rule"]
    today = date.today()
    rules = [
        rule for rule in session.execute(
            select(Rule).where(Rule.enabled.is_(True), Rule.status == "published")
        ).scalars()
        if (not rule.effective_from or rule.effective_from <= today)
        and (not rule.effective_to or rule.effective_to >= today)
    ]
    for rule in rules:
        service.apply_action(session, "meta.rule", rule.id, "run", "web")
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)


@router.post("/reasoning/run/{rule_id}")
def reasoning_run(rule_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.rule", rule_id, "run", "web")
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)


@router.post("/reasoning/rule/{rule_id}/publish")
def rule_publish(rule_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.rule", rule_id, "publish", {}, user.username)
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)


@router.post("/reasoning/rule/{rule_id}/retire")
def rule_retire(rule_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.rule", rule_id, "retire", {}, user.username)
    session.commit()
    return RedirectResponse("/reasoning", status_code=303)


@router.post("/semantics/term/{term_id}/publish")
def term_publish(term_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.term", term_id, "publish", {}, user.username)
    session.commit()
    return RedirectResponse("/semantics", status_code=303)


@router.post("/semantics/term/{term_id}/retire")
def term_retire(term_id: str, session=Depends(db_session), user=Depends(current_user)):
    service.apply_action(session, "meta.term", term_id, "retire", {}, user.username)
    session.commit()
    return RedirectResponse("/semantics", status_code=303)
