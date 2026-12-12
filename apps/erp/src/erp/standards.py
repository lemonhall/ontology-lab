"""Standard enforcement at the domain write boundary."""

from __future__ import annotations

import re

from sqlalchemy import select

from .engine.models import MODELS
from .engine.repo import ValidationError
from .onto import REGISTRY


def enforce(session, key: str, data: dict) -> None:
    Annotation = MODELS.get("meta.annotation")
    Standard = MODELS.get("meta.standard")
    entity = REGISTRY.entities.get(key)
    if Annotation is None or Standard is None or entity is None:
        return
    notes = {
        a.field_name: a for a in session.execute(
            select(Annotation).where(Annotation.entity_key == key)
        ).scalars()
        if a.field_name and a.standard_code
    }
    if not notes:
        return
    standards = {s.code: s for s in session.execute(select(Standard)).scalars()}
    for name, note in notes.items():
        standard = standards.get(note.standard_code)
        value = data.get(name)
        if standard is None or value in (None, ""):
            continue
        if standard.kind == "naming" and standard.pattern:
            if not re.fullmatch(standard.pattern, str(value)):
                field = entity.field(name)
                raise ValidationError({name: f"{field.label if field else name} 不符合标准 {standard.code}"})
