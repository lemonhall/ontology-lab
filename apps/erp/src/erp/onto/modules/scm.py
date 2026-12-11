"""Supply chain events: a supplier reports a shortage, the system traces the blast radius.

This is the smallest honest version of the Palantir-style demo: one event, then
a deterministic ripple through stock, in-transit purchase orders, production
demand and sales commitments, then a mitigation action that writes a purchase
order back into the system.
"""

from __future__ import annotations

from ..model import (
    Action, ActionParam, D, E, Entity, I, M, Q, R, S, T, State, Transition,
)

MODULE_KEY = "scm"


def register(reg) -> None:
    reg.module("scm", "供应链事件", "⚠", "供应商断供、影响评估、缓解动作")

    reg.add(Entity(
        key="scm.disruption", name="断供事件", module=MODULE_KEY, table="scm_disruption",
        icon="🚨", display="number", numbering="SD",
        description="供应商上报某物料无法按时交付。评估动作会沿 BOM、生产、销售逐层算影响。",
        fields=(
            S("number", "事件号", max_len=32, readonly=True),
            R("supplier_id", "供应商", "mdm.supplier", required=True),
            R("item_id", "受影响物料", "mdm.item", required=True),
            Q("qty_short", "短缺数量", required=True, default=0),
            D("expected_date", "原承诺到货日"),
            I("delay_days", "预计延迟(天)", default=0),
            E("severity", "严重程度", "severity", default="high"),
            T("reason", "供应商说明"),
            E("status", "状态", "disruption_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("open", "已上报", "warn"),
            State("assessed", "已评估", "info"), State("mitigated", "已缓解", "ok"),
            State("closed", "已关闭", "default"),
        ),
        initial_state="draft",
        transitions=(
            Transition("submit", "上报事件", "open", ("draft",), primary=True),
            Transition("assess", "评估影响", "assessed", ("open",),
                       handler="scm.assess",
                       confirm="评估会重写影响明细，是否继续？"),
            Transition("mitigate", "标记已缓解", "mitigated", ("assessed",)),
            Transition("close", "关闭", "closed", ("mitigated", "open")),
        ),
        actions=(
            Action(
                "reassess", "重新评估", handler="scm.reassess",
                description="清空并重算影响明细，不改变状态。",
                sources=("open", "assessed", "mitigated"),
            ),
            Action(
                "expedite", "向替代供应商补单", handler="scm.expedite",
                description="为短缺物料创建一张草稿采购订单（不自动下单）。",
                sources=("open", "assessed", "mitigated"),
                params=(
                    ActionParam("supplier_code", "替代供应商编码", type="str", required=True,
                                help="如 S-004；可用 inventory_position 查看候选"),
                    ActionParam("qty", "补单数量", type="qty", required=False,
                                help="留空则按短缺数量"),
                    ActionParam("price", "单价", type="money", required=False,
                                help="留空则按物料标准成本"),
                ),
            ),
        ),
    ))

    reg.add(Entity(
        key="scm.impact", name="影响明细", module=MODULE_KEY, table="scm_impact",
        icon="·", display="label",
        fields=(
            R("disruption_id", "断供事件", "scm.disruption", required=True, inline=True),
            E("kind", "类型", "impact_kind", required=True),
            S("ref_type", "来源单据类型", max_len=40),
            S("ref_id", "来源单据", max_len=40),
            S("label", "单据/对象", max_len=80),
            Q("qty", "数量", default=0),
            D("due_date", "需求日期"),
            T("note", "说明"),
        ),
    ))
