"""Contract ontology: contracts, clauses, obligations, rights.

The point is not document management. It is to make legal structure queryable:
which clauses exist, who owes what by when, who may transfer, and which of the
three classic risks the contract has.
"""

from __future__ import annotations

from ..model import Action, B, D, E, Entity, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "contract"


def register(reg) -> None:
    reg.module("contract", "合同", "📄", "合同、条款、义务、权利")

    reg.add(Entity(
        key="contract.contract", name="合同", module=MODULE_KEY, table="contract_contract",
        icon="📄", display="title", numbering="CT",
        fields=(
            S("number", "合同编号", max_len=32, readonly=True),
            S("title", "合同名称", required=True, max_len=120, searchable=True),
            S("counterparty", "对方", max_len=80),
            E("direction", "方向", "contract_direction", default="sales"),
            E("status", "状态", "contract_status", default="draft"),
            D("signed_date", "签署日期"),
            D("effective_date", "生效日期"),
            D("expiry_date", "到期日期"),
            M("amount", "金额", default=0),
            S("owner", "负责人", max_len=40),
            T("note", "备注"),
        ),
        actions=(
            Action("review", "合同体检", handler="contract.review",
                   description="运行三条合同规则：条款冲突、义务时间线、转让权。"),
        ),
    ))

    reg.add(Entity(
        key="contract.clause", name="条款", module=MODULE_KEY, table="contract_clause",
        icon="📑", display="clause_no",
        fields=(
            R("contract_id", "合同", "contract.contract", required=True),
            I("clause_no", "条款号", default=1),
            E("type", "类型", "clause_type", default="other"),
            T("text", "条款原文"),
            E("risk", "风险", "ticket_severity", default="normal"),
        ),
    ))

    reg.add(Entity(
        key="contract.obligation", name="义务", module=MODULE_KEY, table="contract_obligation",
        icon="✅", display="kind",
        fields=(
            R("contract_id", "合同", "contract.contract", required=True),
            E("party", "义务方", "obligation_party", default="us"),
            E("kind", "类型", "obligation_kind", default="payment"),
            D("due_date", "履行日期"),
            R("precondition_id", "前置义务", "contract.obligation"),
            E("status", "状态", "obligation_status", default="pending"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="contract.right", name="权利", module=MODULE_KEY, table="contract_right",
        icon="⚖", display="kind",
        fields=(
            R("contract_id", "合同", "contract.contract", required=True),
            E("party", "享有方", "obligation_party", default="them"),
            E("kind", "类型", "right_kind", default="transfer"),
            B("allowed", "允许", default=False),
            B("requires_notice", "需通知", default=True),
            T("note", "备注"),
        ),
    ))
