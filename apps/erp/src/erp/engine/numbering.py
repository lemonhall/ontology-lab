from __future__ import annotations

from datetime import date

from ..onto import REGISTRY
from .models import DocumentSequence


def next_number(session, entity_key: str, year: int | None = None) -> str:
    entity = REGISTRY.get(entity_key)
    if not entity.numbering:
        raise ValueError(f"{entity_key} has no numbering rule")
    year = year or date.today().year
    key = f"{entity_key}:{year}"
    row = session.get(DocumentSequence, key)
    if row is None:
        row = DocumentSequence(id=key, entity_key=entity_key, year=year, last_no=0)
        session.add(row)
    row.last_no += 1
    session.flush()
    return f"{entity.numbering}-{year}-{row.last_no:04d}"
