"""Cross-cutting workflow: a generic approval record.

Real ERPs have a workflow engine. This one has one table, because the point of
the lab is the model, not the engine. Any document can be pointed at by
(doc_type, doc_id) and run through pending → approved/rejected.
"""

from __future__ import annotations

from ..model import B, D, DT, E, Entity, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "workflow"


def register(reg) -> None:
    reg.module("workflow", "审批流", "✅", "通用审批单：可挂到任意单据上")

    reg.add(Entity(
        key="wf.approval", name="审批单", module=MODULE_KEY, table="wf_approval",
        icon="🖊", display="number", numbering="AP",
        fields=(
            S("number", "审批单号", max_len=32, readonly=True),
            S("doc_type", "单据类型", max_len=40),
            S("doc_id", "单据 ID", max_len=32),
            S("title", "事由", max_len=120),
            S("requester", "申请人", max_len=40),
            S("approver", "审批人", max_len=40),
            E("status", "状态", "approval_status", default="pending"),
            T("comment", "审批意见"),
            DT("requested_at", "申请时间"),
            DT("decided_at", "审批时间"),
            T("note", "备注"),
        ),
        states=(
            State("pending", "待审批", "info"), State("approved", "已通过", "ok"),
            State("rejected", "已驳回", "bad"), State("withdrawn", "已撤回", "default"),
        ),
        initial_state="pending",
        transitions=(
            Transition("approve", "通过", "approved", ("pending",),
                       handler="workflow.approve", primary=True),
            Transition("reject", "驳回", "rejected", ("pending",),
                       handler="workflow.reject", danger=True),
            Transition("withdraw", "撤回", "withdrawn", ("pending",)),
        ),
    ))
