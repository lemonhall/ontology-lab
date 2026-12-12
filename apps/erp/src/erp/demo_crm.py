"""Demo scenario: lead conversion and pipeline progression."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "从一条线索到商机：CRM 不是通讯录"
SUBTITLE = "线索转化会创建客户与商机；阶段推进按顺序走，每一步都有赢率和审计。"
STEPS = ["开场", "线索进入", "查重", "转化为客户", "推进阶段", "赢单与审计"]
TOTAL = 5


def _lead(session):
    Lead = MODELS["crm.lead"]
    return session.execute(
        select(Lead).where(Lead.status == "qualified").order_by(Lead.created_at)
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    lead = _lead(session)
    refs = repo.RefIndex(session)
    lead_view = repo.view(REGISTRY.get("crm.lead"), lead, refs)

    Customer = MODELS["mdm.customer"]
    existing = session.execute(
        select(Customer).where(Customer.name == lead.name)
    ).scalars().first()

    convert = None
    opportunity = None
    audit = []
    if step >= 3:
        convert = service.apply_action(
            session, "crm.lead", lead.id, "convert", {}, "demo-agent",
        )["result"]
        opportunity = session.get(
            MODELS["crm.opportunity"], lead.converted_opportunity_id
        )

    if step >= 4 and opportunity is not None:
        for event in ("qualify", "propose", "negotiate"):
            service.apply_transition(
                session, "crm.opportunity", opportunity.id, event, "demo-agent",
            )

    if step >= 5 and opportunity is not None:
        service.apply_transition(
            session, "crm.opportunity", opportunity.id, "win", "demo-agent",
        )
        audit = repo.audit_trail(session, "crm.lead", lead.id, 10)

    opp_view = repo.view(REGISTRY.get("crm.opportunity"), opportunity, refs) if opportunity else None

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "lead_obj": lead_view, "existing": existing,
        "convert": convert, "opportunity": opp_view, "audit": audit,
    }

    if step == 0:
        payload.update(
            title="从一条线索到商机：CRM 不是通讯录",
            lead="线索不是一张名片。它有来源、评级、金额、负责人；转化时要在 ERP 里建客户、建商机。",
            note="演示跑在临时副本上；转化出来的客户只存在于副本。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：线索进入",
            lead=(
                f"{lead.name}，来源展会，预估 {lead.estimated_value:,.0f} 元，评级 {lead.rating}。"
                "状态是「已确认」——可以转化了。"
            ),
            tool={"name": "get_object", "args": {"entity": "crm.lead"}},
            ontology="Entity: crm.lead（来源/评级/预估金额）",
            note="线索属于 CRM 模块，但客户档案属于 ERP 主数据；这就是同一条链。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：转化前查重",
            lead=(
                "转化动作会按公司名查一遍客户档案。"
                + (f"已存在客户 {existing.code}，直接挂上去。" if existing else "没有同名客户，需要新建。")
            ),
            tool={"name": "search_objects", "args": {"entity": "mdm.customer", "query": lead.name}},
            ontology="Function：mdm.customer 按名称查重",
            note="如果不查重，同一个客户会在系统里出现两次——CRM 项目最常见的脏数据。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：转化为客户",
            lead=(
                f"执行 Action「convert」：客户{'新建' if convert and convert['customer_created'] else '复用'}，"
                f"商机 {convert['opportunity'] if convert else ''} 创建为「初步接触」，赢率 10%。"
            ),
            tool={"name": "run_action", "args": {"action": "convert"}},
            ontology="Action convert → mdm.customer + crm.opportunity（跨模块写）",
            note="这一步同时写两个模块：客户进主数据，商机进 CRM。",
        )
    elif step == 4 and opportunity is not None:
        payload.update(
            title="第 4 步：推进阶段",
            lead=(
                "商机按「初步接触 → 需求确认 → 方案报价 → 商务谈判」逐级推进，"
                "每步由状态机校验，赢率随之变化。"
            ),
            tool={"name": "run_action", "args": {"action": "qualify / propose / negotiate"}},
            ontology="Transition 链：prospecting → qualification → proposal → negotiation",
            note=f"当前阶段 {opportunity.status}，赢率 {opportunity.probability}%。",
        )
    elif step == 5 and opportunity is not None:
        payload.update(
            title="第 5 步：赢单与审计",
            lead=(
                "执行「win」：阶段变「赢单」，赢率 100%。线索与商机都留下审计："
                "谁转化、谁推进、谁赢单。"
            ),
            tool={"name": "run_action", "args": {"action": "win"}},
            ontology="Transition win → crm.opportunity.status = won",
            note=f"商机 {opportunity.number} 金额 {opportunity.amount:,.0f}。演示结束，真实库不变。",
        )
    return payload
