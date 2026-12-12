"""Isometric scene storyboards for guided demos (45° enterprise view)."""

from __future__ import annotations

SCENES: dict[str, dict] = {
    "supply": {"icons": ["🏭", "📦", "⚙️", "📄", "👤"],
               "papers": ["缺料事件", "缺料事件", "缺料事件", "缺料事件", "影响清单", "采购订单", "审计结论"],
               "active": [0, 0, 0, 1, 2, 3, 4]},
    "atp": {"icons": ["👤", "💼", "📦", "🗓", "✅"],
            "papers": ["急单", "急单", "库存与产能", "排程建议", "交期承诺"]},
    "supplier": {"icons": ["🏭", "🚚", "🔬", "📊", "🛒"],
                 "papers": ["风险信号", "到货", "质检", "评分", "补单"]},
    "quality": {"icons": ["👤", "🧾", "⚙️", "🏭", "🛠"],
                "papers": ["客诉", "批次", "生产记录", "供应商", "8D 报告"]},
    "crm": {"icons": ["🌱", "🔍", "👤", "💡", "📄"],
            "papers": ["线索", "查重", "客户", "商机", "报价"]},
    "mes": {"icons": ["📋", "⏱", "🛑", "🗓", "🚚"],
            "papers": ["工单", "报工", "停机", "排程", "交付"]},
    "contract": {"icons": ["📜", "📑", "⚖️", "🔎", "🚩"],
                 "papers": ["合同", "条款", "规则", "证据", "结论"]},
    "governance": {"icons": ["🚩", "📎", "📜", "🗂", "🚀"],
                   "papers": ["结论", "证据", "规则", "候选区", "发布"]},
    "model": {"icons": ["🧱", "🏷", "🩸", "🧾", "✅"],
              "papers": ["实体", "标注", "血缘", "版本", "质量"]},
    "ontology": {"icons": ["🗂", "🔗", "🧠", "🩺", "❓"],
                 "papers": ["类目", "关系", "推理", "体检", "CQ"]},
    "purchase": {"icons": ["📝", "🛒", "🚚", "🧾", "💳"],
                 "papers": ["请购", "采购订单", "收货", "发票", "付款"]},
    "finance": {"icons": ["🧾", "📚", "⚖️", "🔒", "📈"],
                "papers": ["发票", "凭证", "试算", "关账", "报表"]},
}

NODES: dict[str, list[str]] = {
    "supply": ["供应商", "库存", "生产", "销售订单", "客户"],
    "atp": ["客户", "销售", "库存/产能", "计划", "承诺"],
    "supplier": ["供应商", "收货", "质检", "评分", "采购"],
    "quality": ["客户", "批次", "生产", "供应商", "8D"],
    "crm": ["线索", "查重", "客户", "商机", "报价"],
    "mes": ["工单", "报工", "停机", "排程", "交付"],
    "contract": ["合同", "条款", "规则", "证据", "结论"],
    "governance": ["结论", "证据", "规则", "候选区", "发布"],
    "model": ["实体", "标注", "血缘", "版本", "质量"],
    "ontology": ["类目", "关系", "推理", "体检", "CQ"],
    "purchase": ["请购", "订单", "收货", "发票", "付款"],
    "finance": ["发票", "凭证", "试算", "关账", "报表"],
}

def scene_for(key: str, step: int) -> dict | None:
    labels = NODES.get(key)
    if labels is None:
        return None
    icons = SCENES[key]["icons"]
    papers = SCENES[key]["papers"]
    nodes = [
        {"id": f"n{i}", "label": label, "icon": icons[i], "x": i, "y": 0}
        for i, label in enumerate(labels)
    ]
    active_map = SCENES[key].get("active", list(range(len(nodes))))
    active_idx = active_map[min(step, len(active_map) - 1)]
    return {
        "nodes": nodes,
        "paper": papers[min(step, len(papers) - 1)],
        "step": step,
        "from": nodes[max(0, min(step - 1, len(nodes) - 1))]["id"],
        "to": nodes[max(0, min(step, len(nodes) - 1))]["id"],
        "active": nodes[active_idx]["id"],
    }
