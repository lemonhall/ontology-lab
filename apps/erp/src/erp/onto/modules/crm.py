"""CRM: leads, contacts, opportunities, activities, service tickets.

Deliberately close to the ERP side: an opportunity is only useful if it can
become a quotation, and a service ticket is only useful if it can see the
customer's orders. So this module shares `mdm.customer` and `sales.*` rather
than living in a separate system.
"""

from __future__ import annotations

from ..model import (
    Action, ActionParam, B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition,
)

MODULE_KEY = "crm"


def register(reg) -> None:
    reg.module("crm", "客户关系", "🤝", "线索、联系人、商机、活动、服务工单")

    reg.add(Entity(
        key="crm.lead", name="线索", module=MODULE_KEY, table="crm_lead",
        icon="🌱", display="name", numbering="LD",
        description="尚未成为客户的机会。转化动作会创建客户与商机。",
        fields=(
            S("number", "线索号", max_len=32, readonly=True),
            S("name", "公司/线索名", required=True, max_len=80, searchable=True),
            S("contact_name", "联系人", max_len=40),
            S("phone", "电话", max_len=30),
            S("email", "邮箱", type="email", max_len=80),
            E("source", "来源", "lead_source", default="website"),
            S("industry", "行业", max_len=40),
            S("region", "区域", max_len=40),
            M("estimated_value", "预估金额", default=0),
            E("rating", "评级", "lead_rating", default="warm"),
            E("status", "状态", "lead_status", default="new"),
            S("owner", "负责人", max_len=40),
            R("converted_customer_id", "转化客户", "mdm.customer", readonly=True),
            R("converted_opportunity_id", "转化商机", "crm.opportunity", readonly=True),
            T("note", "备注"),
        ),
        states=(
            State("new", "新线索"), State("contacted", "已联系", "info"),
            State("qualified", "已确认", "warn"), State("converted", "已转化", "ok"),
            State("lost", "已放弃", "bad"),
        ),
        initial_state="new",
        transitions=(
            Transition("contact", "标记已联系", "contacted", ("new",), primary=True),
            Transition("qualify", "确认资质", "qualified", ("contacted",)),
            Transition("convert", "转化为客户", "converted", ("qualified",),
                       handler="crm.lead_convert", primary=True,
                       confirm="转化会创建客户档案与商机，是否继续？"),
            Transition("lose", "放弃", "lost", ("new", "contacted", "qualified"), danger=True),
        ),
    ))

    reg.add(Entity(
        key="crm.contact", name="联系人", module=MODULE_KEY, table="crm_contact",
        icon="👤", display="name",
        fields=(
            R("customer_id", "客户", "mdm.customer", required=True),
            S("name", "姓名", required=True, max_len=40, searchable=True),
            S("title", "职务", max_len=40),
            S("phone", "电话", max_len=30),
            S("email", "邮箱", type="email", max_len=80),
            B("is_primary", "主要联系人", default=False),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="crm.opportunity", name="商机", module=MODULE_KEY, table="crm_opportunity",
        icon="🎯", display="name", numbering="OP",
        description="有金额、有阶段、有赢率的销售机会；阶段推进按顺序走。",
        fields=(
            S("number", "商机号", max_len=32, readonly=True),
            S("name", "商机名称", required=True, max_len=100, searchable=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            R("lead_id", "来源线索", "crm.lead"),
            M("amount", "金额", default=0),
            I("probability", "赢率(%)", default=10),
            D("expected_close_date", "预计成交日"),
            E("status", "阶段", "opportunity_stage", default="prospecting"),
            S("owner", "负责人", max_len=40),
            T("lost_reason", "输单原因"),
            T("note", "备注"),
        ),
        states=(
            State("prospecting", "初步接触", "info"), State("qualification", "需求确认", "info"),
            State("proposal", "方案报价", "warn"), State("negotiation", "商务谈判", "warn"),
            State("won", "赢单", "ok"), State("lost", "输单", "bad"),
        ),
        initial_state="prospecting",
        transitions=(
            Transition("qualify", "进入需求确认", "qualification", ("prospecting",),
                       handler="crm.opportunity_qualify"),
            Transition("propose", "提交方案", "proposal", ("qualification",),
                       handler="crm.opportunity_propose"),
            Transition("negotiate", "进入谈判", "negotiation", ("proposal",),
                       handler="crm.opportunity_negotiate"),
            Transition("win", "赢单", "won", ("negotiation", "proposal"),
                       handler="crm.opportunity_win", primary=True),
            Transition("lose", "输单", "lost", ("prospecting", "qualification", "proposal", "negotiation"),
                       danger=True),
        ),
    ))

    reg.add(Entity(
        key="crm.activity", name="活动", module=MODULE_KEY, table="crm_activity",
        icon="📞", display="subject",
        fields=(
            E("type", "类型", "activity_type", default="call"),
            S("subject", "主题", required=True, max_len=100, searchable=True),
            R("customer_id", "客户", "mdm.customer"),
            R("lead_id", "线索", "crm.lead"),
            R("opportunity_id", "商机", "crm.opportunity"),
            D("due_date", "计划日期"),
            B("done", "已完成", default=False),
            S("owner", "负责人", max_len=40),
            T("note", "备注"),
        ),
        actions=(
            Action("complete", "标记完成", handler="crm.activity_complete",
                   description="把活动标记为已完成，并记录完成时间。"),
        ),
    ))

    reg.add(Entity(
        key="crm.ticket", name="服务工单", module=MODULE_KEY, table="crm_ticket",
        icon="🎫", display="subject", numbering="TK",
        description="客户报修/咨询工单；能关联到客户与订单，处理过程留痕。",
        fields=(
            S("number", "工单号", max_len=32, readonly=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            S("subject", "主题", required=True, max_len=100, searchable=True),
            T("description", "问题描述"),
            E("severity", "严重度", "ticket_severity", default="normal"),
            E("status", "状态", "ticket_status", default="new"),
            S("owner", "处理人", max_len=40),
            D("opened_at", "受理日期"),
            D("sla_due", "承诺解决日"),
            D("resolved_at", "解决日期", readonly=True),
            T("resolution", "解决方案"),
        ),
        states=(
            State("new", "待处理", "warn"), State("in_progress", "处理中", "info"),
            State("resolved", "已解决", "ok"), State("closed", "已关闭", "default"),
        ),
        initial_state="new",
        transitions=(
            Transition("start", "开始处理", "in_progress", ("new",), primary=True),
            Transition("resolve", "解决", "resolved", ("in_progress",),
                       handler="crm.ticket_resolve"),
            Transition("close", "关闭", "closed", ("resolved",)),
        ),
        actions=(
            Action("triage", "分诊建议", handler="crm.ticket_triage",
                   description="按关键词、客户等级、历史工单和 SLA 给出严重度与处理人建议。"),
            Action("apply_triage", "采纳分诊", handler="crm.ticket_apply_triage",
                   description="把分诊建议写回工单的严重度与处理人；只升不降。",
                   sources=("new", "in_progress")),
        ),
    ))
