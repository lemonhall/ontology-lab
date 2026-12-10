"""Generic persistence for ontology-declared entities.

Everything here works from an ``Entity`` declaration plus a generated model.
There is no hand-written CRUD per module — adding a field to a module file is
enough for it to appear in the form, the list, the validation and the audit log.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..onto import REGISTRY
from ..onto.model import Entity, Field
from .audit import write_audit
from .formula import check, evaluate
from .models import MODELS, AuditLog, new_id
from .numbering import next_number


class ValidationError(Exception):
    def __init__(self, errors: dict[str, str], message: str = "") -> None:
        self.errors = dict(errors or {})
        self.message = message or "；".join(f"{k}: {v}" for k, v in self.errors.items())
        super().__init__(self.message)


class OperationError(Exception):
    """A business-rule violation that is not attached to a single field."""


# ---------------------------------------------------------------------------
# value handling
# ---------------------------------------------------------------------------

def blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def enum_keys(field: Field) -> tuple[str, ...]:
    if field.enum:
        return REGISTRY.enum(field.enum).keys
    return tuple(k for k, _ in field.choices)


def enum_label(field: Field, value: str) -> str:
    if value is None:
        return ""
    if field.enum:
        return REGISTRY.enum(field.enum).label(value)
    for k, lab in field.choices:
        if k == value:
            return lab
    return value


def coerce_value(field: Field, raw: Any) -> Any:
    if blank(raw):
        return None
    if field.type in ("str", "text", "email", "url", "time"):
        return str(raw).strip()
    if field.type == "int":
        try:
            return int(float(str(raw).strip()))
        except ValueError:
            raise ValueError("需要整数") from None
    if field.type in ("decimal", "money", "qty"):
        try:
            value = Decimal(str(raw).strip().replace(",", ""))
        except (InvalidOperation, ValueError):
            raise ValueError("需要数字") from None
        return value.quantize(Decimal(1).scaleb(-field.decimals))
    if field.type == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "on", "yes", "是")
    if field.type == "date":
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        try:
            return date.fromisoformat(str(raw).strip())
        except ValueError:
            raise ValueError("日期格式应为 YYYY-MM-DD") from None
    if field.type == "datetime":
        if isinstance(raw, datetime):
            return raw
        try:
            return datetime.fromisoformat(str(raw).strip().replace("T", " "))
        except ValueError:
            raise ValueError("时间格式应为 YYYY-MM-DD HH:MM") from None
    if field.type in ("enum", "ref"):
        return str(raw).strip()
    return raw


def validate_values(session, entity: Entity, values: dict, ident: str | None = None) -> dict[str, str]:
    errors: dict[str, str] = {}
    for f in entity.fields:
        if f.is_derived:
            continue
        value = values.get(f.name)
        if f.required and value is None:
            errors[f.name] = "必填"
            continue
        if value is None:
            continue
        if f.type == "enum" and (f.enum or f.choices):
            if value not in enum_keys(f):
                errors[f.name] = "取值无效"
                continue
        if f.type in ("str", "text", "email", "url", "time") and f.max_len:
            if len(str(value)) > f.max_len:
                errors[f.name] = f"最多 {f.max_len} 个字符"
        if f.type == "ref":
            target = MODELS[f.ref]
            if session.get(target, value) is None:
                errors[f.name] = "引用的记录不存在"
        if f.unique:
            model = MODELS[entity.key]
            stmt = select(model.id).where(getattr(model, f.name) == value)
            if ident:
                stmt = stmt.where(model.id != ident)
            if session.execute(stmt).first():
                errors[f.name] = "已存在，不能重复"
    if not errors:
        for expr in entity.constraints:
            if not check(expr, values):
                errors["_row"] = f"不满足约束：{expr}"
    return errors


# ---------------------------------------------------------------------------
# reads
# ---------------------------------------------------------------------------

class RefIndex:
    """Session-scoped cache that turns ids into human labels."""

    def __init__(self, session) -> None:
        self.session = session
        self._cache: dict[tuple[str, str], str] = {}

    def label(self, key: str, ident: str | None) -> str:
        if not ident:
            return ""
        cache_key = (key, ident)
        if cache_key in self._cache:
            return self._cache[cache_key]
        entity = REGISTRY.get(key)
        obj = self.session.get(MODELS[key], ident)
        text = label_of(entity, obj, self) if obj is not None else "(已删除)"
        self._cache[cache_key] = text
        return text


def label_of(entity: Entity, obj, refs: RefIndex | None = None, depth: int = 0) -> str:
    if obj is None:
        return ""
    names = entity.label_fields or ((entity.display,) if entity.display else ())
    parts: list[str] = []
    for name in names:
        f = entity.field(name)
        value = getattr(obj, name, None)
        if f is None:
            continue
        if value is None or value == "":
            continue
        if f.type == "ref" and refs is not None:
            value = refs.label(f.ref, value) if depth < 2 else "…"
        elif f.type == "enum":
            value = enum_label(f, value)
        elif f.type == "bool":
            value = "是" if value else "否"
        parts.append(str(value))
    if not parts:
        return getattr(obj, "number", None) or str(getattr(obj, "id", ""))[:8]
    return " · ".join(parts)


@dataclass
class RowView:
    entity: Entity
    id: str
    raw: dict
    display: dict[str, str]
    label: str
    status: str
    status_label: str
    status_tone: str

    def __getitem__(self, name: str):
        return self.raw.get(name)

    @property
    def number(self) -> str:
        return str(self.raw.get("number") or "")


def format_value(field: Field, value: Any, refs: RefIndex) -> str:
    if value is None:
        return ""
    if field.type == "ref":
        return refs.label(field.ref, value)
    if field.type == "enum":
        return enum_label(field, value)
    if field.type == "bool":
        return "是" if value else "否"
    if field.type in ("money", "decimal"):
        return f"{Decimal(value):,.{field.decimals}f}"
    if field.type == "qty":
        return f"{Decimal(value):,.3f}"
    if field.type == "date":
        return value.isoformat() if hasattr(value, "isoformat") else str(value)
    if field.type == "datetime":
        return value.strftime("%Y-%m-%d %H:%M") if isinstance(value, datetime) else str(value)
    return str(value)


def raw_values(entity: Entity, obj) -> dict:
    values = {}
    stored = {f.name: getattr(obj, f.name, None) for f in entity.stored_fields()}
    for f in entity.fields:
        if f.is_derived:
            try:
                values[f.name] = evaluate(f.formula or "0", stored)
            except Exception:
                values[f.name] = None
        else:
            values[f.name] = stored.get(f.name)
    return values


def view(entity: Entity, obj, refs: RefIndex) -> RowView:
    raw = raw_values(entity, obj)
    display = {f.name: format_value(f, raw.get(f.name), refs) for f in entity.fields}
    state_key = str(raw.get("status") or "")
    state = entity.state(state_key) if state_key else None
    return RowView(
        entity=entity,
        id=str(getattr(obj, "id", "")),
        raw=raw,
        display=display,
        label=label_of(entity, obj, refs),
        status=state_key,
        status_label=state.label if state else state_key,
        status_tone=state.tone if state else "default",
    )


def get(session, key: str, ident: str):
    return session.get(MODELS[key], ident)


def get_or_raise(session, key: str, ident: str):
    obj = get(session, key, ident)
    if obj is None:
        raise OperationError(f"找不到 {REGISTRY.get(key).name}（{ident}）")
    return obj


def _order_clause(model, entity: Entity, sort: str | None):
    sort = sort or entity.sort
    descending = sort.startswith("-")
    name = sort.lstrip("-")
    f = entity.field(name)
    column = getattr(model, name) if f is not None else model.created_at
    return column.desc() if descending else column.asc()


def list_rows(session, key: str, q: str = "", filters: dict | None = None,
              page: int = 1, per: int = 25, sort: str | None = None):
    entity = REGISTRY.get(key)
    model = MODELS[key]
    conditions = []

    if q:
        fields = [f for f in entity.fields if f.searchable]
        if not fields:
            fields = [f for f in entity.fields if f.type in ("str", "text")][:3]
        likes = [getattr(model, f.name).like(f"%{q}%") for f in fields]
        if likes:
            conditions.append(or_(*likes))

    for name, value in (filters or {}).items():
        f = entity.field(name)
        if f is None or blank(value) or f.is_derived:
            continue
        column = getattr(model, name)
        if f.type in ("enum", "ref", "int"):
            conditions.append(column == value)
        elif f.type in ("str", "text", "email", "url"):
            conditions.append(column.like(f"%{value}%"))
        elif f.type in ("decimal", "money", "qty"):
            try:
                conditions.append(column == Decimal(str(value)))
            except InvalidOperation:
                continue
        elif f.type == "bool":
            conditions.append(column == (str(value).lower() in ("1", "true", "yes", "on")))

    total = session.execute(
        select(func.count()).select_from(model).where(*conditions)
    ).scalar_one()

    per = max(5, min(int(per), 100))
    page = max(1, int(page))
    rows = session.execute(
        select(model).where(*conditions)
        .order_by(_order_clause(model, entity, sort))
        .limit(per).offset((page - 1) * per)
    ).scalars().all()

    refs = RefIndex(session)
    return [view(entity, r, refs) for r in rows], total


def options(session, key: str, q: str = "", limit: int = 500) -> list[tuple[str, str]]:
    entity = REGISTRY.get(key)
    model = MODELS[key]
    stmt = select(model)
    names = entity.label_fields or ((entity.display,) if entity.display else ())
    sorts = [n for n in names if entity.field(n) and entity.field(n).type in ("str", "text")]
    if sorts:
        stmt = stmt.order_by(getattr(model, sorts[0]).asc())
    stmt = stmt.limit(limit)
    refs = RefIndex(session)
    return [(str(r.id), label_of(entity, r, refs)) for r in session.execute(stmt).scalars().all()]


def children_rows(session, key: str, ident: str) -> list[tuple[Entity, Field, list[RowView]]]:
    refs = RefIndex(session)
    out = []
    for child, field in REGISTRY.children_of(key):
        model = MODELS[child.key]
        rows = session.execute(
            select(model).where(getattr(model, field.name) == ident)
        ).scalars().all()
        out.append((child, field, [view(child, r, refs) for r in rows]))
    return out


def referencing_rows(session, key: str, ident: str, limit_each: int = 5) -> list[tuple[Entity, Field, int]]:
    out = []
    for other, field in REGISTRY.refs_to(key):
        if field.inline:
            continue
        model = MODELS[other.key]
        n = session.execute(
            select(func.count()).select_from(model).where(getattr(model, field.name) == ident)
        ).scalar_one()
        if n:
            out.append((other, field, n))
    return out


def audit_trail(session, key: str, ident: str, limit: int = 30) -> list[AuditLog]:
    return list(session.execute(
        select(AuditLog)
        .where(AuditLog.entity == key, AuditLog.doc_id == ident)
        .order_by(AuditLog.at.desc())
        .limit(limit)
    ).scalars().all())


def stock_on_hand(session, item_id: str, warehouse_id: str | None = None) -> Decimal:
    from .models import model

    move = model("inv.move")
    stmt = select(func.coalesce(func.sum(move.qty), 0)).where(move.item_id == item_id)
    if warehouse_id:
        stmt = stmt.where(move.warehouse_id == warehouse_id)
    value = session.execute(stmt).scalar_one()
    return Decimal(str(value or 0))


# ---------------------------------------------------------------------------
# writes
# ---------------------------------------------------------------------------

def _merge_defaults(entity: Entity, values: dict) -> dict:
    for f in entity.stored_fields():
        if f.name not in values and f.default is not None:
            values[f.name] = f.default
    return values


def create(session, key: str, data: dict, actor: str = "system"):
    entity = REGISTRY.get(key)
    model = MODELS[key]
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}

    for f in entity.stored_fields():
        if f.name in data:
            try:
                values[f.name] = coerce_value(f, data[f.name])
            except ValueError as exc:
                errors[f.name] = str(exc)

    _merge_defaults(entity, values)
    if entity.states:
        values.setdefault("status", entity.initial_state)
    if entity.numbering:
        values["number"] = next_number(session, entity.key)

    errors.update(validate_values(session, entity, values))
    if errors:
        raise ValidationError(errors)

    obj = model(id=new_id(), created_by=actor, updated_by=actor, **values)
    session.add(obj)
    session.flush()
    write_audit(session, actor, key, obj.id, "create",
                {"number": getattr(obj, "number", None), "label": label_of(entity, obj)})
    return obj


def update(session, key: str, ident: str, data: dict, actor: str = "system"):
    entity = REGISTRY.get(key)
    obj = get_or_raise(session, key, ident)
    current = {f.name: getattr(obj, f.name, None) for f in entity.stored_fields()}
    changed: dict[str, tuple] = {}
    errors: dict[str, str] = {}

    for f in entity.stored_fields():
        if f.name not in data:
            continue
        try:
            new_value = coerce_value(f, data[f.name])
        except ValueError as exc:
            errors[f.name] = str(exc)
            continue
        old_value = current[f.name]
        if new_value != old_value:
            changed[f.name] = (old_value, new_value)
            current[f.name] = new_value

    errors.update(validate_values(session, entity, current, ident=ident))
    if errors:
        raise ValidationError(errors)

    for name, (_, new_value) in changed.items():
        setattr(obj, name, new_value)
    obj.updated_by = actor
    obj.updated_at = datetime.now()
    session.flush()
    if changed:
        write_audit(session, actor, key, ident, "update",
                    {k: [str(v[0]) if v[0] is not None else None,
                         str(v[1]) if v[1] is not None else None] for k, v in changed.items()})
    return obj


def delete(session, key: str, ident: str, actor: str = "system") -> None:
    entity = REGISTRY.get(key)
    obj = get_or_raise(session, key, ident)
    for child, field in REGISTRY.children_of(key):
        child_model = MODELS[child.key]
        n = session.execute(
            select(func.count()).select_from(child_model)
            .where(getattr(child_model, field.name) == ident)
        ).scalar_one()
        if n:
            raise OperationError(f"还有 {n} 条「{child.name}」引用此记录，请先删除明细")
    session.delete(obj)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise OperationError("该记录被其他单据引用，不能删除") from None
    write_audit(session, actor, key, ident, "delete",
                {"number": getattr(obj, "number", None), "label": label_of(entity, obj)})
