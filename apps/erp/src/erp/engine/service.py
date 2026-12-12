"""State transitions and the hook registry.

A transition is data (event, allowed source states, target state, handler name).
The handler is the only imperative part, and it is looked up by name so modules
can be developed independently of the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from ..onto import REGISTRY
from ..onto.model import Action, Entity
from . import repo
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
        _flows_loaded = True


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


def apply_transition(session, key: str, ident: str, event: str, actor: str = "system"):
    _ensure_flows()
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

    ctx = Ctx(session, actor, entity, row, event)
    outcome: dict = {}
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
                 actor: str = "system") -> dict:
    """Execute either a transition event or a free action by name."""
    _ensure_flows()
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
        return apply_transition(session, key, ident, name, actor)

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

    ctx = Ctx(session, actor, entity, row, name, params=values)
    fn = HANDLERS.get(action.handler)
    if fn is None:
        raise OperationError(f"动作未实现：{action.handler}")
    result = fn(ctx) or {}

    row.updated_by = actor
    row.updated_at = datetime.now()
    session.flush()
    write_audit(session, actor, key, ident, f"action:{name}", {
        "params": {k: str(v) for k, v in values.items()},
        "result": result,
    })
    return {"kind": "action", "name": name, "status": getattr(row, "status", None),
            "label": action.label, "result": result}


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
