"""Quality: inspection records and non-conformance.

Kept intentionally thin: the point is that quality attaches to *any* other
document via (ref_type, ref_id), which is the classic ERP polymorphism problem.
"""

from __future__ import annotations

from ..model import (
    Action, ActionParam, B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition,
)

MODULE_KEY = "quality"


def register(reg) -> None:
    reg.module("quality", "质量", "🔬", "检验单、不合格品处理")

    reg.add(Entity(
        key="qm.inspection", name="检验单", module=MODULE_KEY, table="qm_inspection",
        icon="🧪", display="number", numbering="QI",
        fields=(
            S("number", "检验单号", max_len=32, readonly=True),
            E("type", "检验类型", "inspection_type", default="incoming"),
            S("ref_type", "来源类型", max_len=40),
            S("ref_id", "来源单据", max_len=40),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "送检数量", default=0),
            Q("sample_size", "抽样数量", default=0),
            E("status", "结果", "inspection_result", default="pending"),
            S("inspector", "检验员", max_len=40),
            D("inspection_date", "检验日期"),
            M("defect_qty", "不良数量", default=0),
            T("note", "备注"),
        ),
        states=(
            State("pending", "待检", "info"), State("pass", "合格", "ok"),
            State("fail", "不合格", "bad"), State("partial", "让步接收", "warn"),
        ),
        initial_state="pending",
        transitions=(
            Transition("pass", "判定合格", "pass", ("pending",), primary=True),
            Transition("fail", "判定不合格", "fail", ("pending",), danger=True),
            Transition("partial", "让步接收", "partial", ("pending",)),
        ),
    ))

    reg.add(Entity(
        key="qm.ncr", name="不合格品报告", module=MODULE_KEY, table="qm_ncr",
        icon="⚠️", display="number", numbering="NCR",
        fields=(
            S("number", "NCR 编号", max_len=32, readonly=True),
            S("source", "发现环节", max_len=40),
            R("item_id", "物料", "mdm.item", required=True),
            R("lot_id", "涉及批次", "inv.lot"),
            R("customer_id", "客户", "mdm.customer"),
            R("delivery_id", "发货单", "sales.delivery"),
            Q("qty", "不合格数量", default=0),
            S("defect_code", "缺陷代码", max_len=20),
            T("description", "现象描述"),
            E("disposition", "处置方式", "ncr_disposition", default="pending"),
            E("status", "状态", "doc_status", default="draft"),
            D("date", "日期"),
            S("owner", "责任人", max_len=40),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("open", "处理中", "warn"),
            State("closed", "已关闭", "ok"),
        ),
        initial_state="draft",
        transitions=(
            Transition("submit", "提交处理", "open", ("draft",), primary=True),
            Transition("close", "关闭", "closed", ("open",)),
        ),
        actions=(
            Action(
                "trace", "追溯批次链路", handler="quality.ncr_trace",
                description="沿批次追溯：生产订单、组件批次、供应商、同批发货客户。",
            ),
            Action(
                "contain", "围堵同批库存", handler="quality.ncr_contain",
                description="冻结批次，统计同批已发客户与剩余库存。",
                sources=("open",),
            ),
        ),
    ))
