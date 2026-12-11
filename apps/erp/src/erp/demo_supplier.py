"""Demo scenario: scoring a supplier and writing the risk level back."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY
from .supply import supplier_metrics

TITLE = "供应商风险：这家还能不能继续用？"
SUBTITLE = "交付准时率、来料合格率都散在不同单据里；Agent 把它们算成一个评分，写回供应商档案。"
STEPS = ["开场", "供应商档案", "交付记录", "检验记录", "评分与风险", "写回与建议"]
TOTAL = 5


def _supplier(session):
    Supplier = MODELS["mdm.supplier"]
    return session.execute(
        select(Supplier).where(Supplier.code == "S-002")
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    supplier = _supplier(session)
    refs = repo.RefIndex(session)
    supplier_view = repo.view(REGISTRY.get("mdm.supplier"), supplier, refs)
    metrics = supplier_metrics(session, supplier)

    result = None
    if step >= 5:
        result = service.apply_action(
            session, "mdm.supplier", supplier.id, "assess_risk", {}, "demo-agent",
        )

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "supplier": supplier_view, "metrics": metrics,
        "result": result, "audit": [],
    }

    if step == 0:
        payload.update(
            title="供应商风险：这家还能不能继续用？",
            lead="准时率、合格率、价格偏差分散在采购单、收货单、检验单里。Agent 把它们汇总成一个判断。",
            note="演示跑在临时副本上；评分写回只影响副本。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：供应商档案",
            lead=(
                f"{supplier.name}（{supplier.code}）当前评分 {supplier.rating or 0}，"
                f"风险等级 {supplier.risk_level}。评分是动作算出来的，不是人手填的。"
            ),
            tool={"name": "get_object", "args": {"entity": "mdm.supplier"}},
            ontology="Entity: mdm.supplier + Action assess_risk",
            note="档案里还有交货周期、付款条件、联系人——都是本体字段。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：交付记录",
            lead=(
                f"共 {metrics['deliveries']} 次到货，准时 {metrics['on_time']} 次，"
                f"准时率 {metrics['on_time_rate']}%。"
            ),
            tool={"name": "search_objects", "args": {"entity": "purchase.receipt", "filters": {"supplier_id": supplier.id}}},
            ontology="Link：supplier → purchase.order → purchase.receipt",
            note="迟到的判定：收货日期晚于采购订单的预计到货日。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：检验记录",
            lead=(
                f"来料检验 {metrics['passed'] + metrics['failed']} 次，合格 {metrics['passed']}、"
                f"不合格 {metrics['failed']}，合格率 {metrics['quality_rate']}%。"
            ),
            tool={"name": "search_objects", "args": {"entity": "qm.inspection"}},
            ontology="多态引用：inspection(ref_type, ref_id) → 收货单",
            note="这里的多态引用是本体的已知缺口：类型系统看不见这条边。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：评分与风险",
            lead=(
                "评分 = 100 ×（0.6 × 准时率 + 0.4 × 合格率）。"
                f"这家供应商得分 {metrics['rating']}，风险等级 {metrics['risk_level']}。"
            ),
            tool={"name": "supply.supplier_metrics", "args": {}},
            ontology="Function：supplier_metrics()",
            note="评分阈值：≥90 低、≥75 中、≥60 高、其余紧急。",
        )
    elif step == 5:
        payload["audit"] = repo.audit_trail(session, "mdm.supplier", supplier.id, 10)
        payload.update(
            title="第 5 步：写回与建议",
            lead=(
                "执行 Action「assess_risk」，把评分与风险等级写回供应商档案。"
                "采购可以在供应商列表里按风险排序，决定加严检验还是切换。"
            ),
            tool={"name": "run_action", "args": {"action": "assess_risk"}},
            ontology="Action assess_risk → 写入 rating / risk_level",
            note=f"写回结果：评分 {result['result']['rating'] if result else ''}，风险 {result['result']['risk_level'] if result else ''}。",
        )
    return payload
