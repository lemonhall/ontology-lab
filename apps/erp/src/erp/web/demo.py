"""Guided demo routes (scripted walkthrough on a throwaway database copy)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse

from ..db import Database
from ..demo import catalog, demo_path, goto, scenario
from ..demo_figures import figure_for
from ..demo_outcomes import outcome_for
from ..demo_glossary import glossary_for
from .deps import current_user, db_session
from .templating import render, templates

router = APIRouter()


def _demo_db(request: Request) -> Database:
    main = request.app.state.db
    demo = getattr(request.app.state, "demo_db", None)
    if demo is None:
        demo = Database(demo_path(main))
        demo.create_all()
        request.app.state.demo_db = demo
    return demo


@router.get("/demo")
def demo_index(request: Request, session=Depends(db_session), user=Depends(current_user)):
    return render(request, session, "demo_index.html", demos=catalog())


@router.get("/demo/{key}")
def demo_page(key: str, request: Request, session=Depends(db_session),
              user=Depends(current_user)):
    try:
        module = scenario(key)
    except KeyError:
        return render(request, session, "error.html", status_code=404,
                      code=404, message="没有这个演示")
    return render(
        request, session, "demo.html",
        scenario=key, total=module.TOTAL, steps=module.STEPS,
        demo_title=module.TITLE, demo_subtitle=module.SUBTITLE,
    )


@router.post("/demo/api/{key}/goto")
def demo_goto(key: str, request: Request, payload: dict = Body(...),
              session=Depends(db_session), user=Depends(current_user)):
    try:
        module = scenario(key)
    except KeyError:
        return JSONResponse({"error": "unknown scenario"}, status_code=404)
    step = int(payload.get("step") or 0)
    demo_db = _demo_db(request)
    data = goto(request.app.state.db, demo_db, key, step)
    figures = None
    outcome = None
    with demo_db.session() as figure_session:
        outcome = outcome_for(figure_session, key, data["step"])
        if key not in ("supply", "contract", "quality"):
            figures = figure_for(figure_session, key, data["step"])
    html = templates.env.get_template(f"demo_step_{key}.html").render(**data)
    return {
        "step": data["step"],
        "total": module.TOTAL,
        "title": data["title"],
        "figure": figures,
        "outcome": outcome,
        "glossary": glossary_for(key),
        "html": html,
    }


@router.post("/demo/contract/approve")
def contract_approve(request: Request, session=Depends(db_session),
                     user=Depends(current_user)):
    from ..engine import service
    from sqlalchemy import select

    demo = _demo_db(request)
    module = scenario("contract")
    with demo.session() as ds:
        module.goto(ds, 6)
        Decision = __import__("erp.engine.models", fromlist=["MODELS"]).MODELS["meta.decision"]
        decision = ds.execute(
            select(Decision).where(Decision.status == "proposed",
                                   Decision.subject_type == "contract.contract",
                                   Decision.kind == "approve")
            .order_by(Decision.created_at.desc())
        ).scalars().first()
        if decision is None:
            return {"ok": False}
        service.update_object(ds, "meta.decision", decision.id, {
            "status": "approved", "approver": user.display_name,
        }, user.username)
        service.create_object(ds, "meta.receipt", {
            "action": "approve", "entity_key": "contract.contract",
            "object_id": decision.subject_id, "external_ref": decision.number,
            "status": "confirmed", "note": f"批准人 {user.display_name}",
        }, user.username)
        ds.commit()
        data = module.goto(ds, 6)
    return {"ok": True, "html": templates.env.get_template("demo_step_contract.html").render(**data)}
