"""Demo scenario: a machine breaks down, MES records it and reschedules the order."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "设备停了，工单怎么顺延"
SUBTITLE = "停机记录、在制工单、交期调整放在同一条链上；关闭停机时自动算时长。"
STEPS = ["开场", "现场看板", "停机事件", "影响哪张工单", "关闭停机并顺延", "审计"]
TOTAL = 5


def _open_downtime(session):
    Downtime = MODELS["mes.downtime"]
    return session.execute(
        select(Downtime).where(Downtime.status == "open").order_by(Downtime.started_at)
    ).scalars().first()


def _running_order(session):
    Order = MODELS["prod.order"]
    return session.execute(
        select(Order).where(Order.status.in_(("in_progress", "released")))
        .order_by(Order.created_at)
    ).scalars().first()


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    downtime = _open_downtime(session)
    order = _running_order(session)
    refs = repo.RefIndex(session)

    close_result = None
    delay_result = None
    audit = []
    if step >= 4:
        close_result = service.apply_transition(
            session, "mes.downtime", downtime.id, "close", "demo-agent",
        )
        delay_result = service.apply_action(
            session, "prod.order", order.id, "delay", {"days": 1}, "demo-agent",
        )
    if step >= 5:
        audit = repo.audit_trail(session, "mes.downtime", downtime.id, 10)

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "downtime": repo.view(REGISTRY.get("mes.downtime"), downtime, refs) if downtime else None,
        "order": repo.view(REGISTRY.get("prod.order"), order, refs) if order else None,
        "close": close_result, "delay": delay_result, "audit": audit,
    }

    if step == 0:
        payload.update(
            title="设备停了，工单怎么顺延",
            lead="CNC 换刀失败停机。MES 记停机、看影响哪张工单、再把交期往后挪。",
            note="演示跑在临时副本上；真实停机记录不会被关闭。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：现场看板",
            lead="今天的报工：良品 8、报废 1；CNC 有一笔停机还在进行中。",
            tool={"name": "get_object", "args": {"entity": "mes.downtime"}},
            ontology="Entity: mes.downtime（状态机 open → closed）",
            note="停机不是一条聊天消息，它有设备、工作中心、原因、起止时间。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：停机事件",
            lead=(
                f"{downtime.number}：{ {'breakdown': '设备故障', 'changeover': '换型', 'material': '缺料'}.get(downtime.reason, downtime.reason) }，开始于 {downtime.started_at.strftime('%H:%M')}，"
                f"工作中心 {session.get(MODELS['mdm.work_center'], downtime.work_center_id).code}。"
            ),
            tool={"name": "get_object", "args": {"entity": "mes.downtime", "id": downtime.number}},
            ontology="Entity + 状态机：open",
            note="停机时长还没算，要等关闭动作。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：影响哪张工单",
            lead=(
                f"同一工作中心上的在制工单 {order.number}，计划完工 {order.due_date}。"
                "停机一天，交期就要顺延一天。"
            ),
            tool={"name": "search_objects", "args": {"entity": "prod.order", "filters": {"status": "in_progress"}}},
            ontology="Link：prod.order → routing → work_center",
            note="MES 不做排程，它提供事实；顺延由生产动作完成。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：关闭停机并顺延",
            lead=(
                f"执行「close」：停机时长 {close_result['result']['minutes']} 分钟；"
                f"再执行「delay」：工单 {order.number} 顺延 1 天。"
            ),
            tool={"name": "run_action", "args": {"action": "close + delay"}},
            ontology="Transition close（算时长）+ Action delay（改交期）",
            note="两个动作都留审计，操作人是 demo-agent。",
        )
    elif step == 5:
        payload.update(
            title="第 5 步：审计",
            lead="停机关闭与工单顺延都留痕；真实库里停机仍然是进行中。",
            tool={"name": "audit_trail", "args": {"entity": "mes.downtime"}},
            ontology="审计 + Action 白名单",
            note="演示结束。",
        )
    return payload
