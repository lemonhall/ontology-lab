"""Equipment maintenance: asset register plus work orders."""

from __future__ import annotations

from ..model import B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "maintenance"


def register(reg) -> None:
    reg.module("maintenance", "设备维护", "🔧", "设备台账、保养与维修工单")

    reg.add(Entity(
        key="eam.equipment", name="设备", module=MODULE_KEY, table="eam_equipment",
        icon="🛠", display="name",
        fields=(
            S("code", "设备编号", required=True, unique=True, max_len=20, searchable=True),
            S("name", "设备名称", required=True, max_len=80, searchable=True),
            S("model", "型号", max_len=60),
            R("work_center_id", "所属工作中心", "mdm.work_center"),
            S("location", "安装位置", max_len=60),
            D("purchase_date", "购置日期"),
            E("status", "状态", "equipment_status", default="running"),
            D("last_maintenance", "上次保养"),
            D("next_maintenance", "下次保养"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="eam.work_order", name="维修工单", module=MODULE_KEY, table="eam_work_order",
        icon="🧰", display="number", numbering="MW",
        fields=(
            S("number", "工单号", max_len=32, readonly=True),
            R("equipment_id", "设备", "eam.equipment", required=True),
            E("type", "类型", "wo_type", default="preventive"),
            E("priority", "优先级", "priority", default="normal"),
            E("status", "状态", "wo_status", default="draft"),
            D("planned_date", "计划日期"),
            D("completed_date", "完成日期"),
            T("description", "工作内容"),
            M("cost", "费用", default=0),
            S("technician", "维修人员", max_len=40),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("planned", "已计划", "info"),
            State("in_progress", "执行中", "warn"), State("done", "已完成", "ok"),
            State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("plan", "排程", "planned", ("draft",)),
            Transition("start", "开工", "in_progress", ("planned",), primary=True),
            Transition("finish", "完成", "done", ("in_progress",),
                       handler="maintenance.work_order_done"),
            Transition("cancel", "取消", "cancelled", ("draft", "planned"), danger=True),
        ),
    ))
