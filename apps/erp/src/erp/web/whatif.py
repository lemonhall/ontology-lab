"""What-if: run the real write path, roll it back, show the diff."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select

from ..engine import service
from ..engine.models import MODELS
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


def _recent(session):
    Execution = MODELS["meta.execution"]
    return list(session.execute(
        select(Execution).order_by(Execution.created_at.desc()).limit(10)
    ).scalars())


@router.get("/whatif")
def whatif_page(request: Request, session=Depends(db_session),
                user=Depends(current_user)):
    return render(request, session, "whatif.html",
                  entities=sorted(REGISTRY.entities),
                  executions=_recent(session),
                  result=None, form={})


@router.post("/whatif")
def whatif_run(entity: str = Form(...), ident: str = Form(...),
               action: str = Form(...), params: str = Form("{}"),
               request: Request = None, session=Depends(db_session),
               user=Depends(current_user)):
    form = {"entity": entity, "ident": ident, "action": action, "params": params}
    try:
        payload = json.loads(params or "{}")
        if not isinstance(payload, dict):
            raise ValueError("必须是 JSON 对象")
    except ValueError as exc:
        result = {"ok": False, "error": f"参数不合法：{exc}", "diff": {}}
    else:
        result = service.preflight(session, entity, ident, action, payload, "web")
    return render(request, session, "whatif.html",
                  entities=sorted(REGISTRY.entities),
                  executions=_recent(session),
                  result=result, form=form)
