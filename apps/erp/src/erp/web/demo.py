"""Guided demo routes (scripted walkthrough on a throwaway database copy)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse

from ..db import Database
from ..demo import catalog, demo_path, goto, scenario
from ..demo_figures import figure_for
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
    if key not in ("supply", "contract", "quality"):
        with demo_db.session() as figure_session:
            figures = figure_for(figure_session, key, data["step"])
    html = templates.env.get_template(f"demo_step_{key}.html").render(**data)
    return {
        "step": data["step"],
        "total": module.TOTAL,
        "title": data["title"],
        "figure": figures,
        "html": html,
    }
