"""Production: plan → order → component issue → operation reporting → completion.

The interesting part for the ontology experiment is that a production order
*instantiates* a BOM and a routing. The order is a materialised copy of a
template, and its components are the template's edges reified as records.
"""

from __future__ import annotations

from ..model import (
    Action, ActionParam, B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition,
)

MODULE_KEY = "production"


def register(reg) -> None:
    reg.module("production", "生产", "🏭", "主生产计划、生产订单、报工、完工入库")

    reg.add(Entity(
        key="prod.plan", name="主生产计划", module=MODULE_KEY, table="prod_plan",
        icon="🗓", display="number", numbering="MP",
        fields=(
            S("number", "计划号", max_len=32, readonly=True),
            S("period", "计划期", max_len=10, help="YYYY-MM"),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty_planned", "计划数量", default=0),
            D("due_date", "需求日期"),
            R("warehouse_id", "产出仓库", "mdm.warehouse"),
            E("status", "状态", "plan_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("approved", "已批准", "info"),
            State("executing", "执行中", "warn"), State("done", "已完成", "ok"),
        ),
        initial_state="draft",
        transitions=(
            Transition("approve", "批准计划", "approved", ("draft",), primary=True),
            Transition("execute", "开始执行", "executing", ("approved",)),
            Transition("finish", "完成", "done", ("executing",)),
        ),
    ))

    reg.add(Entity(
        key="prod.order", name="生产订单", module=MODULE_KEY, table="prod_order",
        icon="⚙️", display="number", numbering="MO",
        description="下达时按 BOM 展开组件；完工时扣料、入库、归集实际成本。",
        fields=(
            S("number", "生产订单号", max_len=32, readonly=True),
            R("item_id", "产出物料", "mdm.item", required=True, searchable=True),
            R("bom_id", "BOM", "mdm.bom"),
            R("routing_id", "工艺路线", "mdm.routing"),
            Q("qty_planned", "计划数量", required=True, default=1),
            Q("qty_completed", "完工数量", default=0, readonly=True),
            D("start_date", "开工日期"),
            D("due_date", "完工日期"),
            R("warehouse_id", "产出仓库", "mdm.warehouse", required=True),
            M("standard_cost", "标准成本", default=0, readonly=True),
            M("actual_cost", "实际成本", default=0, readonly=True),
            R("output_lot_id", "产出批次", "inv.lot", readonly=True),
            E("status", "状态", "prod_status", default="draft"),
            T("note", "备注"),
        ),
        constraints=("qty_planned > 0",),
        states=(
            State("draft", "草稿"), State("released", "已下达", "info"),
            State("in_progress", "生产中", "warn"), State("completed", "已完工", "ok"),
            State("closed", "已关闭", "default"), State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("release", "下达（展开 BOM）", "released", ("draft",),
                       handler="production.order_release", primary=True,
                       confirm="下达会按 BOM 生成组件需求，是否继续？"),
            Transition("start", "开始生产", "in_progress", ("released",)),
            Transition("complete", "完工入库", "completed", ("in_progress",),
                       handler="production.order_complete",
                       confirm="完工将扣减组件库存并入库成品，是否继续？"),
            Transition("close", "关闭", "closed", ("completed",)),
            Transition("cancel", "取消", "cancelled", ("draft", "released"), danger=True),
        ),
        actions=(
            Action(
                "delay", "顺延交期", handler="production.order_delay",
                description="把开工日与完工日整体往后推若干天（设备故障、缺料时用）。",
                sources=("released", "in_progress"),
                params=(
                    ActionParam("days", "顺延天数", type="int", required=True, min=1, max=30),
                ),
            ),
        ),
    ))

    reg.add(Entity(
        key="prod.order_component", name="生产组件", module=MODULE_KEY, table="prod_order_component",
        icon="·", display="line_no",
        fields=(
            R("order_id", "生产订单", "prod.order", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "组件物料", "mdm.item", required=True),
            Q("qty_required", "需求量", default=0),
            Q("qty_issued", "已领量", default=0),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="prod.report", name="报工", module=MODULE_KEY, table="prod_report",
        icon="⏱", display="number", numbering="TR",
        fields=(
            S("number", "报工单号", max_len=32, readonly=True),
            R("order_id", "生产订单", "prod.order", required=True),
            I("operation_seq", "工序号", default=10),
            R("work_center_id", "工作中心", "mdm.work_center"),
            D("report_date", "报工日期", required=True),
            Q("qty_good", "合格数量", default=0),
            Q("qty_scrap", "报废数量", default=0),
            M("hours", "工时(小时)", default=0),
            S("operator", "操作工", max_len=40),
            T("note", "备注"),
        ),
    ))
