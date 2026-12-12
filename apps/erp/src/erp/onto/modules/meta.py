"""Semantic layer and rule-based inference.

Two things live here:

* `meta.term` / `meta.metric` — the words the business uses and the formulas
  behind them. This is what an agent or a new analyst asks before writing SQL.
* `meta.rule` / `meta.finding` — forward-chaining rules over existing objects.
  A rule is data; running it materialises findings with an explanation.
"""

from __future__ import annotations

from ..model import Action, B, D, DT, E, Entity, I, M, Q, R, S, T, State, Transition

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
            R("owner_id", "责任人", "auth.user"),
            E("status", "状态", "rule_status", default="published"),
            D("effective_from", "生效日期"),
            D("effective_to", "失效日期"),
        ),
        actions=(
            Action("publish", "发布术语", handler="meta.term_publish",
                   description="草稿转已发布；只有 Owner 或管理员可以操作。"),
            Action("retire", "停用术语", handler="meta.term_retire",
                   description="已发布转停用；只有 Owner 或管理员可以操作。"),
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
            R("owner_id", "责任人", "auth.user"),
            E("status", "状态", "rule_status", default="published"),
            D("effective_from", "生效日期"),
            D("effective_to", "失效日期"),
        ),
        actions=(
            Action("publish", "发布术语", handler="meta.term_publish",
                   description="草稿转已发布；只有 Owner 或管理员可以操作。"),
            Action("retire", "停用术语", handler="meta.term_retire",
                   description="已发布转停用；只有 Owner 或管理员可以操作。"),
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
            I("version", "版本", default=1),
            E("status", "状态", "rule_status", default="published"),
            D("effective_from", "生效日期"),
            D("effective_to", "失效日期"),
            R("owner_id", "责任人", "auth.user"),
            D("last_run", "最近运行", readonly=True),
        ),
        actions=(
            Action("run", "运行规则", handler="meta.run_rule",
                   description="对主体实体的所有对象求值，命中则生成推断结果。"),
            Action("publish", "发布规则", handler="meta.rule_publish",
                   description="草稿转已发布；只有 Owner 或管理员可以操作。"),
            Action("retire", "停用规则", handler="meta.rule_retire",
                   description="已发布转停用；只有 Owner 或管理员可以操作。"),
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
            I("rule_version", "规则版本", default=1),
            B("stale", "已失效", default=False,
              help="规则发布新版本后，旧结论标记失效"),
        ),
        states=(State("open", "待处理", "warn"), State("closed", "已关闭", "ok")),
        initial_state="open",
        transitions=(
            Transition("close", "关闭", "closed", ("open",), primary=True),
        ),
    ))

    reg.add(Entity(
        key="meta.execution", name="执行记录", module=MODULE_KEY, table="meta_execution",
        icon="🧾", display="number", numbering="EX",
        description="每次 Action/Transition 的结构化事件：前后快照、参数、幂等键。",
        fields=(
            S("number", "编号", max_len=32, readonly=True),
            S("entity_key", "实体", max_len=60),
            S("object_id", "对象", max_len=64),
            S("action", "动作", max_len=60),
            S("kind", "类型", max_len=20),
            S("actor", "操作人", max_len=40),
            T("params", "参数"),
            T("before", "执行前"),
            T("after", "执行后"),
            E("status", "状态", "execution_status", default="ok"),
            T("error", "错误"),
            S("request_id", "请求号", max_len=64, unique=True),
            S("handler_version", "处理器版本", max_len=20),
            T("result", "结果"),
            DT("created_at", "时间"),
        ),
    ))

    reg.add(Entity(
        key="meta.evidence", name="证据", module=MODULE_KEY, table="meta_evidence",
        icon="📎", display="locator",
        description="支持某条结论的原始记录、定位与摘录。",
        fields=(
            S("subject_type", "结论类型", max_len=40),
            S("subject_id", "结论主键", max_len=64),
            S("source_type", "来源类型", max_len=60),
            S("source_id", "来源主键", max_len=64),
            S("locator", "定位", max_len=80),
            T("excerpt", "摘录"),
            I("confidence", "置信度", default=100),
        ),
    ))

    reg.add(Entity(
        key="meta.pending_action", name="待确认动作", module=MODULE_KEY, table="meta_pending_action",
        icon="⏳", display="number", numbering="PA",
        description="不可逆动作先落待确认，确认后才真正执行。",
        fields=(
            S("number", "编号", max_len=32, readonly=True),
            S("entity_key", "实体", max_len=60),
            S("object_id", "对象", max_len=64),
            S("action", "动作", max_len=60),
            T("params", "参数"),
            S("request_id", "请求号", max_len=64, unique=True),
            E("status", "状态", "pending_status", default="pending"),
            S("requested_by", "发起人", max_len=40),
            DT("created_at", "创建时间"),
            DT("expires_at", "过期时间"),
            T("result", "结果"),
        ),
    ))


    reg.add(Entity(
        key="meta.standard", name="数据标准", module=MODULE_KEY, table="meta_standard",
        icon="📏", display="name",
        fields=(
            S("code", "标准编码", required=True, unique=True, max_len=40),
            S("name", "标准名称", required=True, max_len=80),
            T("description", "说明"),
            E("kind", "类型", "standard_kind", default="naming"),
            S("pattern", "规则", max_len=200, help="命名正则或类型名"),
            S("applies_type", "适用字段类型", max_len=30),
            B("enabled", "启用", default=True),
        ),
    ))

    reg.add(Entity(
        key="meta.annotation", name="字段标注", module=MODULE_KEY, table="meta_annotation",
        icon="🏷", display="alias",
        fields=(
            S("entity_key", "实体", required=True, max_len=60),
            S("field_name", "字段", max_len=60, help="留空表示实体级"),
            S("alias", "业务别名", max_len=60),
            T("description", "业务说明"),
            S("tags", "标签", max_len=200, help="逗号分隔，如 主数据,金额,PII"),
            S("standard_code", "落标", max_len=40),
        ),
    ))

    reg.add(Entity(
        key="meta.model_release", name="模型版本", module=MODULE_KEY, table="meta_model_release",
        icon="🧱", display="version",
        fields=(
            I("version", "版本号", default=1),
            S("fingerprint", "指纹", max_len=20),
            T("summary", "摘要"),
            T("snapshot", "快照"),
            T("note", "说明"),
            S("released_by", "发布人", max_len=40),
            DT("released_at", "发布时间"),
        ),
    ))

    reg.add(Entity(
        key="meta.quality_rule", name="质量规则", module=MODULE_KEY, table="meta_quality_rule",
        icon="✅", display="name",
        fields=(
            S("name", "规则名", required=True, max_len=80),
            S("entity_key", "实体", required=True, max_len=60),
            S("field_name", "字段", required=True, max_len=60),
            E("kind", "类型", "quality_kind", default="not_null"),
            T("params", "参数", help="range: min,max；enum: a,b；regex: 表达式"),
            E("severity", "严重度", "ticket_severity", default="normal"),
            B("enabled", "启用", default=True),
        ),
        actions=(
            Action("run", "运行检查", handler="meta.quality_run",
                   description="对目标实体的目标字段跑一次质量检查，写结果。"),
        ),
    ))

    reg.add(Entity(
        key="meta.quality_result", name="质量结果", module=MODULE_KEY, table="meta_quality_result",
        icon="📊", display="checked_at",
        fields=(
            R("rule_id", "规则", "meta.quality_rule", required=True),
            DT("checked_at", "检查时间"),
            I("total", "总行数", default=0),
            I("failed", "失败行数", default=0),
            T("sample", "样例"),
            E("status", "状态", "quality_status", default="open"),
            S("assignee", "处理人", max_len=40),
            T("note", "处理说明"),
        ),
        actions=(
            Action("close", "关闭问题", handler="meta.quality_close",
                   description="把质量问题标记为已关闭。"),
        ),
    ))

    reg.add(Entity(
        key="meta.inference", name="推理事实", module=MODULE_KEY, table="meta_inference",
        icon="🧠", display="predicate",
        fields=(
            S("subject", "主体", required=True, max_len=120),
            S("predicate", "谓词", required=True, max_len=60),
            S("object", "客体", required=True, max_len=120),
            S("derived_by", "推导来源", max_len=60),
        ),
    ))

    reg.add(Entity(
        key="meta.competency_question", name="胜任力问题", module=MODULE_KEY,
        table="meta_competency_question", icon="❓", display="question",
        fields=(
            S("code", "编号", required=True, unique=True, max_len=20),
            S("question", "问题", required=True, max_len=200),
            S("entities", "依赖实体", max_len=200),
            S("rules", "依赖规则", max_len=200),
            S("demo", "对应演示", max_len=80),
            E("status", "覆盖", "cq_status", default="answered"),
            T("note", "说明"),
        ),
    ))


    reg.add(Entity(
        key="meta.lineage", name="数据血缘", module=MODULE_KEY, table="meta_lineage",
        icon="🩸", display="target_field",
        fields=(
            S("source_entity", "上游实体", required=True, max_len=60),
            S("source_field", "上游字段", max_len=60),
            S("target_entity", "下游实体", required=True, max_len=60),
            S("target_field", "下游字段", max_len=60),
            E("kind", "类型", "lineage_kind", default="derived"),
            S("expression", "计算口径", max_len=200),
            T("description", "说明"),
        ),
    ))


    reg.add(Entity(
        key="meta.decision", name="决策", module=MODULE_KEY, table="meta_decision",
        icon="⚖️", display="number", numbering="DC",
        fields=(
            S("number", "编号", max_len=32, readonly=True),
            S("subject_type", "对象类型", max_len=60),
            S("subject_id", "对象", max_len=64),
            E("kind", "类型", "decision_kind", default="assess"),
            R("rule_id", "依据规则", "meta.rule"),
            T("evidence", "依据证据", help="证据 id 或条款号，逗号分隔"),
            S("action_key", "执行动作", max_len=80),
            S("actor", "提议人", max_len=40),
            S("approver", "批准人", max_len=40),
            E("status", "状态", "decision_status", default="proposed"),
            DT("decided_at", "决策时间"),
            T("note", "说明"),
        ),
    ))

    reg.add(Entity(
        key="meta.receipt", name="回执", module=MODULE_KEY, table="meta_receipt",
        icon="📬", display="external_ref",
        fields=(
            S("action", "动作", required=True, max_len=80),
            S("entity_key", "实体", max_len=60),
            S("object_id", "对象", max_len=64),
            S("external_ref", "外部单号", max_len=80),
            E("status", "状态", "receipt_status", default="confirmed"),
            DT("received_at", "回执时间"),
            T("note", "说明"),
        ),
    ))
