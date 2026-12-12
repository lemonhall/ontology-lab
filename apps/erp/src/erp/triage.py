"""Deterministic ticket triage: keywords, customer tier, history and SLA."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from .engine.models import MODELS

LEVELS = ["low", "normal", "high", "urgent"]

URGENT_WORDS = (
    "停机", "停产", "起火", "冒烟", "漏电", "触电", "人身", "安全事故",
    "爆炸", "抱死", "冒火",
)
HIGH_WORDS = (
    "异响", "漏油", "断裂", "裂纹", "卡死", "无法启动", "精度", "过热", "振动",
)
LOW_WORDS = ("咨询", "说明书", "发票", "培训", "操作")

OWNER_RULES = (
    (("电气", "漏电", "触电", "跳闸"), "王强"),
    (("发票", "合同", "付款"), "李明"),
    (("异响", "漏油", "断裂", "轴承", "齿轮", "振动"), "马涛"),
)


def _bump(level: str, steps: int = 1) -> str:
    index = min(len(LEVELS) - 1, LEVELS.index(level) + steps)
    return LEVELS[index]


def _suggest_owner(text: str) -> str:
    for words, owner in OWNER_RULES:
        if any(word in text for word in words):
            return owner
    return "马涛"


def triage_ticket(session, ticket) -> dict:
    text = f"{ticket.subject or ''} {ticket.description or ''}"
    reasons: list[str] = []

    if any(word in text for word in URGENT_WORDS):
        level = "urgent"
        reasons.append("命中紧急关键词")
    elif any(word in text for word in HIGH_WORDS):
        level = "high"
        reasons.append("命中高优关键词")
    elif any(word in text for word in LOW_WORDS):
        level = "low"
        reasons.append("命中咨询类关键词")
    else:
        level = "normal"
        reasons.append("未命中关键词，按普通处理")

    customer = session.get(MODELS["mdm.customer"], ticket.customer_id)
    if customer is not None and customer.tier == "key":
        level = _bump(level)
        reasons.append(f"重点客户（{customer.name}）上调一级")
    elif customer is not None and customer.tier == "small":
        level = LEVELS[max(0, LEVELS.index(level) - 1)]
        reasons.append("小客户下调一级")

    since = date.today() - timedelta(days=90)
    Ticket = MODELS["crm.ticket"]
    recent = list(session.execute(
        select(Ticket).where(
            Ticket.customer_id == ticket.customer_id,
            Ticket.id != ticket.id,
            Ticket.created_at >= since,
            Ticket.severity.in_(("high", "urgent")),
        )
    ).scalars())
    if len(recent) >= 2:
        level = _bump(level)
        reasons.append(f"90 天内已有 {len(recent)} 个高优工单，上调一级")

    if ticket.sla_due and ticket.sla_due < date.today() and ticket.status in ("new", "in_progress"):
        level = _bump(level)
        reasons.append("已超过 SLA 承诺日")

    return {
        "severity": level,
        "current_severity": ticket.severity,
        "owner": _suggest_owner(text),
        "reasons": reasons,
        "score": LEVELS.index(level),
    }
