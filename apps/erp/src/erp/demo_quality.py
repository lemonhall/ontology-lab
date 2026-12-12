"""Demo scenario: customer complaint traced back through lots, then contained."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "质量客诉：这一批货，是谁的问题？"
SUBTITLE = "客户投诉 → 成品批次 → 生产订单 → 组件批次 → 供应商。追溯完再围堵同批库存。"
STEPS = ["开场", "客诉进入", "追溯链路", "同批影响", "围堵库存", "审计"]
TOTAL = 5


def _ncr(session):
    Ncr = MODELS["qm.ncr"]
    return session.execute(
        select(Ncr).where(Ncr.source == "客户投诉").order_by(Ncr.created_at.desc())
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    ncr = _ncr(session)
    refs = repo.RefIndex(session)
    ncr_view = repo.view(REGISTRY.get("qm.ncr"), ncr, refs)
    customer = session.get(MODELS["mdm.customer"], ncr.customer_id) if ncr.customer_id else None

    trace = None
    contain = None
    if step >= 2:
        trace = service.apply_action(
            session, "qm.ncr", ncr.id, "trace", {}, "demo-agent",
        )["result"]
    if step >= 4:
        contain = service.apply_action(
            session, "qm.ncr", ncr.id, "contain", {}, "demo-agent",
        )["result"]

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "ncr": ncr_view, "customer": customer,
        "trace": trace, "contain": contain, "audit": [],
    }

    if step == 0:
        payload.update(
            title="质量客诉：这一批货，是谁的问题？",
            lead="客户说这批货有问题。要回答三件事：这批货用了什么料、还发给了谁、库存还剩多少。",
            note="演示跑在临时副本上；批次冻结只影响副本。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：客诉进入",
            lead=(
                f"客户 {customer.name if customer else ''} 投诉 {float(ncr.qty):g} 台产品异响。"
                "不合格报告不是一段聊天记录：它挂着批次、发货单、客户，都是本体里的引用。"
            ),
            tool={"name": "get_object", "args": {"entity": "qm.ncr"}},
            ontology="Entity: qm.ncr + lot_id / delivery_id / customer_id",
            note="缺陷描述、处置方式、责任人都是字段；状态机从 draft 到 open。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：追溯链路",
            lead=(
                "从成品批次出发：生产订单 → 领用的组件批次 → 采购收货 → 供应商。"
                "每一段都是库存移动上的 lot_id，不需要另建追溯表。"
            ),
            tool={"name": "run_action", "args": {"action": "trace"}},
            ontology="Function：traceability.trace_lot() → prod.order / inv.move / purchase.receipt",
            note=(
                f"生产订单 {trace['production']['order'] if trace and trace['production'] else '—'}，"
                f"组件批次 {len(trace['components']) if trace else 0} 个。"
            ),
        )
    elif step == 3:
        payload.update(
            title="第 3 步：同批影响",
            lead=(
                f"这一批还剩 {trace['remaining']} 台在库，"
                f"已经发给 {len(trace['deliveries'])} 个客户。围堵之前先要知道范围。"
            ),
            tool={"name": "run_action", "args": {"action": "trace"}},
            ontology="Link：inv.move(lot_id) → sales.delivery → mdm.customer",
            note="同批库存 = 批次维度的移动流水合计。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：围堵库存",
            lead=(
                "执行 Action「contain」：把批次状态改为冻结，并返回同批客户与剩余库存。"
                "冻结后，销售发货按批次分配时会自动跳过它。"
            ),
            tool={"name": "run_action", "args": {"action": "contain"}},
            ontology="Action contain → inv.lot.status = blocked",
            note=(
                f"批次 {contain['lot'] if contain else ''} 已冻结，"
                f"剩余 {contain['remaining'] if contain else ''} 台。"
            ),
        )
    elif step == 5:
        payload["audit"] = repo.audit_trail(session, "qm.ncr", ncr.id, 10)
        payload.update(
            title="第 5 步：审计",
            lead="追溯与围堵都留痕：谁在什么时候、对哪个批次做了什么。",
            tool={"name": "audit_trail", "args": {"entity": "qm.ncr"}},
            ontology="审计 + Action 白名单",
            note="演示结束。真实库里这个批次仍是可用状态。",
        )
    return payload
