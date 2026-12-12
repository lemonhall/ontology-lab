"""Generic CRUD routes: every entity declared in the ontology gets these for free."""

from __future__ import annotations

import re

from sqlalchemy import select

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from ..engine import repo, service
from ..engine.models import MODELS
from ..engine.repo import OperationError, RefIndex, ValidationError
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import allowed_modules, render

router = APIRouter()


def _entity(key: str):
    return REGISTRY.entities.get(key)


def _deny(request, session, status: int = 403):
    return render(request, session, "error.html", status_code=status,
                  code=status, message="没有权限访问该模块" if status == 403 else "页面不存在")


def _sections(entity):
    groups: dict[str, list] = {}
    order: list[str] = []
    for f in entity.fields:
        if f.inline:
            continue
        name = f.group or "基本信息"
        if name not in groups:
            groups[name] = []
            order.append(name)
        groups[name].append(f)
    return [(name, groups[name]) for name in order]


def _ref_options(session, entity):
    return {
        f.name: repo.options(session, f.ref)
        for f in entity.fields
        if f.type == "ref" and f.form_visible and not f.inline and not f.readonly
    }



def _enforce_standards(session, key: str, data: dict) -> None:
    Annotation = MODELS.get("meta.annotation")
    Standard = MODELS.get("meta.standard")
    entity = REGISTRY.entities.get(key)
    if Annotation is None or Standard is None or entity is None:
        return
    annotations = {a.field_name: a for a in session.execute(
        select(Annotation).where(Annotation.entity_key == key)
    ).scalars() if a.field_name and a.standard_code}
    if not annotations:
        return
    standards = {s.code: s for s in session.execute(select(Standard)).scalars()}
    for name, note in annotations.items():
        std = standards.get(note.standard_code)
        value = data.get(name)
        if std is None or value in (None, ""):
            continue
        if std.kind == "naming" and std.pattern:
            if not re.fullmatch(std.pattern, str(value)):
                raise ValidationError({name: f"不符合标准 {std.code}：{std.pattern}"})
        if std.kind == "required":
            raise ValidationError({name: f"{entity.field(name).label if entity.field(name) else name} 为标准必填字段"})


def _form_values(entity, form) -> dict:
    data = {}
    for f in entity.stored_fields():
        if f.type == "bool":
            data[f.name] = "1" if form.get(f.name) else "0"
        elif f.name in form:
            data[f.name] = form.get(f.name)
    return data


def _int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------

@router.get("/m/{key}")
def entity_list(request: Request, key: str,
                session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)

    params = request.query_params
    q = params.get("q", "").strip()
    status = params.get("status", "").strip()
    sort = params.get("sort") or None
    page = max(1, _int(params.get("page"), 1))
    per = max(5, min(_int(params.get("per"), 25), 100))

    filters = {
        name: value for name, value in params.items()
        if name in entity.field_names() and name != "status" and value not in (None, "")
    }
    if status:
        filters["status"] = status

    rows, total = repo.list_rows(session, key, q=q, filters=filters, page=page, per=per, sort=sort)
    pages = max(1, (total + per - 1) // per)

    return render(
        request, session, "list.html",
        entity=entity, rows=rows, total=total, page=page, per=per, pages=pages,
        q=q, status=status, sort=sort or entity.sort,
        filters={k: v for k, v in filters.items() if k != "status"},
        msg=params.get("msg"), error=params.get("error"),
    )


# ---------------------------------------------------------------------------
# create
# ---------------------------------------------------------------------------

@router.get("/m/{key}/new")
def entity_new(request: Request, key: str,
               session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)

    values = {
        name: request.query_params[name]
        for name in entity.field_names()
        if name in request.query_params and entity.field(name) and not entity.field(name).is_derived
    }
    return render(
        request, session, "form.html",
        entity=entity, mode="new", action=f"/m/{key}/new",
        values=values, errors={}, general_error=None,
        ref_options=_ref_options(session, entity),
        cancel=f"/m/{key}",
    )


@router.post("/m/{key}/new")
async def entity_create(request: Request, key: str,
                        session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)

    form = await request.form()
    data = _form_values(entity, form)
    actor = user.display_name or user.username if user else "system"
    try:
        _enforce_standards(session, key, data)
        obj = service.create_object(session, key, data, actor)
    except ValidationError as exc:
        return render(
            request, session, "form.html",
            entity=entity, mode="new", action=f"/m/{key}/new",
            values=data, errors=exc.errors, general_error=None,
            ref_options=_ref_options(session, entity), cancel=f"/m/{key}",
            status_code=400,
        )
    except OperationError as exc:
        return render(
            request, session, "form.html",
            entity=entity, mode="new", action=f"/m/{key}/new",
            values=data, errors={}, general_error=str(exc),
            ref_options=_ref_options(session, entity), cancel=f"/m/{key}",
            status_code=400,
        )
    return RedirectResponse(f"/m/{key}/{obj.id}?msg=已创建", status_code=303)


# ---------------------------------------------------------------------------
# edit
# ---------------------------------------------------------------------------

@router.get("/m/{key}/{ident}/edit")
def entity_edit(request: Request, key: str, ident: str,
                session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)
    obj = repo.get(session, key, ident)
    if obj is None:
        return _deny(request, session, 404)

    values = {f.name: getattr(obj, f.name, None) for f in entity.stored_fields()}
    return render(
        request, session, "form.html",
        entity=entity, mode="edit", action=f"/m/{key}/{ident}/edit",
        values=values, errors={}, general_error=None,
        ref_options=_ref_options(session, entity),
        cancel=f"/m/{key}/{ident}",
    )


@router.post("/m/{key}/{ident}/edit")
async def entity_update(request: Request, key: str, ident: str,
                        session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)

    form = await request.form()
    data = _form_values(entity, form)
    actor = user.display_name or user.username if user else "system"
    try:
        _enforce_standards(session, key, data)
        service.update_object(session, key, ident, data, actor)
    except ValidationError as exc:
        return render(
            request, session, "form.html",
            entity=entity, mode="edit", action=f"/m/{key}/{ident}/edit",
            values=data, errors=exc.errors, general_error=None,
            ref_options=_ref_options(session, entity), cancel=f"/m/{key}/{ident}",
            status_code=400,
        )
    except OperationError as exc:
        return render(
            request, session, "form.html",
            entity=entity, mode="edit", action=f"/m/{key}/{ident}/edit",
            values=data, errors={}, general_error=str(exc),
            ref_options=_ref_options(session, entity), cancel=f"/m/{key}/{ident}",
            status_code=400,
        )
    return RedirectResponse(f"/m/{key}/{ident}?msg=已保存", status_code=303)


# ---------------------------------------------------------------------------
# detail
# ---------------------------------------------------------------------------

@router.get("/m/{key}/{ident}")
def entity_detail(request: Request, key: str, ident: str,
                  session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)
    obj = repo.get(session, key, ident)
    if obj is None:
        return _deny(request, session, 404)

    view = repo.view(entity, obj, RefIndex(session))
    children = repo.children_rows(session, key, ident)
    references = repo.referencing_rows(session, key, ident)
    audit = repo.audit_trail(session, key, ident, 20)
    transitions = entity.transitions_from(view.status) if entity.states else ()
    actions = entity.actions_for(view.status) if entity.actions else ()

    params = request.query_params
    return render(
        request, session, "detail.html",
        entity=entity, row=view, obj=obj, sections=_sections(entity),
        children=children, references=references, audit=audit,
        transitions=transitions, actions=actions,
        msg=params.get("msg"), error=params.get("error"),
    )


# ---------------------------------------------------------------------------
# delete + transitions
# ---------------------------------------------------------------------------

@router.post("/m/{key}/{ident}/delete")
def entity_delete(request: Request, key: str, ident: str,
                  session=Depends(db_session), user=Depends(current_user)):
    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)
    actor = user.display_name or user.username if user else "system"
    try:
        repo.delete(session, key, ident, actor)
    except OperationError as exc:
        session.rollback()
        return RedirectResponse(f"/m/{key}/{ident}?error={exc}", status_code=303)
    return RedirectResponse(f"/m/{key}?msg=已删除", status_code=303)


@router.post("/m/{key}/{ident}/t/{event}")
def entity_transition(request: Request, key: str, ident: str, event: str,
                      session=Depends(db_session), user=Depends(current_user)):
    from ..engine import service

    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)
    actor = user.display_name or user.username if user else "system"
    try:
        service.apply_transition(session, key, ident, event, actor)
    except (OperationError, ValidationError) as exc:
        session.rollback()
        return RedirectResponse(f"/m/{key}/{ident}?error={exc}", status_code=303)
    return RedirectResponse(f"/m/{key}/{ident}?msg=操作完成", status_code=303)


@router.post("/m/{key}/{ident}/a/{name}")
async def entity_action(request: Request, key: str, ident: str, name: str,
                        session=Depends(db_session), user=Depends(current_user)):
    from ..engine import service

    entity = _entity(key)
    if entity is None:
        return _deny(request, session, 404)
    if entity.module not in allowed_modules(session, user):
        return _deny(request, session)

    action = entity.action(name)
    if action is None:
        return _deny(request, session, 404)

    form = await request.form()
    params = {p.name: form.get(p.name) for p in action.params}
    actor = user.display_name or user.username if user else "system"
    try:
        service.apply_action(session, key, ident, name, params, actor)
    except ValidationError as exc:
        session.rollback()
        detail = "；".join(f"{k}: {v}" for k, v in exc.errors.items())
        return RedirectResponse(f"/m/{key}/{ident}?error={detail}", status_code=303)
    except OperationError as exc:
        session.rollback()
        return RedirectResponse(f"/m/{key}/{ident}?error={exc}", status_code=303)
    return RedirectResponse(f"/m/{key}/{ident}?msg=操作完成", status_code=303)
