"""State transitions and the hook registry.

A transition is data (event, allowed source states, target state, handler name).
The handler is the only imperative part, and it is looked up by name so modules
can be developed independently of the engine.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from ..onto import REGISTRY
from ..onto.model import Action, Entity
from . import repo
from ..standards import enforce as enforce_standards
from ..permissions import can_write
from .audit import write_audit
from .models import MODELS
from .repo import OperationError, ValidationError

HANDLERS: dict[str, object] = {}
_flows_loaded = False


def _ensure_flows() -> None:
    """Import the flows package once so handlers are registered."""
    global _flows_loaded
    if not _flows_loaded:
        import erp.flows  # noqa: F401
        _validate_handlers()
        _flows_loaded = True


def _validate_handlers() -> None:
    missing = []
    for entity in REGISTRY.entities.values():
        for transition in entity.transitions:
            if transition.handler and transition.handler not in HANDLERS:
                missing.append(f"{entity.key}.{transition.event} -> {transition.handler}")
        for action in entity.actions:
            if action.handler not in HANDLERS:
                missing.append(f"{entity.key}.{action.name} -> {action.handler}")
    if missing:
        raise OperationError("未注册的处理器：" + "；".join(missing))


def handler(name: str):
    def decorate(fn):
        HANDLERS[name] = fn
        return fn

    return decorate


@dataclass
class Ctx:
    session: object
    actor: str
    entity: Entity
    row: object
    event: str
    params: dict = field(default_factory=dict)

    # -- convenience wrappers with the actor already bound -----------------
    def create(self, key: str, **data):
        return repo.create(self.session, key, data, self.actor)

    def update(self, key: str, ident: str, **data):
        return repo.update(self.session, key, ident, data, self.actor)

    def get(self, key: str, ident: str | None):
        if not ident:
            return None
        return repo.get(self.session, key, ident)

    def param(self, name: str, default=None):
        return self.params.get(name, default)

    def lines(self, key: str, field: str) -> list:
        model = MODELS[key]
        order = getattr(model, "line_no", None)
        stmt = select(model).where(getattr(model, field) == self.row.id)
        if order is not None:
            stmt = stmt.order_by(order.asc())
        return list(self.session.execute(stmt).scalars().all())

    def fail(self, message: str):
        raise OperationError(message)


def _jsonable(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _snapshot(session, key: str, ident: str) -> dict:
    entity = REGISTRY.get(key)
    row = repo.get_or_raise(session, key, ident)
    raw = repo.raw_values(entity, row)
    return {name: _jsonable(value) for name, value in raw.items()}


def _diff(before: dict, after: dict) -> dict:
    return {
        name: {"before": before.get(name), "after": after.get(name)}
        for name in after if before.get(name) != after.get(name)
    }


def _handler_version(fn) -> str:
    try:
        source = inspect.getsource(fn)
    except (OSError, TypeError):
        return ""
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]


def _record_execution(session, *, entity_key: str, object_id: str, action: str,
                      kind: str, actor: str, params: dict, before: dict,
                      after: dict, request_id: str | None, handler_version: str,
                      result: dict, error: str | None = None):
    return repo.create(session, "meta.execution", {
        "entity_key": entity_key,
        "object_id": object_id,
        "action": action,
        "kind": kind,
        "actor": actor,
        "params": json.dumps(params, ensure_ascii=False, default=str),
        "before": json.dumps(before, ensure_ascii=False, default=str),
        "after": json.dumps(after, ensure_ascii=False, default=str),
        "status": "error" if error else "ok",
        "error": error or "",
        "request_id": request_id or None,
        "handler_version": handler_version,
        "result": json.dumps(result, ensure_ascii=False, default=str),
        "created_at": datetime.now(),
    }, "system")


def _replay(session, request_id: str | None):
    if not request_id:
        return None
    Execution = MODELS["meta.execution"]
    row = session.execute(
        select(Execution).where(
            Execution.request_id == request_id, Execution.status == "ok",
        )
    ).scalars().first()
    if row is None:
        return None
    after = json.loads(row.after or "{}")
    return {
        "kind": row.kind,
        "name": row.action,
        "status": after.get("status"),
        "result": json.loads(row.result or "{}"),
        "replay": True,
    }


def apply_transition(session, key: str, ident: str, event: str, actor: str = "system",
                     request_id: str | None = None, confirmed: bool = False):
    _ensure_flows()
    replay = _replay(session, request_id)
    if replay is not None:
        return replay
    _assert_can_write(session, actor, key, ident)
    entity = REGISTRY.get(key)
    row = repo.get_or_raise(session, key, ident)
    current = getattr(row, "status", None)
    match = next(
        (t for t in entity.transitions
         if t.event == event and (not t.sources or current in t.sources)),
        None,
    )
    if match is None:
        labels = "、".join(t.label for t in entity.transitions_from(current)) or "无"
        raise OperationError(f"当前状态不允许该操作。可用动作：{labels}")

    before = _snapshot(session, key, ident)
    ctx = Ctx(session, actor, entity, row, event)
    outcome: dict = {}
    fn = None
    if match.handler:
        fn = HANDLERS.get(match.handler)
        if fn is None:
            raise OperationError(f"动作未实现：{match.handler}")
        outcome = fn(ctx) or {}

    row.status = match.to
    row.updated_by = actor
    row.updated_at = datetime.now()
    session.flush()
    write_audit(session, actor, key, ident, f"transition:{event}",
                {"from": current, "to": match.to})
    after = _snapshot(session, key, ident)
    _record_execution(
        session, entity_key=key, object_id=ident, action=event, kind="transition",
        actor=actor, params={"from": current, "to": match.to}, before=before,
        after=after, request_id=request_id,
        handler_version=_handler_version(fn) if fn else "", result=outcome,
    )
    return {"kind": "transition", "name": event, "status": row.status,
            "label": match.label, "result": outcome}


# ---------------------------------------------------------------------------
# Actions: the broader write surface
# ---------------------------------------------------------------------------

def _validate_params(entity: Entity, action: Action, raw: dict) -> dict:
    values: dict = {}
    errors: dict[str, str] = {}
    for p in action.params:
        field = p.to_field()
        raw_value = raw.get(p.name)
        if repo.blank(raw_value):
            if p.required:
                errors[p.name] = "必填"
            elif p.default is not None:
                values[p.name] = p.default
            continue
        try:
            value = repo.coerce_value(field, raw_value)
        except ValueError as exc:
            errors[p.name] = str(exc)
            continue
        if p.type == "enum" and (p.enum or p.choices):
            if value not in repo.enum_keys(field):
                errors[p.name] = "取值无效"
                continue
        if p.type in ("int", "decimal") and value is not None:
            number = Decimal(str(value))
            if p.min is not None and number < Decimal(str(p.min)):
                errors[p.name] = f"不能小于 {p.min}"
                continue
            if p.max is not None and number > Decimal(str(p.max)):
                errors[p.name] = f"不能大于 {p.max}"
                continue
        values[p.name] = value

    if errors:
        raise ValidationError(errors)
    return values


def apply_action(session, key: str, ident: str, name: str, params: dict | None = None,
                 actor: str = "system", request_id: str | None = None,
                 confirmed: bool = False) -> dict:
    """Execute either a transition event or a free action by name."""
    _ensure_flows()
    replay = _replay(session, request_id)
    if replay is not None:
        return replay
    _assert_can_write(session, actor, key, ident)
    entity = REGISTRY.get(key)
    row = repo.get_or_raise(session, key, ident)
    current = getattr(row, "status", None)
    params = params or {}

    transition = next(
        (t for t in entity.transitions if t.event == name),
        None,
    )
    if transition is not None:
        if transition.sources and current not in transition.sources:
            allowed = "、".join(
                entity.state(s).label if entity.state(s) else s for s in transition.sources
            )
            raise OperationError(f"当前状态不允许「{transition.label}」，需要：{allowed}")
        return apply_transition(session, key, ident, name, actor,
                                request_id=request_id, confirmed=confirmed)

    action = entity.action(name)
    if action is None:
        raise OperationError(f"未知操作：{name}")
    if action.sources and current not in action.sources:
        allowed = "、".join(
            entity.state(s).label if entity.state(s) else s for s in action.sources
        )
        raise OperationError(f"当前状态不允许「{action.label}」，需要：{allowed}")

    values = _validate_params(entity, action, params)
    for p in action.params:
        if p.type == "ref" and values.get(p.name):
            if repo.get(session, p.ref, values[p.name]) is None:
                raise ValidationError({p.name: "引用的记录不存在"})

    if action.requires_confirmation and not confirmed:
        pending = repo.create(session, "meta.pending_action", {
            "entity_key": key,
            "object_id": ident,
            "action": name,
            "params": json.dumps({k: str(v) for k, v in values.items()},
                                 ensure_ascii=False),
            "request_id": request_id or None,
            "status": "pending",
            "requested_by": actor,
            "created_at": datetime.now(),
            "expires_at": datetime.now() + timedelta(minutes=10),
        }, actor)
        return {
            "kind": "pending", "name": name, "label": action.label,
            "pending_id": pending.id, "number": pending.number,
            "expires_at": pending.expires_at.isoformat() if pending.expires_at else None,
        }

    before = _snapshot(session, key, ident)
    ctx = Ctx(session, actor, entity, row, name, params=values)
    fn = HANDLERS.get(action.handler)
    if fn is None:
        raise OperationError(f"动作未实现：{action.handler}")
    result = fn(ctx) or {}
    try:
        repo.create(session, "meta.decision", {
            "subject_type": key, "subject_id": ident, "kind": "execute",
            "action_key": name, "actor": actor, "approver": actor,
            "status": "executed", "decided_at": datetime.now(),
            "note": "动作执行后自动记录",
        }, actor)
        if result.get("kind") != "pending":
            repo.create(session, "meta.receipt", {
                "action": name, "entity_key": key, "object_id": ident,
                "external_ref": f"{name.upper()}-{ident[:6]}",
                "status": "confirmed", "received_at": datetime.now(),
                "note": "本地回执（演示环境）",
            }, actor)
    except Exception:
        pass

    row.updated_by = actor
    row.updated_at = datetime.now()
    session.flush()
    write_audit(session, actor, key, ident, f"action:{name}", {
        "params": {k: str(v) for k, v in values.items()},
        "result": result,
    })
    after = _snapshot(session, key, ident)
    _record_execution(
        session, entity_key=key, object_id=ident, action=name, kind="action",
        actor=actor, params={k: _jsonable(v) for k, v in values.items()},
        before=before, after=after, request_id=request_id,
        handler_version=_handler_version(fn), result=result,
    )
    return {"kind": "action", "name": name, "status": getattr(row, "status", None),
            "label": action.label, "result": result}


def _actor_user(session, actor: str):
    User = repo.MODELS.get("auth.user")
    if User is None or not actor:
        return None
    from sqlalchemy import or_, select as _select
    return session.execute(
        _select(User).where(or_(User.username == actor, User.display_name == actor))
    ).scalars().first()


def _assert_can_write(session, actor: str, key: str, ident: str) -> None:
    row = repo.get(session, key, ident)
    user = _actor_user(session, actor)
    if row is None or user is None:
        return
    if not can_write(session, user, key, row):
        raise OperationError("无权操作该记录")


def create_object(session, key: str, data: dict, actor: str = "system"):
    """Plain data entry, recorded like an action but without business rules."""
    enforce_standards(session, key, data)
    row = repo.create(session, key, data, actor)
    after = _snapshot(session, key, row.id)
    _record_execution(
        session, entity_key=key, object_id=row.id, action="create",
        kind="create", actor=actor, params={k: _jsonable(v) for k, v in data.items()},
        before={}, after=after, request_id=None, handler_version="", result={},
    )
    return row


def update_object(session, key: str, ident: str, data: dict, actor: str = "system"):
    """Plain edit, recorded with a before/after diff."""
    enforce_standards(session, key, data)
    _assert_can_write(session, actor, key, ident)
    before = _snapshot(session, key, ident)
    row = repo.update(session, key, ident, data, actor)
    after = _snapshot(session, key, ident)
    _record_execution(
        session, entity_key=key, object_id=ident, action="update",
        kind="update", actor=actor, params={k: _jsonable(v) for k, v in data.items()},
        before=before, after=after, request_id=None, handler_version="", result={},
    )
    return row


def preflight(session, key: str, ident: str, name: str, params: dict | None = None,
              actor: str = "preflight") -> dict:
    """Run the real write path inside a SAVEPOINT, then roll it back."""
    entity = REGISTRY.get(key)
    before = _snapshot(session, key, ident)
    savepoint = session.begin_nested()
    try:
        result = apply_action(session, key, ident, name, params or {}, actor,
                              confirmed=True)
        after = _snapshot(session, key, ident)
        diff = _diff(before, after)
        savepoint.rollback()
        return {"ok": True, "diff": diff, "result": result,
                "before": before, "after": after}
    except (OperationError, ValidationError) as exc:
        savepoint.rollback()
        return {"ok": False, "error": str(exc), "diff": {},
                "before": before, "after": before}


def confirm_pending(session, pending_id: str, actor: str = "system") -> dict:
    Pending = MODELS["meta.pending_action"]
    pending = session.get(Pending, pending_id)
    if pending is None:
        raise OperationError("待确认动作不存在")
    if pending.status != "pending":
        raise OperationError(f"待确认动作状态为 {pending.status}，不能确认")
    if pending.expires_at and datetime.now() > pending.expires_at:
        pending.status = "expired"
        session.flush()
        raise OperationError("待确认动作已过期")
    result = apply_action(
        session, pending.entity_key, pending.object_id, pending.action,
        json.loads(pending.params or "{}"), actor,
        request_id=pending.request_id, confirmed=True,
    )
    pending.status = "confirmed"
    pending.result = json.dumps(result, ensure_ascii=False, default=str)
    session.flush()
    return result


def param_json(p) -> dict:
    return {
        "name": p.name, "label": p.label, "type": p.type, "required": p.required,
        "enum": p.enum, "choices": [[k, v] for k, v in p.choices],
        "default": p.default, "min": p.min, "max": p.max, "help": p.help,
    }


def describe_actions(entity: Entity, row) -> list[dict]:
    """Every operation defined on the entity, with an availability verdict."""
    state = getattr(row, "status", None)
    out: list[dict] = []
    for t in entity.transitions:
        enabled = not t.sources or state in t.sources
        out.append({
            "kind": "transition", "name": t.event, "label": t.label,
            "description": "", "to": t.to, "sources": list(t.sources),
            "params": [], "confirm": t.confirm,
            "primary": t.primary, "danger": t.danger,
            "enabled": enabled,
            "reason": "" if enabled else "当前状态不允许",
        })
    for a in entity.actions:
        enabled = not a.sources or state in a.sources
        out.append({
            "kind": "action", "name": a.name, "label": a.label,
            "description": a.description, "to": None, "sources": list(a.sources),
            "params": [param_json(p) for p in a.params], "confirm": a.confirm,
            "primary": a.primary, "danger": a.danger,
            "enabled": enabled,
            "reason": "" if enabled else "当前状态不允许",
        })
    return out
