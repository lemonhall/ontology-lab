"""JSON API — the surface the ontology experiments can talk to."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from ..engine import repo
from ..engine.repo import OperationError, RefIndex, ValidationError
from ..engine.service import apply_transition
from ..onto import REGISTRY
from .deps import db_session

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


def _row_json(row) -> dict:
    return {
        "id": row.id,
        "entity": row.entity.key,
        "label": row.label,
        "status": row.status,
        "data": {k: _ser(v) for k, v in row.raw.items()},
        "display": row.display,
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


@router.get("/{key}")
def api_list(key: str, request: Request, session=Depends(db_session)):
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
    return {"total": total, "page": page, "per": per, "rows": [_row_json(r) for r in rows]}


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
async def api_create(key: str, request: Request, session=Depends(db_session)):
    entity = _entity_or_404(key)
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="body must be JSON")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="body must be a JSON object")
    try:
        obj = repo.create(session, key, payload, "api")
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return _detail(session, entity, obj)


@router.get("/{key}/{ident}")
def api_get(key: str, ident: str, session=Depends(db_session)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is None:
        raise HTTPException(status_code=404, detail="not found")
    return _detail(session, entity, obj)


@router.patch("/{key}/{ident}")
async def api_update(key: str, ident: str, request: Request, session=Depends(db_session)):
    entity = _entity_or_404(key)
    obj = repo.get(session, key, ident)
    if obj is None:
        raise HTTPException(status_code=404, detail="not found")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="body must be JSON")
    try:
        repo.update(session, key, ident, payload, "api")
    except ValidationError as exc:
        return JSONResponse({"errors": exc.errors}, status_code=422)
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return _detail(session, entity, obj)


@router.delete("/{key}/{ident}")
def api_delete(key: str, ident: str, session=Depends(db_session)):
    entity = _entity_or_404(key)
    try:
        repo.delete(session, key, ident, "api")
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"deleted": ident}


@router.post("/{key}/{ident}/transitions/{event}")
def api_transition(key: str, ident: str, event: str, session=Depends(db_session)):
    entity = _entity_or_404(key)
    try:
        apply_transition(session, key, ident, event, "api")
    except OperationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    obj = repo.get(session, key, ident)
    return _detail(session, entity, obj)


def _detail(session, entity, obj) -> dict:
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
    }

