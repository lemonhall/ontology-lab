"""State transitions and the hook registry.

A transition is data (event, allowed source states, target state, handler name).
The handler is the only imperative part, and it is looked up by name so modules
can be developed independently of the engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from ..onto import REGISTRY
from ..onto.model import Entity
from . import repo
from .audit import write_audit
from .models import MODELS
from .repo import OperationError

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

    # -- convenience wrappers with the actor already bound -----------------
    def create(self, key: str, **data):
        return repo.create(self.session, key, data, self.actor)

    def update(self, key: str, ident: str, **data):
        return repo.update(self.session, key, ident, data, self.actor)

    def get(self, key: str, ident: str | None):
        if not ident:
            return None
        return repo.get(self.session, key, ident)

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
    if match.handler:
        fn = HANDLERS.get(match.handler)
        if fn is None:
            raise OperationError(f"动作未实现：{match.handler}")
        fn(ctx)

    row.status = match.to
    row.updated_by = actor
    row.updated_at = datetime.now()
    session.flush()
    write_audit(session, actor, key, ident, f"transition:{event}",
                {"from": current, "to": match.to})
    return row
