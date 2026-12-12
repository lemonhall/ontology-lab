"""Contract review pages."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from ..engine import service
from ..engine.models import MODELS
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


@router.get("/contracts")
def contract_list(request: Request, as_of: str = "",
                  session=Depends(db_session), user=Depends(current_user)):
    Contract = MODELS["contract.contract"]
    Finding = MODELS["meta.finding"]
    try:
        day = date.fromisoformat(as_of) if as_of else None
    except ValueError:
        day = None
    contracts = list(session.execute(select(Contract)).scalars())
    if day is not None:
        contracts = [
            c for c in contracts
            if (not c.effective_date or c.effective_date <= day)
            and (not c.expiry_date or c.expiry_date >= day)
        ]
    findings = list(session.execute(
        select(Finding).where(Finding.status == "open")
    ).scalars())
    by_object = {}
    for finding in findings:
        by_object.setdefault(finding.object_id, []).append(finding)
    return render(request, session, "contracts.html",
                  contracts=contracts, by_object=by_object,
                  as_of=day.isoformat() if day else "")


@router.get("/contracts/{contract_id}")
def contract_detail(contract_id: str, request: Request,
                    session=Depends(db_session), user=Depends(current_user)):
    Contract = MODELS["contract.contract"]
    Clause = MODELS["contract.clause"]
    Obligation = MODELS["contract.obligation"]
    Right = MODELS["contract.right"]
    Finding = MODELS["meta.finding"]
    Rule = MODELS["meta.rule"]

    contract = session.get(Contract, contract_id)
    if contract is None:
        return render(request, session, "error.html", status_code=404,
                      code=404, message="合同不存在")
    clauses = list(session.execute(
        select(Clause).where(Clause.contract_id == contract.id).order_by(Clause.clause_no)
    ).scalars())
    obligations = list(session.execute(
        select(Obligation).where(Obligation.contract_id == contract.id)
    ).scalars())
    rights = list(session.execute(
        select(Right).where(Right.contract_id == contract.id)
    ).scalars())
    findings = list(session.execute(
        select(Finding).where(
            Finding.object_id == contract.id, Finding.status == "open",
        )
    ).scalars())
    rules = list(session.execute(
        select(Rule).where(Rule.subject == "contract.contract")
    ).scalars())
    return render(request, session, "contract_detail.html",
                  contract=contract, clauses=clauses, obligations=obligations,
                  rights=rights, findings=findings, rules=rules)


@router.post("/contracts/{contract_id}/review")
def contract_review(contract_id: str, session=Depends(db_session),
                    user=Depends(current_user)):
    service.apply_action(session, "contract.contract", contract_id, "review", "web")
    session.commit()
    return RedirectResponse(f"/contracts/{contract_id}", status_code=303)
