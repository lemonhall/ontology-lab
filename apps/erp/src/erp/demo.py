"""Guided demo: a scripted walkthrough on a throwaway copy of the database.

Every run copies the current database into `data/_demo/demo.db`, replays the
steps against that copy, and never touches the real one. The page is a teaching
aid: each step shows the tool the agent would call, the ontology fact behind it,
and the resulting document.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import select

from .db import Database
from .engine import repo, service
from .engine.models import MODELS
from .onto import REGISTRY
from .supply import position

TOTAL = 7


def demo_path(main: Database) -> Path:
    return main.path.parent / "_demo" / "demo.db"


def reset(main: Database, demo: Database) -> None:
    """Replace the demo database content with a fresh copy of the real one.

    We overwrite through SQLite's backup API instead of deleting the file:
    on Windows an idle connection from a previous request may still hold the
    file, and unlinking it would fail.
    """
    demo.dispose()
    demo.path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(main.path))
    target = sqlite3.connect(str(demo.path))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def _event(session):
    return session.execute(
        select(MODELS["scm.disruption"]).order_by(MODELS["scm.disruption"].created_at)
    ).scalars().first()


def _first_po(session):
    return session.execute(
        select(MODELS["purchase.order"]).order_by(MODELS["purchase.order"].created_at.desc())
    ).scalars().first()


def _qty(value) -> str:
    return f"{value:,.3f}"


def goto(main: Database, demo: Database, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    reset(main, demo)

    with demo.session() as session:
        event = _event(session)
        assess_result = None
        expedite_result = None

        if step >= 4:
            assess_result = service.apply_action(
                session, "scm.disruption", event.id, "assess", {}, "demo-agent",
            )
        if step >= 6:
            expedite_result = service.apply_action(
                session, "scm.disruption", event.id, "expedite",
                {"supplier_code": "S-004", "qty": 50}, "demo-agent",
            )
        session.commit()

        refs = repo.RefIndex(session)
        event_view = repo.view(REGISTRY.get("scm.disruption"), event, refs) if event else None
        item = session.get(MODELS["mdm.item"], event.item_id) if event else None

        payload = {
            "step": step,
            "total": TOTAL,
            "title": "",
            "lead": "",
            "tool": None,
            "ontology": "",
            "note": "",
            "event": event_view,
            "item": item,
            "assess": assess_result,
            "expedite": expedite_result,
            "position": None,
            "impacts": [],
            "purchase_order": None,
            "audit": [],
        }

        if step == 0:
            payload.update(
                title="一场断供，怎么被本体接住",
                lead="这不是真实操作。每一步都在数据库的临时副本上执行，退出即丢弃。",
                note="点「下一步」开始；也可以点「自动播放」。",
            )
        elif step == 1:
            payload.update(
                title="第 1 步：先看本体",
                lead="断供不是一个聊天消息，而是本体里的一个实体。它把供应商、物料、数量、承诺日变成有类型的字段。",
                ontology="Entity: scm.disruption / scm.impact",
                note="动作（Action）也写在声明里：assess 评估、reassess 重算、expedite 补单。",
            )
        elif step == 2:
            payload.update(
                title="第 2 步：事件进入系统",
                lead=(
                    f"供应商 {event_view.display.get('supplier_id') if event_view else ''} 上报："
                    f"{item.code if item else ''} 短缺 {_qty(event.qty_short)}，延期 {event.delay_days} 天。"
                    "此时状态是「已上报」，还没有任何影响评估。"
                ),
                tool={"name": "search_objects", "args": {"entity": "scm.disruption", "query": "SD-"}},
                ontology="Entity + 状态机：open",
                note="事件的编号、状态、审计都在创建时自动生成。",
            )
        elif step == 3:
            pos = position(session, item, event.supplier_id)
            payload["position"] = {
                "on_hand": _qty(pos["on_hand"]),
                "safety": _qty(pos["safety"]),
                "in_transit": _qty(pos["in_transit_total"]),
                "production": _qty(pos["production_total"]),
                "sales": _qty(pos["sales_total"]),
                "net": _qty(pos["net"]),
                "rows": pos["sales"],
                "alternates": pos["alternates"][:3],
            }
            payload.update(
                title="第 3 步：Agent 查供需",
                lead=(
                    "工具 inventory_position 把散在采购、生产、销售里的数字拼成一张平衡表："
                    "现有 + 在途 − 生产需求 − 销售承诺 − 安全库存。"
                ),
                tool={"name": "inventory_position", "args": {"item": item.code if item else ""}},
                ontology="Function：supply.position()，沿 BOM 展开销售需求",
                note="这一步只读，不改任何数据。",
            )
        elif step == 4:
            payload.update(
                title="第 4 步：评估影响",
                lead="执行 Action「assess」：状态从「已上报」变成「已评估」，影响明细被写成子单据。",
                tool={"name": "run_action", "args": {"action": "assess"}},
                ontology="Action assess → Transition open→assessed → handler scm.assess",
                note=f"本次写入 {assess_result['result'].get('rows') if assess_result else 0} 行影响明细；净缺口 {assess_result['result'].get('net') if assess_result else ''}。",
            )
        elif step == 5:
            Impact = MODELS["scm.impact"]
            rows = session.execute(
                select(Impact).where(Impact.disruption_id == event.id)
            ).scalars().all()
            payload["impacts"] = [repo.view(REGISTRY.get("scm.impact"), row, refs) for row in rows]
            payload.update(
                title="第 5 步：读影响明细",
                lead="Agent 不需要猜：影响是本体里的子实体，五类固定：库存、在途、生产、销售、净缺口。",
                tool={"name": "get_object", "args": {"include_children": True}},
                ontology="Entity: scm.impact（inline 子单据）",
                note="界面上这些行就是事件详情里的「影响明细」表。",
            )
        elif step == 6:
            po = session.get(MODELS["purchase.order"], expedite_result["result"]["purchase_order_id"])
            po_view = repo.view(REGISTRY.get("purchase.order"), po, refs)
            payload["purchase_order"] = po_view
            payload.update(
                title="第 6 步：补单，写回业务对象",
                lead=(
                    "Agent 选择替代供应商 S-004，补 50 件。动作 expedite 创建一张采购订单，"
                    "但只到「草稿」——真正的下单仍然要人点确认。"
                ),
                tool={"name": "run_action", "args": {"action": "expedite", "params": {"supplier_code": "S-004", "qty": 50}}},
                ontology="Action expedite（带参数）→ 写入 purchase.order + purchase.order_line",
                note=f"新采购订单：{expedite_result['result'].get('purchase_order')}（草稿）",
            )
        elif step == 7:
            po = _first_po(session)
            po_view = repo.view(REGISTRY.get("purchase.order"), po, refs) if po else None
            payload["purchase_order"] = po_view
            payload["audit"] = repo.audit_trail(session, "scm.disruption", event.id, 10)
            payload.update(
                title="第 7 步：审计与人工确认",
                lead=(
                    "每一步都留下审计：谁、什么时候、用什么参数、改了什么。"
                    "Agent 的操作人记作 demo-agent；它没有 SQL 权限，只能走 Action。"
                ),
                tool={"name": "audit_trail", "args": {"entity": "scm.disruption"}},
                ontology="审计 + Action 白名单：enabled 才可执行",
                note="演示结束。真实库没有被修改——所有写入都在临时副本里。",
            )

        return payload
