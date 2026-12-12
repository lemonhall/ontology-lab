"""Semantic layer and rule-based inference.

Two things live here:

* `meta.term` / `meta.metric` — the words the business uses and the formulas
  behind them. This is what an agent or a new analyst asks before writing SQL.
* `meta.rule` / `meta.finding` — forward-chaining rules over existing objects.
  A rule is data; running it materialises findings with an explanation.
"""

from __future__ import annotations

from ..model import Action, B, D, E, Entity, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "meta"


def register(reg) -> None:
    reg.module("meta", "语义与推理", "🧠", "业务术语、指标口径、规则与推断")

    reg.add(Entity(
        key="meta.term", name="业务术语", module=MODULE_KEY, table="meta_term",
        icon="📖", display="name",
        description="业务词到实体字段的映射；同义词用于检索。",
        fields=(
            S("name", "术语", required=True, max_len=60, searchable=True),
            S("synonyms", "同义词", max_len=200),
            T("definition", "定义"),
            S("entity_key", "实体", max_len=60),
            S("field_name", "字段", max_len=60),
            S("unit", "单位", max_len=20),
            S("owner", "负责人", max_len=40),
        ),
    ))

    reg.add(Entity(
        key="meta.metric", name="指标", module=MODULE_KEY, table="meta_metric",
        icon="📐", display="name",
        description="指标口径：公式写在这里，计算在 semantics.py 里。",
        fields=(
            S("name", "指标", required=True, max_len=60, searchable=True),
            S("code", "标识", required=True, unique=True, max_len=40),
            T("definition", "口径说明"),
            T("formula", "公式"),
            S("unit", "单位", max_len=20),
            S("owner", "负责人", max_len=40),
        ),
    ))

    reg.add(Entity(
        key="meta.rule", name="推理规则", module=MODULE_KEY, table="meta_rule",
        icon="⚙", display="name",
        description="条件表达式 + 结论；运行时对主体实体的所有对象求值。",
        fields=(
            S("name", "规则", required=True, max_len=80, searchable=True),
            S("subject", "主体实体", required=True, max_len=60),
            T("condition", "条件表达式",
              help="可用字段名、days_since()、related_sum() 等"),
            T("message", "结论模板"),
            E("severity", "严重度", "ticket_severity", default="normal"),
            B("enabled", "启用", default=True),
            D("last_run", "最近运行", readonly=True),
        ),
        actions=(
            Action("run", "运行规则", handler="meta.run_rule",
                   description="对主体实体的所有对象求值，命中则生成推断结果。"),
        ),
    ))

    reg.add(Entity(
        key="meta.finding", name="推断结果", module=MODULE_KEY, table="meta_finding",
        icon="🔎", display="message", numbering="FD",
        fields=(
            S("number", "编号", max_len=32, readonly=True),
            R("rule_id", "规则", "meta.rule", required=True),
            S("subject_key", "主体实体", max_len=60),
            S("object_id", "对象", max_len=64),
            T("message", "结论"),
            E("severity", "严重度", "ticket_severity", default="normal"),
            E("status", "状态", "finding_status", default="open"),
            D("found_at", "发现日期"),
        ),
        states=(State("open", "待处理", "warn"), State("closed", "已关闭", "ok")),
        initial_state="open",
        transitions=(
            Transition("close", "关闭", "closed", ("open",), primary=True),
        ),
    ))
