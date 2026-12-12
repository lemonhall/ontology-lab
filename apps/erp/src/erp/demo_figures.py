"""Data-bound one-figure summaries for each demo."""

from __future__ import annotations

from sqlalchemy import func, select

from .engine.models import MODELS
from .onto import REGISTRY

LABELS = {
    "atp": [("👤", "客户"), ("📝", "急单"), ("📦", "库存"), ("⚙️", "产能"), ("✅", "承诺")],
    "supplier": [("🏭", "供应商"), ("🚚", "收货"), ("🔬", "质检"), ("📊", "评分"), ("⚠️", "风险")],
    "quality": [("👤", "客诉"), ("🧾", "批次"), ("⚙️", "生产"), ("🏭", "供应商"), ("🛠", "8D")],
    "crm": [("🌱", "线索"), ("🔍", "查重"), ("👤", "客户"), ("💡", "商机"), ("📄", "报价")],
    "mes": [("📋", "工单"), ("⏱", "报工"), ("🛑", "停机"), ("🗓", "排程"), ("🚚", "交付")],
    "contract": [("📜", "合同"), ("📑", "条款"), ("⚖️", "规则"), ("🔎", "证据"), ("🚩", "结论")],
    "governance": [("🚩", "结论"), ("📎", "证据"), ("📜", "规则"), ("🗂", "候选"), ("🚀", "发布")],
    "model": [("🧱", "实体"), ("🏷", "标注"), ("🩸", "血缘"), ("🧾", "版本"), ("✅", "质量")],
    "ontology": [("🗂", "类目"), ("🔗", "关系"), ("🧠", "推理"), ("🩺", "体检"), ("❓", "CQ")],
}


def _count(session, key: str) -> int:
    model = MODELS.get(key)
    if model is None:
        return 0
    return session.execute(select(func.count()).select_from(model)).scalar_one()


def figure_for(session, key: str, step: int) -> dict | None:
    labels = LABELS.get(key)
    if labels is None:
        return None

    if key == "atp":
        values = [("急单", _count(session, "sales.order")),
                  ("订单", _count(session, "sales.order_line")),
                  ("物料", _count(session, "mdm.item")),
                  ("工作中心", _count(session, "mdm.work_center")),
                  ("承诺", "可评估")]
        caption = "可用量、产能、承诺日，一条链算到底。"
    elif key == "supplier":
        values = [("供应商", _count(session, "mdm.supplier")),
                  ("收货", _count(session, "purchase.receipt")),
                  ("检验", _count(session, "quality.inspection")),
                  ("评分", "准时/合格"),
                  ("风险", _count(session, "scm.disruption"))]
        caption = "评分不是拍脑袋：准时率、合格率、断供事件都算进去。"
    elif key == "quality":
        values = [("工单", _count(session, "crm.ticket")),
                  ("批次", _count(session, "inv.lot")),
                  ("生产", _count(session, "production.order")),
                  ("供应商", _count(session, "mdm.supplier")),
                  ("结论", "可追溯")]
        caption = "从客诉批次反查到生产订单、组件批次、供应商。"
    elif key == "crm":
        values = [("线索", _count(session, "crm.lead")),
                  ("查重", "同名/同址"),
                  ("客户", _count(session, "mdm.customer")),
                  ("商机", _count(session, "crm.opportunity")),
                  ("转化", "写回")]
        caption = "线索不是直接变客户：先查重，再建客户和商机。"
    elif key == "mes":
        values = [("工单", _count(session, "production.order")),
                  ("报工", _count(session, "mes.report")),
                  ("停机", _count(session, "mes.downtime")),
                  ("顺延", "回写排程"),
                  ("交付", "受影响")]
        caption = "停机不是一条记录：它顺延工单，再传到交付。"
    elif key == "contract":
        values = [("合同", _count(session, "contract.contract")),
                  ("条款", _count(session, "contract.clause")),
                  ("规则", _count(session, "meta.rule")),
                  ("证据", _count(session, "meta.evidence")),
                  ("结论", _count(session, "meta.finding"))]
        caption = "每条风险结论都能指回条款原文。"
    elif key == "governance":
        values = [("结论", _count(session, "meta.finding")),
                  ("证据", _count(session, "meta.evidence")),
                  ("规则", _count(session, "meta.rule")),
                  ("候选", "draft"),
                  ("发布", "published")]
        caption = "草稿不能跑，发布才生效，旧结论自动失效。"
    elif key == "model":
        values = [("实体", len(REGISTRY.entities)),
                  ("标注", _count(session, "meta.annotation")),
                  ("血缘", _count(session, "meta.lineage")),
                  ("版本", _count(session, "meta.model_release")),
                  ("质量", _count(session, "meta.quality_rule"))]
        caption = "字段有标注、有来路、有版本、有体检。"
    else:  # ontology
        values = [("类目", len(REGISTRY.entities)),
                  ("关系", sum(1 for e in REGISTRY.entities.values()
                              for f in e.fields if f.type == "ref")),
                  ("推理", _count(session, "meta.inference")),
                  ("体检", "自动"),
                  ("CQ", _count(session, "meta.competency_question"))]
        caption = "类目、关系、推理、体检、胜任力问题，五件事一张图。"

    nodes = [
        {"icon": icon, "label": label, "value": str(value),
         "hot": i == min(step, len(labels) - 1)}
        for i, ((icon, label), (sub, value)) in enumerate(zip(labels, values))
    ]
    rows = []
    try:
        if key == "atp":
            Order = MODELS["sales.order"]
            for o in session.execute(select(Order).limit(3)).scalars():
                rows.append([o.number, str(getattr(o, "total_amount", "")), str(getattr(o, "status", ""))])
        elif key == "supplier":
            Sup = MODELS["mdm.supplier"]
            for s in session.execute(select(Sup).limit(4)).scalars():
                rows.append([s.name, str(getattr(s, "on_time_rate", "—")), str(getattr(s, "quality_rate", "—"))])
        elif key == "crm":
            Lead = MODELS["crm.lead"]
            for l in session.execute(select(Lead).limit(4)).scalars():
                rows.append([l.company or l.name or l.id[:6], str(l.status)])
        elif key == "mes":
            D = MODELS["mes.downtime"]
            WC = MODELS.get("mdm.work_center")
            for d in session.execute(select(D).limit(4)).scalars():
                wc = session.get(WC, d.work_center_id) if WC and d.work_center_id else None
                rows.append([wc.code if wc else "—", str(getattr(d, "minutes", "—")), str(d.status)])
        elif key == "governance":
            R = MODELS["meta.rule"]
            for r in session.execute(select(R).limit(4)).scalars():
                rows.append([r.name, r.status or "draft", f"v{r.version or 1}"])
        elif key == "model":
            A = MODELS["meta.annotation"]
            for a in session.execute(select(A).limit(4)).scalars():
                rows.append([f"{a.entity_key}.{a.field_name}", a.alias or "—", a.standard_code or "—"])
        elif key == "ontology":
            C = MODELS["meta.competency_question"]
            for c in session.execute(select(C).limit(4)).scalars():
                rows.append([c.code, c.question[:28], c.status])
    except Exception:
        rows = []
    return {"nodes": nodes, "caption": caption, "rows": rows}
