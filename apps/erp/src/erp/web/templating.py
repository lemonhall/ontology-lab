"""Template environment and shared rendering helpers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from ..engine.audit import read_changes
from ..engine.models import MODELS
from ..engine.repo import enum_label, enum_keys, RowView
from ..onto import REGISTRY

TEMPLATE_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def _money(value, decimals: int = 2) -> str:
    if value is None or value == "":
        return ""
    try:
        return f"{Decimal(str(value)):,.{decimals}f}"
    except Exception:
        return str(value)


def _qty(value, decimals: int = 3) -> str:
    return _money(value, decimals)


def _date(value) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value or "")


def _dt(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return _date(value)


def _enum(field, value) -> str:
    return enum_label(field, value)


def _options(field):
    if field.enum:
        return list(REGISTRY.enum(field.enum).values)
    return list(field.choices)


def _state_meta(entity, key):
    state = entity.state(key)
    if state is None:
        return {"key": key, "label": key, "tone": "default"}
    return {"key": state.key, "label": state.label, "tone": state.tone}


def _field_value(row: RowView, field):
    return row.display.get(field.name, "")


def _audit_changes(row) -> str:
    changes = read_changes(row)
    if not changes:
        return ""
    parts = []
    for key, value in changes.items():
        if isinstance(value, (list, tuple)) and len(value) == 2:
            parts.append(f"{key}: {value[0]} → {value[1]}")
        else:
            parts.append(f"{key}: {value}")
    return "；".join(parts)


templates.env.filters["money"] = _money
templates.env.filters["qty"] = _qty
templates.env.filters["d"] = _date
templates.env.filters["dt"] = _dt
templates.env.filters["enum"] = _enum
def _enum_values(key: str):
    return list(REGISTRY.enum(key).values)


templates.env.globals.update(
    app_registry=REGISTRY,
    enum_options=_options,
    enum_values=_enum_values,
    state_meta=_state_meta,
    field_value=_field_value,
    audit_changes=_audit_changes,
    enum_keys=enum_keys,
)


def render(request, session, name: str, status_code: int = 200, **ctx):
    from .. import config
    from .deps import user_role

    user = getattr(request.state, "user", None)
    user_model = MODELS["auth.user"]
    users = session.execute(
        select(user_model).order_by(user_model.created_at)
    ).scalars().all()
    context = {
        "request": request,
        "user": user,
        "users": users,
        "role": user_role(session, user),
        "nav": build_nav(session, user),
        "app_name": config.APP_NAME,
        "app_subtitle": config.APP_SUBTITLE,
        "registry": REGISTRY,
        "now": datetime.now(),
    }
    context.update(ctx)
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def allowed_modules(session, user) -> set[str]:
    if user is None:
        return {m.key for m in REGISTRY.modules}
    role = session.get(MODELS["auth.role"], user.role_id) if user.role_id else None
    perms = (role.permissions or "").strip() if role is not None else "*"
    if perms in ("*", ""):
        return {m.key for m in REGISTRY.modules}
    return {p.strip() for p in perms.replace("，", ",").split(",") if p.strip()}


def build_nav(session, user):
    allowed = allowed_modules(session, user)
    nav = []
    for module in REGISTRY.modules:
        if module.key not in allowed:
            continue
        entities = [
            REGISTRY.get(key) for key in module.entities
            # child entities are reached through their parent's detail page
            if not REGISTRY.get(key).abstract and not any(f.inline for f in REGISTRY.get(key).fields)
        ]
        if entities:
            nav.append((module, entities))
    return nav
