"""Demo: class hierarchy, relation semantics, inference, health and CQs."""

from __future__ import annotations

from sqlalchemy import func, select

from .engine.models import MODELS
from .inference import ancestors, infer
from .onto import REGISTRY

TITLE = "本体：类目、关系语义、推理与体检"
SUBTITLE = "不只是表和字段：类有层次，关系有方向，事实可以推出来。"
STEPS = ["开场", "类目层次", "关系与推理", "本体体检", "胜任力问题"]
TOTAL = 4


def _issues(session):
    concrete = [e for e in REGISTRY.entities.values() if not e.abstract]
    inbound = {e.key: 0 for e in REGISTRY.entities.values()}
    outbound = {e.key: 0 for e in REGISTRY.entities.values()}
    for entity in REGISTRY.entities.values():
        for field in entity.fields:
            if field.type == "ref" and field.ref in inbound:
                outbound[entity.key] += 1
                inbound[field.ref] += 1
    return {
        "orphans": [e.key for e in concrete if inbound[e.key] == 0 and outbound[e.key] == 0],
        "no_rows": [
            e.key for e in concrete
            if MODELS.get(e.key) is not None and session.execute(
                select(func.count()).select_from(MODELS[e.key])
            ).scalar_one() == 0
        ],
    }


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    roots = [e for e in REGISTRY.entities.values() if e.abstract and not e.parent]
    groups = [
        {"root": root,
         "children": [e for e in REGISTRY.entities.values()
                      if root.key in ancestors(e.key)]}
        for root in roots
    ]
    relations = [
        {"entity": entity, "field": field}
        for entity in REGISTRY.entities.values()
        for field in entity.fields
        if field.type == "ref" and (field.inverse or field.transitive)
    ]
    facts = 0
    if step >= 2:
        facts = infer(session, "admin")["facts"]
    Inference = MODELS["meta.inference"]
    fact_rows = list(session.execute(
        select(Inference).order_by(Inference.predicate).limit(40)
    ).scalars()) if step >= 2 else []
    CQ = MODELS["meta.competency_question"]
    questions = list(session.execute(select(CQ).order_by(CQ.code)).scalars())
    issues = _issues(session) if step >= 3 else {}

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "groups": groups, "relations": relations, "facts": facts,
        "fact_rows": fact_rows, "questions": questions, "issues": issues,
    }
    if step == 0:
        payload.update(
            title="本体：比表多出来的三层",
            lead="类目层次、关系语义、推理与体检。这三层决定它是本体，不是 ER 图。",
            note="抽象类不建表，只用于归类和推理。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：类目层次",
            lead=f"{len(roots)} 个上位概念，{sum(len(g['children']) for g in groups)} 个具体类归在下面。",
            tool={"name": "ontology_summary", "args": {}},
            ontology="subClassOf：销售订单是一种销售单据",
            note="客户与供应商都是业务伙伴；订单、发货、发票都是销售单据。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：关系语义与推理",
            lead=f"声明了 {len(relations)} 条带语义的关系；本次推出 {facts} 条事实。",
            tool={"name": "list_entities", "args": {}},
            ontology="inverse / transitive → subClassOf / orders / dependsOn",
            note="逆向关系、BOM 传递闭包、子类归入父类，都是推出来的。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：本体体检",
            lead="孤立实体、有类无实例、未标注字段、引用环，一次扫出来。",
            tool={"name": "ontology_summary", "args": {}},
            ontology="健康检查：结构 + 数据 + 标注",
            note="体检不是找茬，是告诉本体还缺什么。",
        )
    elif step == 4:
        answered = sum(1 for q in questions if q.status == "answered")
        payload.update(
            title="第 4 步：胜任力问题",
            lead=f"{len(questions)} 个问题，{answered} 个现在能答，其余标成部分/不能。",
            tool={"name": "search_objects", "args": {"entity": "meta.competency_question"}},
            ontology="CQ → 实体/规则/演示",
            note="答不了的问题，就是本体下一步要补的东西。",
        )
    return payload
