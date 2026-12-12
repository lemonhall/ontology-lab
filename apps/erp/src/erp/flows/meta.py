"""Semantic/reasoning flows: run one rule and materialise findings."""

from __future__ import annotations

import re
from datetime import date, datetime

from sqlalchemy import or_

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler
from ..onto import REGISTRY
from ..reason import evaluate


@handler("meta.run_rule")
def run_rule(ctx) -> dict:
    rule = ctx.row
    if not rule.enabled:
        raise OperationError("规则未启用")
    if rule.status and rule.status != "published":
        raise OperationError("规则尚未发布，不能执行")
    today = date.today()
    if rule.effective_from and rule.effective_from > today:
        raise OperationError("规则尚未生效")
    if rule.effective_to and rule.effective_to < today:
        raise OperationError("规则已失效")
    hits = evaluate(ctx.session, rule)
    Finding = MODELS["meta.finding"]
    created = 0
    for hit in hits:
        exists = ctx.session.execute(
            select(Finding).where(
                Finding.rule_id == rule.id,
                Finding.object_id == hit["object_id"],
                Finding.status == "open",
            )
        ).scalars().first()
        if exists is not None:
            continue
        finding = ctx.create(
            "meta.finding",
            rule_id=rule.id,
            subject_key=rule.subject,
            object_id=hit["object_id"],
            message=hit["message"],
            severity=rule.severity,
            found_at=date.today(),
            status="open",
            rule_version=rule.version or 1,
        )
        for evidence in hit.get("evidence", []):
            ctx.create(
                "meta.evidence",
                subject_type="finding",
                subject_id=finding.id,
                **evidence,
            )
        created += 1
    rule.last_run = date.today()
    return {"rule": rule.name, "hits": len(hits), "created": created}


def _can_manage(ctx, owner_id) -> bool:
    actor = ctx.actor
    if actor in ("system", "seed"):
        return True
    User = MODELS["auth.user"]
    user = ctx.session.execute(
        select(User).where(or_(User.username == actor, User.display_name == actor))
    ).scalars().first()
    if user is None:
        return False
    Role = MODELS["auth.role"]
    role = ctx.session.get(Role, user.role_id) if user.role_id else None
    if role is not None and role.permissions and "*" in str(role.permissions).split(","):
        return True
    return user.id == owner_id


@handler("meta.rule_publish")
def rule_publish(ctx) -> dict:
    rule = ctx.row
    if rule.status != "draft":
        raise OperationError("只有草稿规则可以发布")
    if not _can_manage(ctx, rule.owner_id):
        raise OperationError("只有规则 Owner 或管理员可以发布")
    rule.status = "published"
    rule.effective_from = rule.effective_from or date.today()
    old_version = rule.version or 1
    rule.version = old_version + 1
    Finding = MODELS["meta.finding"]
    for finding in ctx.session.execute(
        select(Finding).where(Finding.rule_id == rule.id,
                              Finding.rule_version < rule.version)
    ).scalars():
        finding.stale = True
    return {"rule": rule.name, "status": "published", "version": rule.version}


@handler("meta.rule_retire")
def rule_retire(ctx) -> dict:
    rule = ctx.row
    if not _can_manage(ctx, rule.owner_id):
        raise OperationError("只有规则 Owner 或管理员可以停用")
    rule.status = "retired"
    return {"rule": rule.name, "status": "retired"}


@handler("meta.term_publish")
def term_publish(ctx) -> dict:
    term = ctx.row
    if term.status == "published":
        raise OperationError("术语已经是发布状态")
    if not _can_manage(ctx, term.owner_id):
        raise OperationError("只有术语 Owner 或管理员可以发布")
    term.status = "published"
    term.effective_from = term.effective_from or date.today()
    return {"term": term.name, "status": "published"}


@handler("meta.term_retire")
def term_retire(ctx) -> dict:
    term = ctx.row
    if not _can_manage(ctx, term.owner_id):
        raise OperationError("只有术语 Owner 或管理员可以停用")
    term.status = "retired"
    return {"term": term.name, "status": "retired"}


@handler("meta.quality_run")
def quality_run(ctx) -> dict:
    rule = ctx.row
    entity = REGISTRY.entities.get(rule.entity_key)
    model = MODELS.get(rule.entity_key)
    if entity is None or model is None:
        raise OperationError(f"未知实体：{rule.entity_key}")
    if rule.field_name not in entity.field_names():
        raise OperationError(f"实体没有字段：{rule.field_name}")
    rows = list(ctx.session.execute(select(model)).scalars())
    values = [(getattr(row, rule.field_name), row) for row in rows]
    params = (rule.params or "").strip()
    failed = []

    if rule.kind == "not_null":
        failed = [(v, r) for v, r in values if v is None or v == ""]
    elif rule.kind == "unique":
        counts = {}
        for value, row in values:
            counts.setdefault(str(value), []).append(row)
        failed = [(v, rows[0]) for v, rows in counts.items() if len(rows) > 1]
    elif rule.kind == "range":
        low, high = [part.strip() for part in params.split(",")]
        for value, row in values:
            if value is None:
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                failed.append((value, row))
                continue
            if (low and number < float(low)) or (high and number > float(high)):
                failed.append((value, row))
    elif rule.kind == "regex":
        pattern = re.compile(params or ".*")
        failed = [(v, r) for v, r in values if v is not None and not pattern.search(str(v))]
    elif rule.kind == "enum":
        allowed = {part.strip() for part in params.split(",") if part.strip()}
        failed = [(v, r) for v, r in values if v is not None and str(v) not in allowed]

    sample = "; ".join(str(v) for v, _ in failed[:5])
    ctx.create(
        "meta.quality_result",
        rule_id=rule.id,
        checked_at=datetime.now(),
        total=len(values),
        failed=len(failed),
        sample=sample,
    )
    return {"rule": rule.name, "total": len(values), "failed": len(failed)}


@handler("meta.quality_close")
def quality_close(ctx) -> dict:
    result = ctx.row
    if result.status == "closed":
        raise OperationError("问题已经关闭")
    result.status = "closed"
    return {"result": result.id, "status": "closed"}
