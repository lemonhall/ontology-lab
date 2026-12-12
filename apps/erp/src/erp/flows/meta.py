"""Semantic/reasoning flows: run one rule and materialise findings."""

from __future__ import annotations

from datetime import date

from sqlalchemy import or_

from sqlalchemy import select

from ..engine.models import MODELS
from ..engine.repo import OperationError
from ..engine.service import handler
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
    return {"rule": rule.name, "status": "published"}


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
