"""Additive schema migration for the generated tables.

SQLite cannot rename or drop columns safely, so this module only does what is
safe and useful: create missing tables (through SQLAlchemy) and add columns that
exist in the ontology but not in the database. It records a schema fingerprint.
"""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import inspect, text

from ..onto import REGISTRY
from .models import Base, MODELS


def _fingerprint() -> str:
    payload = [
        [entity.key, [field.name for field in entity.stored_fields()]]
        for entity in sorted(REGISTRY.entities.values(), key=lambda e: e.key)
    ]
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def ensure_schema(engine) -> dict:
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    added: list[str] = []

    with engine.begin() as conn:
        for entity in REGISTRY.entities.values():
            if not entity.table or entity.table not in tables:
                continue
            existing = {column["name"] for column in inspector.get_columns(entity.table)}
            model = MODELS.get(entity.key)
            if model is None:
                continue
            for field in entity.stored_fields():
                if field.name in existing:
                    continue
                column = model.__table__.columns.get(field.name)
                if column is None:
                    continue
                ddl_type = column.type.compile(dialect=engine.dialect)
                conn.execute(text(
                    f'ALTER TABLE "{entity.table}" ADD COLUMN "{field.name}" {ddl_type}'
                ))
                added.append(f"{entity.table}.{field.name}")

        fingerprint = _fingerprint()
        row = conn.execute(text(
            "SELECT value FROM sys_setting WHERE key = 'schema_version'"
        )).fetchone()
        previous = row[0] if row else None
        if previous != fingerprint:
            conn.execute(text(
                "INSERT INTO sys_setting (key, value) VALUES ('schema_version', :value) "
                "ON CONFLICT(key) DO UPDATE SET value = :value"
            ), {"value": fingerprint})
            conn.execute(text(
                "INSERT INTO sys_setting (key, value) VALUES ('schema_migration', :value) "
                "ON CONFLICT(key) DO UPDATE SET value = :value"
            ), {"value": f"added={','.join(added) or '-'}"})

    return {"version": _fingerprint(), "previous": previous, "added": added}
