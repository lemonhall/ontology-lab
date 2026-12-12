"""Demo scenario: contract review with three rules."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "合同体检：三件事，一眼看出来"
SUBTITLE = "条款、义务、权利都变成对象；三条规则分别查冲突、时间线、转让权。"
STEPS = ["开场", "合同进入", "条款结构", "义务时间线", "三条规则", "体检结果", "人批准"]
TOTAL = 6


def _contract(session):
    Contract = MODELS["contract.contract"]
    return session.execute(
        select(Contract).order_by(Contract.created_at)
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    contract = _contract(session)
    refs = repo.RefIndex(session)

    Clause = MODELS["contract.clause"]
    Obligation = MODELS["contract.obligation"]
    Right = MODELS["contract.right"]
    Rule = MODELS["meta.rule"]
    Finding = MODELS["meta.finding"]

    clauses = list(session.execute(
        select(Clause).where(Clause.contract_id == contract.id).order_by(Clause.clause_no)
    ).scalars())
    obligations = list(session.execute(
        select(Obligation).where(Obligation.contract_id == contract.id)
    ).scalars())
    rights = list(session.execute(
        select(Right).where(Right.contract_id == contract.id)
    ).scalars())
    rules = list(session.execute(
        select(Rule).where(Rule.subject == "contract.contract")
    ).scalars())

    review = None
    findings = []
    decision = None
    evidence_by_finding = {}
    if step >= 5:
        review = service.apply_action(
            session, "contract.contract", contract.id, "review", "demo-agent",
        )
        findings = list(session.execute(
            select(Finding).where(
                Finding.object_id == contract.id, Finding.status == "open",
            )
        ).scalars())
        Evidence = MODELS["meta.evidence"]
        for finding in findings:
            evidence_by_finding[finding.id] = list(session.execute(
                select(Evidence).where(Evidence.subject_id == finding.id)
            ).scalars())

    Decision = MODELS["meta.decision"]
    decision = session.execute(
        select(Decision).where(Decision.subject_id == contract.id,
                              Decision.kind == "approve")
        .order_by(Decision.created_at.desc())
    ).scalars().first()
    if step >= 6 and decision is None:
        decision = service.create_object(session, "meta.decision", {
            "subject_type": "contract.contract", "subject_id": contract.id,
            "kind": "approve", "action_key": "contract.review",
            "actor": "agent", "status": "proposed",
            "evidence": ", ".join(f.number for f in findings),
            "note": "Agent 建议：人工复核付款与转让条款后再签",
        }, "agent")

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "contract": repo.view(REGISTRY.get("contract.contract"), contract, refs),
        "clauses": clauses, "obligations": obligations, "rights": rights,
        "rules": rules, "review": review, "findings": findings,
        "evidence_by_finding": evidence_by_finding, "decision": decision,
    }

    if step == 0:
        payload.update(
            title="合同体检：三件事，一眼看出来",
            lead="合同不是 PDF。把条款、义务、权利拆成对象，再用三条规则做体检。",
            note="三类问题：条款自相矛盾、付款早于交付、对方可以悄悄转让。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：合同进入",
            lead=(
                f"{contract.number} · {contract.title}，对方 {contract.counterparty}，"
                f"金额 {contract.amount:,.0f}，状态 {contract.status}。"
            ),
            tool={"name": "get_object", "args": {"entity": "contract.contract"}},
            ontology="Entity: contract.contract",
            note="合同本体不存全文 PDF，存的是结构化条款与义务。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：条款结构",
            lead="保密、知识产权授权、付款、交付、转让——每条都有类型，才能被规则读到。",
            tool={"name": "search_objects", "args": {"entity": "contract.clause"}},
            ontology="Entity: contract.clause（type / text）",
            note="条款冲突不是‘读起来别扭’，而是两个类型同时存在且语义相反。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：义务时间线",
            lead=(
                f"付款义务 {obligations[1].due_date if len(obligations) > 1 else '—'}，"
                f"交付义务 {obligations[0].due_date if obligations else '—'}。付款在交付之前。"
            ),
            tool={"name": "search_objects", "args": {"entity": "contract.obligation"}},
            ontology="Entity: contract.obligation + precondition_id",
            note="义务有履行日、前置义务、状态；时间线是推出来的，不是人肉对表。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：三条规则",
            lead="规则是数据：主体合同 + 条件表达式 + 结论。它们分别对应三类经典风险。",
            tool={"name": "list_actions", "args": {"entity": "contract.contract"}},
            ontology="meta.rule：has_clause / obligation_due / right_allows",
            note="条件能读条款、义务、权利，说明本体把法律关系拆得够细。",
        )
    elif step == 5:
        payload.update(
            title="第 5 步：体检结果",
            lead=(
                f"运行合同体检：{review['result']['created']} 条新风险，"
                f"当前共 {len(findings)} 条。每一条都能回到规则与对象。"
            ),
            tool={"name": "run_action", "args": {"action": "review"}},
            ontology="Action review → meta.finding（可关闭、可追踪）",
            note="下一步：让 Agent 给出建议，由人决定是否采纳。",
        )
    elif step == 6:
        status = decision.status if decision else "proposed"
        payload.update(
            title="第 6 步：人批准",
            lead=(
                f"Agent 提议「复核付款与转让条款」，决策 {decision.number if decision else ''}"
                f" 当前状态 {status}。批准后才留下回执。"
            ),
            tool={"name": "run_action", "args": {"action": "approve"}},
            ontology="meta.decision：规则 + 证据 + 提议人 + 批准人",
            note="决策不是自动执行：Agent 提议，人批准，回执落库。",
        )
    return payload
