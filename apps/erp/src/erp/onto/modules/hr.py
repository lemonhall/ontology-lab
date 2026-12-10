"""Human resources: employee register, attendance, payroll.

Shallow on purpose — no social insurance rules, no tax brackets. Just enough
that a payroll run produces a payable, which lands in the ledger like any other
cost.
"""

from __future__ import annotations

from ..model import B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "hr"


def register(reg) -> None:
    reg.module("hr", "人力", "👥", "员工、考勤、工资单")

    reg.add(Entity(
        key="hr.employee", name="员工", module=MODULE_KEY, table="hr_employee",
        icon="🧑‍🏭", display="name",
        fields=(
            S("code", "工号", required=True, unique=True, max_len=20, searchable=True),
            S("name", "姓名", required=True, max_len=40, searchable=True),
            R("department_id", "部门", "org.department"),
            S("position", "岗位", max_len=40),
            D("hire_date", "入职日期"),
            D("leave_date", "离职日期"),
            E("status", "状态", "employee_status", default="active"),
            M("salary", "月薪", default=0),
            S("bank_account", "工资卡号", max_len=40),
            S("phone", "电话", max_len=30),
            S("email", "邮箱", type="email", max_len=80),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="hr.attendance", name="考勤", module=MODULE_KEY, table="hr_attendance",
        icon="🕒",
        label_fields=("employee_id", "date"),
        fields=(
            R("employee_id", "员工", "hr.employee", required=True),
            D("date", "日期", required=True),
            S("check_in", "上班", max_len=8),
            S("check_out", "下班", max_len=8),
            M("hours", "工时", default=8),
            E("type", "类型", "attendance_type", default="work"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="hr.payroll", name="工资单", module=MODULE_KEY, table="hr_payroll",
        icon="💵",
        label_fields=("employee_id", "period"),
        fields=(
            R("employee_id", "员工", "hr.employee", required=True),
            S("period", "期间", required=True, max_len=10, help="YYYY-MM"),
            M("base", "基本工资", default=0),
            M("allowance", "津贴", default=0),
            M("deduction", "扣款", default=0),
            F("net", "实发", "base + allowance - deduction", type="money"),
            E("status", "状态", "payroll_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("confirmed", "已确认", "info"),
            State("paid", "已发放", "ok"),
        ),
        initial_state="draft",
        transitions=(
            Transition("confirm", "确认", "confirmed", ("draft",), primary=True),
            Transition("pay", "发放", "paid", ("confirmed",),
                       handler="hr.payroll_pay"),
        ),
    ))
