"""Per-demo receipts, decisions and KPIs for the closing strip."""

from __future__ import annotations

from sqlalchemy import func, select

from .engine.models import MODELS

SCENARIO_ENTITY = {
    "supply": "scm.disruption",
    "atp": "sales.order",
    "supplier": "mdm.supplier",
    "quality": "qm.ncr",
    "crm": "crm.lead",
    "mes": "mes.downtime",
    "contract": "contract.contract",
    "governance": "meta.rule",
    "model": "meta.model_release",
    "ontology": "meta.inference",
    "spine": "sales.order",
}


def _count(session, key: str) -> int:
    model = MODELS.get(key)
    if model is None:
        return 0
    return session.execute(select(func.count()).select_from(model)).scalar_one()


def outcome_for(session, key: str, step: int) -> dict:
    entity_key = SCENARIO_ENTITY.get(key)
    Receipt = MODELS.get("meta.receipt")
    Decision = MODELS.get("meta.decision")
    receipts = []
    decisions = []
    if Receipt is not None and entity_key:
        receipts = list(session.execute(
            select(Receipt).where(Receipt.entity_key == entity_key)
            .order_by(Receipt.received_at.desc()).limit(3)
        ).scalars())
    if Decision is not None and entity_key:
        decisions = list(session.execute(
            select(Decision).where(Decision.subject_type == entity_key)
            .order_by(Decision.decided_at.desc()).limit(3)
        ).scalars())

    kpis = []
    if key == "supply":
        kpis = [("断供事件", _count(session, "scm.disruption")),
                ("受影响订单", _count(session, "sales.order")),
                ("补单", _count(session, "purchase.order"))]
    elif key == "contract":
        kpis = [("合同", _count(session, "contract.contract")),
                ("条款", _count(session, "contract.clause")),
                ("结论", _count(session, "meta.finding"))]
    elif key == "quality":
        kpis = [("客诉", _count(session, "qm.ncr")),
                ("批次", _count(session, "inv.lot")),
                ("冻结", _count(session, "meta.receipt"))]
    elif key == "governance":
        kpis = [("规则", _count(session, "meta.rule")),
                ("证据", _count(session, "meta.evidence")),
                ("决策", _count(session, "meta.decision"))]
    elif key == "model":
        kpis = [("实体", _count(session, "meta.annotation")),
                ("血缘", _count(session, "meta.lineage")),
                ("质量规则", _count(session, "meta.quality_rule"))]
    elif key == "ontology":
        kpis = [("推理事实", _count(session, "meta.inference")),
                ("CQ", _count(session, "meta.competency_question")),
                ("关系", _count(session, "meta.lineage"))]
    elif key == "crm":
        kpis = [("线索", _count(session, "crm.lead")),
                ("客户", _count(session, "mdm.customer")),
                ("商机", _count(session, "crm.opportunity"))]
    elif key == "mes":
        kpis = [("工单", _count(session, "production.order")),
                ("报工", _count(session, "mes.report")),
                ("停机", _count(session, "mes.downtime"))]
    elif key == "supplier":
        kpis = [("供应商", _count(session, "mdm.supplier")),
                ("收货", _count(session, "purchase.receipt")),
                ("断供", _count(session, "scm.disruption"))]
    elif key in ("atp", "spine"):
        kpis = [("订单", _count(session, "sales.order")),
                ("发货", _count(session, "sales.delivery")),
                ("发票", _count(session, "sales.invoice")),
                ("收款", _count(session, "fin.payment"))]

    deltas = {
        "supply": "缺口 158，补单 50 件（草稿）后还剩 108。",
        "contract": "4 条风险 → 1 条决策待批。",
        "quality": "13 台在库 → 冻结，2 个客户已收货。",
        "governance": "规则从 draft → published。",
        "model": "标注从 5 条扩到全量 793 字段。",
        "ontology": "推出 57 条事实，3 个 CQ 能答。",
        "crm": "1 条线索 → 1 个客户 + 1 个商机。",
        "mes": "停机 40 分钟 → 工单顺延 1 天。",
        "supplier": "评分 20 → 风险 critical。",
        "atp": "需求 20，可承诺 10。",
        "spine": "订单 11,750 → 发票 13,277.50 → 收款 13,277.50。",
    }
    return {
        "delta": deltas.get(key, ""),
        "receipts": [
            {"action": r.action, "ref": r.external_ref, "status": r.status}
            for r in receipts
        ],
        "decisions": [
            {"number": d.number, "action": d.action_key or "", "status": d.status,
             "actor": d.actor or ""}
            for d in decisions
        ],
        "kpis": [{"label": label, "value": value} for label, value in kpis],
        "step": step,
    }
