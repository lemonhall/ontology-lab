"""Row- and field-level access policies.

Policies are data: a role, an entity, a scope (all/own) and optional hidden
fields. Default is allow, so existing behaviour is unchanged until a policy is
declared for a role.
"""

from __future__ import annotations

from sqlalchemy import select

from .engine.models import MODELS


def _role(session, user):
    if user is None or not getattr(user, "role_id", None):
        return None
    return session.get(MODELS["auth.role"], user.role_id)


def is_admin(session, user) -> bool:
    role = _role(session, user)
    return bool(role and role.permissions and "*" in str(role.permissions).split(","))


def _policies(session, user, entity_key: str):
    if user is None or not getattr(user, "role_id", None):
        return []
    Policy = MODELS["auth.policy"]
    rows = session.execute(
        select(Policy).where(Policy.role_id == user.role_id)
    ).scalars()
    return [p for p in rows if p.entity_key in (entity_key, "*")]


def _owner_matches(user, row, policy) -> bool:
    if row is None:
        return False
    field = policy.owner_field or "created_by"
    owner = str(getattr(row, field, "") or "")
    return bool(owner) and owner in {getattr(user, "display_name", ""), getattr(user, "username", "")}


def can_read(session, user, entity_key: str, row) -> bool:
    if user is None or is_admin(session, user):
        return True
    policies = _policies(session, user, entity_key)
    if not policies:
        return True
    for policy in policies:
        if policy.scope == "all":
            return True
        if policy.scope == "own" and _owner_matches(user, row, policy):
            return True
    return False


def can_write(session, user, entity_key: str, row) -> bool:
    return can_read(session, user, entity_key, row)


def hidden_fields(session, user, entity_key: str) -> set[str]:
    if user is None or is_admin(session, user):
        return set()
    out: set[str] = set()
    for policy in _policies(session, user, entity_key):
        if policy.hidden_fields:
            out.update(part.strip() for part in policy.hidden_fields.split(",") if part.strip())
    return out


def filter_rows(session, user, entity_key: str, rows):
    return [row for row in rows if can_read(session, user, entity_key, row)]


def mask(entity_key: str, payload: dict, hidden: set[str]) -> dict:
    if not hidden:
        return payload
    for section in ("data", "display"):
        if isinstance(payload.get(section), dict):
            payload[section] = {k: v for k, v in payload[section].items() if k not in hidden}
    return payload
