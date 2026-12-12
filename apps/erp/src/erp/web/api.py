"""JSON API — the surface the ontology experiments can talk to."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from ..engine import repo
from ..engine import service
from ..engine.repo import OperationError, RefIndex, ValidationError
from ..onto import REGISTRY
from ..permissions import can_read, can_write, filter_rows, hidden_fields, mask
from .deps import current_user, db_session

router = APIRouter(prefix="/api")


def _ser(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _entity_or_404(key: str):
    entity = REGISTRY.entities.get(key)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"unknown entity: {key}")
    return entity


def _row_json(row, hidden: set[str] | None = None) -> dict:
    hidden = hidden or set()
    return {
        "id": row.id,
        "entity": row.entity.key,
        "label": row.label,
        "status": row.status,
        "data": {k: _ser(v) for k, v in row.raw.items() if k not in hidden},
        "display": {k: v for k, v in row.display.items() if k not in hidden},
    }


@router.get("/meta")
def api_meta():
    return REGISTRY.summary()


@router.get("/entities")
def api_entities(request: Request):
    module = request.query_params.get("module")
    entities = [
        {"key": e.key, "name": e.name, "module": e.module, "table": e.table,
         "icon": e.icon, "description": e.description,
         "fields": len(e.fields), "states": len(e.states)}
        for e in REGISTRY.entities.values()
        if not module or e.module == module
    ]
    return {"count": len(entities), "entities": entities}


@router.get("/entities/{key}")
def api_entity(key: str):
    entity = _entity_or_404(key)
    return {
        "key": entity.key, "name": entity.name, "module": entity.module,
        "table": entity.table, "description": entity.description,
        "numbering": entity.numbering, "constraints": list(entity.constraints),
        "fields": [
            {"name": f.name, "label": f.label, "type": f.type, "required": f.required,
             "unique": f.unique, "enum": f.enum, "ref": f.ref, "formula": f.formula,
             "inline": f.inline, "max_len": f.max_len, "help": f.help}
            for f in entity.fields
        ],
        "states": [{"key": s.key, "label": s.label} for s in entity.states],
        "transitions": [
            {"event": t.event, "label": t.label, "to": t.to,
             "sources": list(t.sources), "handler": t.handler}
            for t in entity.transitions
        ],
    }


# ---------------------------------------------------------------------------
# Actions: discover what an object allows, then invoke it
# ---------------------------------------------------------------------------

@router.get("/actions/{key}")
def api_action_catalog(key: str):
    entity = _entity_or_404(key)
    out = []
    for t in entity.transitions:
        out.append({
            "kind": "transition", "name": t.event, "label": t.label,
            "description": "", "to": t.to, "sources": list(t.sources),
            "params": [], "confirm": t.confirm,
            "primary": t.primary, "danger": t.danger,
        })
    for a in entity.actions:
        out.append({
            "kind": "action", "name": a.name, "label": a.label,
            "description": a.description, "to": None, "sources": list(a.sources),
            "params": [service.param_json(p) for p in a.params],
            "confirm": a.confirm, "primary": a.primary, "danger": a.danger,
        })
    return {"entity": key, "count": len(out), "actions": out}


@router.get("/actions/{key}/{ident}")
def api_object_actions(key: str, ident: str, session=Depends(db_session)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is None:
        raise HTTPException(status_code=404, detail="not found")
    actions = service.describe_actions(entity, obj)
    return {
        "entity": key, "id": ident,
        "status": getattr(obj, "status", None),
        "actions": actions,
        "enabled": [a["name"] for a in actions if a["enabled"]],
    }


async def _json_body(request: Request) -> dict:
    body = await request.body()
    if not body:
        return {}
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="body must be a JSON object")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="body must be a JSON object")
    return payload


@router.post("/actions/pending/{pending_id}/confirm")
def api_confirm_pending(pending_id: str, session=Depends(db_session)):
    try:
        return service.confirm_pending(session, pending_id, "api")
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.post("/actions/{key}/{ident}/{name}/validate")
async def api_validate_action(key: str, ident: str, name: str, request: Request,
                              session=Depends(db_session)):
    entity = _entity_or_404(key)
    if repo.get(session, key, ident) is None:
        raise HTTPException(status_code=404, detail="not found")
    payload = await _json_body(request)
    return service.preflight(session, key, ident, name, payload, "api")


@router.post("/actions/{key}/{ident}/{name}")
async def api_run_action(key: str, ident: str, name: str, request: Request,
                         session=Depends(db_session), user=Depends(current_user)):
    entity = _entity_or_404(key)
    if repo.get(session, key, ident) is None:
        raise HTTPException(status_code=404, detail="not found")
    payload = await _json_body(request)
    request_id = payload.pop("_request_id", None)
    confirmed = bool(payload.pop("_confirmed", False))
    actor = payload.pop("_actor", user.username)
    try:
        result = service.apply_action(session, key, ident, name, payload, actor,
                                      request_id=request_id, confirmed=confirmed)
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return result


@router.get("/{key}")
def api_list(key: str, request: Request, session=Depends(db_session),
             user=Depends(current_user)):
    entity = _entity_or_404(key)
    params = request.query_params
    q = params.get("q", "")
    try:
        page = int(params.get("page", 1))
        per = int(params.get("per", 25))
    except ValueError:
        raise HTTPException(status_code=400, detail="page/per must be integers")
    filters = {
        name: value for name, value in params.items()
        if name in entity.field_names() and value not in (None, "")
    }
    rows, total = repo.list_rows(session, key, q=q, filters=filters,
                                 page=page, per=per, sort=params.get("sort"))
    rows = filter_rows(session, user, key, rows)
    hidden = hidden_fields(session, user, key)
    return {"total": len(rows), "page": page, "per": per,
            "rows": [_row_json(r, hidden) for r in rows]}


@router.get("/stock/on-hand")
def api_stock(session=Depends(db_session)):
    from sqlalchemy import select as _select

    Item = repo.MODELS["mdm.item"]
    out = []
    for item in session.execute(_select(Item)).scalars():
        qty = repo.stock_on_hand(session, item.id)
        if qty:
            out.append({"id": item.id, "code": item.code, "name": item.name,
                        "qty": float(qty),
                        "value": float(qty * Decimal(str(item.standard_cost or 0)))})
    return {"rows": out}


@router.post("/{key}")
async def api_create(key: str, request: Request, session=Depends(db_session),
                     user=Depends(current_user)):
    entity = _entity_or_404(key)
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="body must be JSON")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="body must be a JSON object")
    try:
        obj = service.create_object(session, key, payload, user.username)
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return _detail(session, entity, obj)


@router.get("/{key}/{ident}")
def api_get(key: str, ident: str, session=Depends(db_session),
            user=Depends(current_user)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is None or not can_read(session, user, key, obj):
        raise HTTPException(status_code=404, detail="not found")
    payload = _detail(session, entity, obj)
    return mask(key, payload, hidden_fields(session, user, key))


@router.patch("/{key}/{ident}")
async def api_update(key: str, ident: str, request: Request,
                      session=Depends(db_session), user=Depends(current_user)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is None or not can_write(session, user, key, obj):
        raise HTTPException(status_code=404, detail="not found")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="body must be JSON")
    try:
        service.update_object(session, key, ident, payload, user.username)
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return _detail(session, entity, obj)


@router.delete("/{key}/{ident}")
def api_delete(key: str, ident: str, session=Depends(db_session),
               user=Depends(current_user)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is not None and not can_write(session, user, key, obj):
        raise HTTPException(status_code=404, detail="not found")
    try:
        repo.delete(session, key, ident, "api")
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"deleted": ident}


@router.post("/{key}/{ident}/transitions/{event}")
def api_transition(key: str, ident: str, event: str, session=Depends(db_session)):
    entity = _entity_or_404(key)
    try:
        service.apply_transition(session, key, ident, event, "api")
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    obj = repo.get(session, key, ident)
    return _detail(session, entity, obj)


def _detail(session, entity, obj, hidden: set[str] | None = None) -> dict:
    view = repo.view(entity, obj, RefIndex(session))
    return {
        "id": obj.id, "entity": entity.key, "label": view.label,
        "status": view.status, "status_label": view.status_label,
        "data": {k: _ser(v) for k, v in view.raw.items()},
        "display": view.display,
        "children": [
            {"entity": child.key, "name": child.name, "count": len(rows)}
            for child, _field, rows in repo.children_rows(session, entity.key, obj.id)
        ],
        "actions": service.describe_actions(entity, obj),
    }

