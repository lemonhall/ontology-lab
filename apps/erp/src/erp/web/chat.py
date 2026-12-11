"""Chat page + tool console routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse

from ..agent_tools import TOOLS, execute_tool, summarize
from ..chat import ChatError, load_llm_config, run_chat
from .deps import current_user, db_session
from .templating import render

router = APIRouter()


@router.get("/chat")
def chat_page(request: Request, session=Depends(db_session), user=Depends(current_user)):
    cfg = load_llm_config()
    sid = request.cookies.get("erp_chat") or uuid.uuid4().hex
    tools = [
        {"name": name, "description": spec["description"]}
        for name, spec in TOOLS.items()
    ]
    response = render(
        request, session, "chat.html",
        llm_enabled=cfg.enabled, llm_model=cfg.model, tools=tools,
    )
    response.set_cookie("erp_chat", sid, httponly=True, samesite="lax", max_age=86400 * 7)
    return response


@router.post("/chat/api")
def chat_api(request: Request, payload: dict = Body(...),
             session=Depends(db_session), user=Depends(current_user)):
    cfg = load_llm_config()
    if not cfg.enabled:
        return JSONResponse(
            {"error": "未配置模型。设置环境变量 ERP_LLM_API_KEY，或写入 data/llm.json。"},
            status_code=400,
        )
    message = (payload.get("message") or "").strip()
    if not message:
        return JSONResponse({"error": "消息不能为空"}, status_code=400)

    sid = request.cookies.get("erp_chat") or "anonymous"
    chats = request.app.state.chats
    history = chats.setdefault(sid, [])
    history.append({"role": "user", "content": message})

    try:
        reply, trace = run_chat(session, cfg, history)
    except ChatError as exc:
        history.pop()
        return JSONResponse({"error": str(exc)}, status_code=502)

    history.append({"role": "assistant", "content": reply})
    del history[:-12]
    return {
        "reply": reply,
        "trace": trace,
        "model": cfg.model,
    }


@router.post("/tools/run")
def tools_run(payload: dict = Body(...), session=Depends(db_session),
              user=Depends(current_user)):
    name = payload.get("name") or ""
    args = payload.get("args") or {}
    if not isinstance(args, dict):
        return JSONResponse({"ok": False, "error": "args 必须是 JSON 对象"}, status_code=400)
    ok, data = execute_tool(session, name, args)
    return JSONResponse({
        "ok": ok,
        "result": data,
        "summary": summarize(data),
    }, status_code=200 if ok else 400)
