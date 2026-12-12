"""Demo: evidence, as-of, owners and the candidate zone."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .engine.repo import OperationError
from .onto import REGISTRY

TITLE = "知识治理：证据、时间、Owner 与候选区"
SUBTITLE = "一条结论凭什么、当时是什么规则、谁负责、草稿能不能直接跑。"
STEPS = ["开场", "证据链", "按日期看", "谁负责", "候选区", "发布并运行"]
TOTAL = 5


def _draft_rule(session):
    Rule = MODELS["meta.rule"]
    return session.execute(
        select(Rule).where(Rule.name.like("合同：草稿%"))
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    Contract = MODELS["contract.contract"]
    Finding = MODELS["meta.finding"]
    Evidence = MODELS["meta.evidence"]
    Rule = MODELS["meta.rule"]
    User = MODELS["auth.user"]

    contract = session.execute(select(Contract)).scalars().first()
    finding = session.execute(
        select(Finding).where(Finding.object_id == contract.id).order_by(Finding.number)
    ).scalars().first() if contract else None
    evidence = list(session.execute(
        select(Evidence).where(Evidence.subject_id == finding.id)
    ).scalars()) if finding else []
    draft = _draft_rule(session)
    users = {u.id: u.display_name for u in session.execute(select(User)).scalars()}

    today = date.today()
    future = today + timedelta(days=400)
    active_today = [
        c for c in session.execute(select(Contract)).scalars()
        if (not c.effective_date or c.effective_date <= today)
        and (not c.expiry_date or c.expiry_date >= today)
    ]
    active_future = [
        c for c in session.execute(select(Contract)).scalars()
        if (not c.effective_date or c.effective_date <= future)
        and (not c.expiry_date or c.expiry_date >= future)
    ]

    run_error = None
    run_result = None
    publish_result = None
    if step >= 4:
        try:
            run_result = service.apply_action(
                session, "meta.rule", draft.id, "run", {}, "admin",
            )
        except OperationError as exc:
            run_error = str(exc)
    if step >= 5:
        if draft.status == "draft":
            publish_result = service.apply_action(
                session, "meta.rule", draft.id, "publish", {}, "admin",
            )
        run_result = service.apply_action(
            session, "meta.rule", draft.id, "run", {}, "admin",
        )

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "contract": contract, "finding": finding, "evidence": evidence,
        "draft": draft, "users": users, "run_error": run_error,
        "run_result": run_result, "publish_result": publish_result,
        "active_today": active_today, "active_future": active_future,
        "today": today.isoformat(), "future": future.isoformat(),
    }

    if step == 0:
        payload.update(
            title="知识治理：证据、时间、Owner 与候选区",
            lead="这四样不是功能，是让结论能被相信、被复现、被负责的四个约束。",
            note="每一步都对应白皮书里的一个原则；页面上的说明就是文档。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：证据链",
            lead="结论不能只说“规则算的”，要说清楚是哪一条、哪一句。",
            tool={"name": "get_object", "args": {"entity": "meta.finding"}},
            ontology="meta.evidence：subject → source + locator + excerpt",
            note=f"这条结论挂了 {len(evidence)} 条证据。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：按日期看（as-of）",
            lead=(
                f"今天（{today}）有效的合同 {len(active_today)} 份；"
                f"站在 {future} 看，有效的是 {len(active_future)} 份。"
            ),
            tool={"name": "search_objects", "args": {"entity": "contract.contract"}},
            ontology="effective_date / expiry_date：合同的有效区间",
            note="没有 as-of，就会拿今天的合同清单去解释去年的事。",
        )
    elif step == 3:
        owner = users.get(draft.owner_id, "未指定") if draft else "—"
        payload.update(
            title="第 3 步：谁负责",
            lead=f"草稿规则的 Owner 是「{owner}」。改定义、发布、停用，都要他点头。",
            tool={"name": "get_object", "args": {"entity": "meta.rule"}},
            ontology="meta.rule.owner_id → auth.user",
            note="没有 Owner 的定义，最后会变成谁都改、没人认。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：候选区",
            lead="这条规则还是 draft。直接点运行，会被拒绝——这是候选区该有的样子。",
            tool={"name": "run_action", "args": {"action": "run"}},
            ontology="status = draft：只能看，不能执行",
            note=run_error or "（没有触发拒绝，说明状态不对）",
        )
    elif step == 5:
        payload.update(
            title="第 5 步：发布并运行",
            lead=(
                "Owner 点发布，状态变成 published；再运行，才允许产生结论。"
                + (f" 新结论 {run_result['result'].get('created')} 条。" if run_result else "")
            ),
            tool={"name": "run_action", "args": {"action": "publish → run"}},
            ontology="meta.rule_publish → 状态机之外的动作，Owner 校验",
            note="演示结束。真实库里的规则状态没有被改。",
        )
    return payload
