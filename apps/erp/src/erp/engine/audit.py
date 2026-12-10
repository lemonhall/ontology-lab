from __future__ import annotations

import json
from datetime import datetime

from .models import AuditLog


def write_audit(session, actor: str, entity: str, doc_id: str, action: str, changes: dict) -> None:
    session.add(AuditLog(
        actor=actor or "system",
        entity=entity,
        doc_id=doc_id,
        action=action,
        changes=json.dumps(changes, ensure_ascii=False, default=str),
        at=datetime.now(),
    ))


def read_changes(row: AuditLog) -> dict:
    try:
        return json.loads(row.changes or "{}")
    except json.JSONDecodeError:
        return {}
