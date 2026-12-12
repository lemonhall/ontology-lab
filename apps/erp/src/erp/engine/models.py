"""SQLAlchemy models generated from the ontology.

Nothing in this file knows what a "sales order" is. It only knows how to turn a
``Field`` declaration into a column. That is the whole trick: add an entity to a
module file, and it exists in the database, the UI, the API and the export.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from ..db import Base
from ..onto import REGISTRY
from ..onto.model import Entity, Field

TABLE_OF: dict[str, str] = {key: e.table for key, e in REGISTRY.entities.items()}


def new_id() -> str:
    return uuid.uuid4().hex


def _column(field: Field, entity: Entity):
    nullable = not field.required
    if field.type == "str" or field.type in ("email", "url"):
        col = Column(String(field.max_len or 200), nullable=nullable)
    elif field.type == "text":
        col = Column(Text, nullable=nullable)
    elif field.type == "int":
        col = Column(Integer, nullable=nullable)
    elif field.type == "decimal":
        col = Column(Numeric(18, field.decimals), nullable=nullable)
    elif field.type == "money":
        col = Column(Numeric(18, 2), nullable=nullable)
    elif field.type == "qty":
        col = Column(Numeric(18, 3), nullable=nullable)
    elif field.type == "bool":
        col = Column(Boolean, nullable=nullable, default=bool(field.default))
    elif field.type == "date":
        col = Column(Date, nullable=nullable)
    elif field.type == "datetime":
        col = Column(DateTime, nullable=nullable)
    elif field.type == "time":
        col = Column(String(8), nullable=nullable)
    elif field.type == "json":
        col = Column(JSON, nullable=nullable)
    elif field.type == "enum":
        default = field.default or (entity.initial_state if field.name == "status" else None)
        col = Column(String(32), nullable=nullable, default=default)
    elif field.type == "ref":
        target = TABLE_OF.get(field.ref or "")
        if target is None:
            raise ValueError(f"{entity.key}.{field.name}: unknown ref target {field.ref}")
        col = Column(String(32), ForeignKey(f"{target}.id"), nullable=nullable)
    else:  # pragma: no cover - guarded by registry validation
        raise ValueError(f"unsupported field type {field.type}")

    if field.unique:
        col.unique = True
    if field.name == "number" or field.name == "status":
        col.index = True
    return col


def build_model(entity: Entity) -> type:
    attrs: dict[str, object] = {
        "__tablename__": entity.table,
        "__doc__": entity.description or entity.name,
        "id": Column(String(32), primary_key=True, default=new_id),
    }
    for f in entity.stored_fields():
        attrs[f.name] = _column(f, entity)

    attrs["created_at"] = Column(DateTime, default=datetime.now, nullable=False)
    attrs["updated_at"] = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    attrs["created_by"] = Column(String(60), default="", nullable=False)
    attrs["updated_by"] = Column(String(60), default="", nullable=False)

    cls = type(f"E_{entity.key.replace('.', '_')}", (Base,), attrs)
    cls.__entity_key__ = entity.key  # type: ignore[attr-defined]
    return cls


MODELS: dict[str, type] = {key: build_model(e) for key, e in REGISTRY.entities.items() if not e.abstract}


def model(key: str) -> type:
    return MODELS[key]


# ---------------------------------------------------------------------------
# System tables (not part of the business ontology, but needed to run it)
# ---------------------------------------------------------------------------

class AuditLog(Base):
    __tablename__ = "sys_audit_log"

    id = Column(String(32), primary_key=True, default=new_id)
    at = Column(DateTime, default=datetime.now, nullable=False, index=True)
    actor = Column(String(60), default="", nullable=False)
    entity = Column(String(60), nullable=False, index=True)
    doc_id = Column(String(32), nullable=False, index=True)
    action = Column(String(20), nullable=False)
    changes = Column(Text, default="{}", nullable=False)


class DocumentSequence(Base):
    __tablename__ = "sys_document_sequence"

    id = Column(String(80), primary_key=True)
    entity_key = Column(String(60), nullable=False)
    year = Column(Integer, nullable=False)
    last_no = Column(Integer, default=0, nullable=False)


class AppSetting(Base):
    __tablename__ = "sys_setting"

    key = Column(String(60), primary_key=True)
    value = Column(Text, default="", nullable=False)


__all__ = ["MODELS", "model", "new_id", "AuditLog", "DocumentSequence", "AppSetting", "date", "datetime"]
