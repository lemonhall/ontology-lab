"""Demo: model workbench, lineage, versions, annotation and quality."""

from __future__ import annotations

from sqlalchemy import select

from .engine import service
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "数据建模：模型、血缘、版本、标注与质量"
SUBTITLE = "字段从哪来、谁标注、改了什么、数据干不干净。"
STEPS = ["开场", "模型", "标注与落标", "血缘", "版本与影响", "质量与剖析"]
TOTAL = 5


def _annotations(session):
    Annotation = MODELS["meta.annotation"]
    return list(session.execute(select(Annotation)).scalars())


def _compliance(entity, annotations, by_code):
    issues = []
    for field in entity.fields:
        note = annotations.get(field.name)
        if note and note.standard_code:
            std = by_code.get(note.standard_code)
            if std is None:
                issues.append(f"{field.name}: 落标 {note.standard_code} 不存在")
            elif std.applies_type and field.type != std.applies_type:
                issues.append(f"{field.name}: 类型 {field.type} 不符合 {std.code}")
        elif field.name in ("name", "phone", "email") and not note:
            issues.append(f"{field.name}: 疑似 PII，未标注")
    return issues


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    entity = REGISTRY.get("mdm.customer")
    notes = {a.field_name: a for a in _annotations(session)
             if a.entity_key == "mdm.customer" and a.field_name}
    Standard = MODELS["meta.standard"]
    standards = list(session.execute(select(Standard)).scalars())
    by_code = {std.code: std for std in standards}
    issues = _compliance(entity, notes, by_code)

    Lineage = MODELS["meta.lineage"]
    lineage_rows = list(session.execute(select(Lineage)).scalars())
    upstream = [r for r in lineage_rows
                if r.target_entity == "sales.order" and r.target_field == "total_amount"]
    downstream = [r for r in lineage_rows
                  if r.source_entity == "sales.order" and r.source_field == "total_amount"]

    Release = MODELS["meta.model_release"]
    releases = list(session.execute(select(Release).order_by(Release.version.desc())).scalars())

    Rule = MODELS["meta.quality_rule"]
    rules = list(session.execute(select(Rule)).scalars())
    email_rule = next((r for r in rules if "邮箱" in (r.name or "")), None)

    quality_result = None
    if step >= 5 and email_rule is not None:
        outcome = service.apply_action(
            session, "meta.quality_rule", email_rule.id, "run", {}, "admin",
        )
        quality_result = outcome.get("result")

    rows = list(session.execute(select(MODELS["mdm.customer"])).scalars())
    profile = []
    if step >= 5:
        for field in entity.fields:
            values = [getattr(row, field.name) for row in rows]
            present = [v for v in values if v not in (None, "")]
            profile.append({
                "name": field.name,
                "nulls": len(values) - len(present),
                "distinct": len({str(v) for v in present}),
            })

    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "entity": entity, "notes": notes, "standards": standards,
        "issues": issues, "upstream": upstream, "downstream": downstream,
        "releases": releases, "email_rule": email_rule,
        "quality_result": quality_result, "profile": profile,
        "counts": REGISTRY.summary(),
    }

    if step == 0:
        payload.update(
            title="数据建模：五件事一条链",
            lead="模型是骨架，血缘是来路，版本是历史，标注是语义，质量是体检。",
            note="每一步都能在真实页面里点到：/model、/lineage、/model/versions、/quality。",
        )
    elif step == 1:
        summary = REGISTRY.summary()
        payload.update(
            title="第 1 步：模型",
            lead=(f"{summary['entities']} 个实体、{summary['fields']} 个字段、"
                  f"{summary['relations']} 条引用。字段、类型、必填都来自声明。"),
            tool={"name": "describe_entity", "args": {"entity": "mdm.customer"}},
            ontology="Entity / Field：声明生成表、表单、API",
            note="模型工作台不是画图工具，是给字段补业务语义的地方。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：标注与落标",
            lead=f"客户有 {len(notes)} 个字段被标注；落标检查发现 {len(issues)} 个问题。",
            tool={"name": "get_object", "args": {"entity": "meta.annotation"}},
            ontology="meta.annotation → meta.standard",
            note="标注挂标准：类型不符、PII 未标注都会被抓出来。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：血缘",
            lead="订单总额从订单行的数量和单价算出来，再流到发票。",
            tool={"name": "search_objects", "args": {"entity": "meta.lineage"}},
            ontology="meta.lineage：source → target + 口径",
            note=f"上游 {len(upstream)} 条，下游 {len(downstream)} 条。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：版本与影响",
            lead=(f"当前 {len(releases)} 个模型快照，最新 v{releases[0].version if releases else '—'}。"
                  "改一个字段前，先看谁在用它。"),
            tool={"name": "get_object", "args": {"entity": "meta.model_release"}},
            ontology="meta.model_release：版本 + 指纹 + 快照",
            note="影响面：引用该字段的规则、标注和血缘。",
        )
    elif step == 5:
        payload.update(
            title="第 5 步：质量与剖析",
            lead=(
                f"跑了「{email_rule.name if email_rule else '质量规则'}」："
                f"{quality_result['total']} 行，失败 {quality_result['failed']} 行。"
                if quality_result else "没有可运行的质量规则。"
            ),
            tool={"name": "run_action", "args": {"action": "run"}},
            ontology="meta.quality_rule → meta.quality_result",
            note="质量结果落在副本库，演示不影响真实数据。",
        )
    return payload
