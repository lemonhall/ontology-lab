"""Demo scenario: promising a delivery date for a rush inquiry."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY
from .supply import available_to_promise, material_shortages, production_days

TITLE = "急单承诺：这 20 台，两周内能交吗？"
SUBTITLE = "客户询单进来，Agent 先算可用量，再拆 BOM 查物料、查产能，最后写回承诺交期。"
STEPS = ["开场", "询单进入", "算可用量", "拆物料与产能", "写回承诺交期", "审计"]
TOTAL = 5


def _quote(session):
    Quotation = MODELS["sales.quotation"]
    return session.execute(
        select(Quotation).order_by(Quotation.created_at.desc())
    ).scalars().first()


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    quote = _quote(session)
    refs = repo.RefIndex(session)
    quote_view = repo.view(REGISTRY.get("sales.quotation"), quote, refs)

    Line = MODELS["sales.quotation_line"]
    line = session.execute(
        select(Line).where(Line.quotation_id == quote.id)
    ).scalars().first()
    item = session.get(MODELS["mdm.item"], line.item_id) if line else None

    qty = _dec(line.qty) if line else Decimal("0")
    atp = available_to_promise(session, item.id) if item else {
        "on_hand": Decimal("0"), "in_production": Decimal("0"),
        "committed": Decimal("0"), "atp": Decimal("0"),
    }
    gap = max(Decimal("0"), qty - max(Decimal("0"), atp["atp"]))
    materials = material_shortages(session, item, gap) if (item and gap > 0) else []
    capacity = production_days(session, item, gap) if (item and gap > 0) else {
        "days": 0, "centers": [], "minutes": Decimal("0"),
    }
    lead_days = capacity["days"] + (2 if gap > 0 else 0)

    result = None
    if step >= 4:
        result = service.apply_action(
            session, "sales.quotation", quote.id, "promise", {}, "demo-agent",
        )

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "quote": quote_view, "item": item, "line": line,
        "qty": qty, "atp": atp, "gap": gap,
        "materials": materials, "capacity": capacity, "lead_days": lead_days,
        "result": result, "audit": [],
    }

    if step == 0:
        payload.update(
            title="急单承诺：这 20 台，两周内能交吗？",
            lead="客户询单进入系统，Agent 要在承诺之前回答：能不能交、什么时候交、缺什么。",
            note="所有写入只发生在临时副本里，不会影响真实单据。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：询单进入",
            lead=(
                f"客户要 {qty:,.0f} 台 {item.name if item else ''}，要求 {quote.requested_date} 前到货。"
                "这是一张正式报价单，不是聊天记录——数量和日期都有类型。"
            ),
            tool={"name": "get_object", "args": {"entity": "sales.quotation"}},
            ontology="Entity: sales.quotation（含 requested_date / promised_date）",
            note="承诺交期是只读字段：只能由动作写入，不能手改。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：算可用量（ATP）",
            lead=(
                "可用量 = 现有库存 + 在制 − 已承诺。"
                f"现有 {atp['on_hand']:,.0f}、在制 {atp['in_production']:,.0f}、"
                f"已承诺 {atp['committed']:,.0f}，所以可承诺 {atp['atp']:,.0f}。"
            ),
            tool={"name": "inventory_position", "args": {"item": item.code if item else ""}},
            ontology="Function：supply.available_to_promise()",
            note=f"需求 {qty:,.0f}，缺口 {gap:,.0f}。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：拆物料、查产能",
            lead=(
                "缺口部分要回答两个问题：物料齐不齐、产能够不够。"
                "物料沿 BOM 展开，产能按工艺路线累加到工作中心。"
            ),
            tool={"name": "material_shortages + production_days", "args": {"qty": str(gap)}},
            ontology="Function：BOM 展开 + 工作中心日产能",
            note=(
                f"物料缺口 {len(materials)} 项；产能瓶颈 {capacity['days']} 天；"
                f"建议提前期 {lead_days} 天。"
            ),
        )
    elif step == 4:
        payload.update(
            title="第 4 步：写回承诺交期",
            lead=(
                "执行 Action「promise」：把算出来的日期写回报价单的 promised_date，"
                "并返回每一行拆解。"
            ),
            tool={"name": "run_action", "args": {"action": "promise"}},
            ontology="Action promise → 写入 sales.quotation.promised_date",
            note=f"承诺交期：{result['result']['promised_date'] if result else ''}（客户要求 {quote.requested_date}）",
        )
    elif step == 5:
        payload["audit"] = repo.audit_trail(session, "sales.quotation", quote.id, 10)
        payload.update(
            title="第 5 步：审计",
            lead="报价单上留下一条 action:promise 审计：谁算的、算出了什么日期。",
            tool={"name": "audit_trail", "args": {"entity": "sales.quotation"}},
            ontology="审计 + Action 参数化",
            note="演示结束。真实库不变。",
        )
    return payload
