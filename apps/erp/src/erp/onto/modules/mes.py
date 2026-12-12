"""MES: execution layer on top of production orders.

Production planning lives in `prod`; this module records what actually happens
on the floor: reports, downtime, in-process checks. The dashboard is `/mes`.
"""

from __future__ import annotations

from ..model import B, D, DT, E, Entity, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "mes"


def register(reg) -> None:
    reg.module("mes", "制造执行", "🏭", "报工、停机、过程检验")

    reg.add(Entity(
        key="mes.downtime", name="停机记录", module=MODULE_KEY, table="mes_downtime",
        icon="⏱", display="number", numbering="DT",
        description="设备/工作中心的停机事件；关闭时自动算时长。",
        fields=(
            S("number", "停机号", max_len=32, readonly=True),
            R("equipment_id", "设备", "eam.equipment"),
            R("work_center_id", "工作中心", "mdm.work_center", required=True),
            E("reason", "原因", "downtime_reason", default="breakdown"),
            DT("started_at", "开始时间"),
            DT("ended_at", "结束时间"),
            I("minutes", "停机分钟", default=0),
            E("status", "状态", "downtime_status", default="open"),
            T("note", "备注"),
        ),
        states=(State("open", "进行中", "warn"), State("closed", "已关闭", "ok")),
        initial_state="open",
        transitions=(
            Transition("close", "关闭停机", "closed", ("open",),
                       handler="mes.downtime_close", primary=True),
        ),
    ))

    reg.add(Entity(
        key="mes.check", name="过程检验", module=MODULE_KEY, table="mes_check",
        icon="🔍", display="number", numbering="CHK",
        fields=(
            S("number", "检验号", max_len=32, readonly=True),
            R("report_id", "报工单", "prod.report", required=True),
            E("result", "结果", "mes_check_result", default="pass"),
            Q("defect_qty", "不良数量", default=0),
            S("inspector", "检验员", max_len=40),
            D("checked_at", "检验日期"),
            T("note", "备注"),
        ),
    ))
