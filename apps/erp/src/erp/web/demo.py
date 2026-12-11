"""Guided demo routes (scripted walkthrough on a throwaway database copy)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request

from ..db import Database
from ..demo import TOTAL, demo_path, goto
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
def demo_page(request: Request, session=Depends(db_session), user=Depends(current_user)):
    return render(request, session, "demo.html", total=TOTAL)


@router.post("/demo/api/goto")
def demo_goto(request: Request, payload: dict = Body(...),
              session=Depends(db_session), user=Depends(current_user)):
    step = int(payload.get("step") or 0)
    data = goto(request.app.state.db, _demo_db(request), step)
    html = templates.env.get_template("demo_step.html").render(**data)
    return {
        "step": data["step"],
        "total": TOTAL,
        "title": data["title"],
        "html": html,
    }
