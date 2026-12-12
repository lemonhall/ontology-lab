"""Master data: the nouns every other module depends on.

If the ontology lab wants one lesson from this file, it is this: an ERP's
master data is a small typed vocabulary (item, partner, place, unit, account)
plus a set of versioned structures (BOM, routing) built on top of it.
"""

from __future__ import annotations

from ..model import Action, ActionParam, B, D, E, Entity, I, M, Q, R, S, T

MODULE_KEY = "mdm"


def register(reg) -> None:
    reg.module("mdm", "主数据", "📚", "物料、BOM、工艺、客户、供应商、仓库、科目")

    reg.add(Entity(
        key="mdm.uom", name="计量单位", module=MODULE_KEY, table="mdm_uom",
        icon="📐", display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=10, searchable=True),
            S("name", "名称", required=True, max_len=20),
            I("decimals", "小数位", default=0),
        ),
    ))

    reg.add(Entity(
        key="mdm.currency", name="币种", module=MODULE_KEY, table="mdm_currency",
        icon="💱", display="code",
        fields=(
            S("code", "币种代码", required=True, unique=True, max_len=3, searchable=True),
            S("name", "名称", required=True, max_len=20),
            S("symbol", "符号", max_len=8),
            M("rate_to_cny", "对人民币汇率", default=1, help="记账用折算率"),
            B("active", "启用", default=True),
        ),
    ))

    reg.add(Entity(
        key="mdm.tax_code", name="税码", module=MODULE_KEY, table="mdm_tax_code",
        icon="🏷", display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=10, searchable=True),
            S("name", "名称", required=True, max_len=40),
            M("rate", "税率(%)", default=13),
            E("kind", "方向", choices=(("output", "销项"), ("input", "进项"), ("zero", "零税率")), default="output"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.payment_term", name="付款条件", module=MODULE_KEY, table="mdm_payment_term",
        icon="🗓", display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=10),
            S("name", "名称", required=True, max_len=40),
            I("days", "账期(天)", default=30),
            I("discount_days", "折扣天数", default=0),
            M("discount_pct", "折扣(%)", default=0),
        ),
    ))

    reg.add(Entity(
        key="mdm.work_center", name="工作中心", module=MODULE_KEY, table="mdm_work_center",
        icon="🏭", display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "名称", required=True, max_len=60, searchable=True),
            R("department_id", "部门", "org.department"),
            M("capacity_hours", "日产能(小时)", default=8),
            M("cost_rate", "小时费率", default=0, help="元/小时，计入工序成本"),
            B("active", "启用", default=True),
        ),
    ))

    reg.add(Entity(
        key="mdm.item", name="物料", module=MODULE_KEY, table="mdm_item",
        icon="📦", display="name", numbering=None,
        description="原材料、零部件、半成品、成品共用一张表——这是 ERP 的经典选择。",
        fields=(
            S("code", "物料编码", required=True, unique=True, max_len=40, searchable=True),
            S("name", "物料名称", required=True, max_len=80, searchable=True),
            E("type", "物料类型", "item_type", required=True, default="raw"),
            E("status", "状态", "item_status", default="active"),
            R("uom_id", "计量单位", "mdm.uom", required=True),
            S("spec", "规格型号", max_len=120),
            S("category", "物料分组", max_len=40, searchable=True),
            M("standard_cost", "标准成本", default=0),
            M("sale_price", "销售单价", default=0),
            Q("safety_stock", "安全库存", default=0),
            Q("reorder_point", "再订货点", default=0),
            B("lot_controlled", "批次管理", default=False),
            I("shelf_life_days", "保质期(天)", default=0),
            R("default_warehouse_id", "默认仓库", "mdm.warehouse"),
            R("tax_code_id", "默认税码", "mdm.tax_code"),
            B("purchased", "可采购", default=True),
            B("manufactured", "可自制", default=False),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.bom", name="物料清单", module=MODULE_KEY, table="mdm_bom",
        icon="🧩", label_fields=("item_id", "version"),
        description="BOM 是带版本的结构：同一物料可以有多版，只有一版是生效的。",
        fields=(
            R("item_id", "父项物料", "mdm.item", required=True),
            S("version", "版本", required=True, max_len=10, default="V1"),
            E("status", "状态", choices=(
                ("draft", "草稿"), ("released", "已生效"), ("obsolete", "已废弃"),
            ), default="released"),
            Q("base_qty", "基准数量", default=1),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.bom_line", name="BOM 行", module=MODULE_KEY, table="mdm_bom_line",
        icon="·", display="line_no",
        fields=(
            R("bom_id", "BOM", "mdm.bom", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("component_id", "组件", "mdm.item", required=True),
            Q("qty", "用量", required=True, default=1),
            M("scrap_pct", "损耗率(%)", default=0),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.routing", name="工艺路线", module=MODULE_KEY, table="mdm_routing",
        icon="🛠", label_fields=("item_id", "version"),
        fields=(
            R("item_id", "物料", "mdm.item", required=True),
            S("version", "版本", required=True, max_len=10, default="V1"),
            E("status", "状态", choices=(
                ("draft", "草稿"), ("released", "已生效"), ("obsolete", "已废弃"),
            ), default="released"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.routing_operation", name="工序", module=MODULE_KEY, table="mdm_routing_operation",
        icon="·", display="name",
        fields=(
            R("routing_id", "工艺路线", "mdm.routing", required=True, inline=True),
            I("seq", "工序号", default=10),
            S("name", "工序名称", required=True, max_len=60),
            R("work_center_id", "工作中心", "mdm.work_center"),
            M("setup_min", "准备工时(分)", default=0),
            M("run_min_per_unit", "单件工时(分)", default=0),
            T("description", "作业说明"),
        ),
    ))

    reg.add(Entity(
        key="mdm.warehouse", name="仓库", module=MODULE_KEY, table="mdm_warehouse",
        icon="🏬", display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "名称", required=True, max_len=60, searchable=True),
            E("type", "类型", "warehouse_type", default="raw"),
            T("address", "地址"),
            S("manager", "负责人", max_len=40),
            B("active", "启用", default=True),
        ),
    ))

    reg.add(Entity(
        key="mdm.location", name="库位", module=MODULE_KEY, table="mdm_location",
        icon="📍", display="code",
        fields=(
            R("warehouse_id", "仓库", "mdm.warehouse", required=True),
            S("code", "库位编码", required=True, max_len=20, searchable=True),
            S("name", "名称", max_len=40),
            S("zone", "区域", max_len=20),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="mdm.customer", name="客户", module=MODULE_KEY, table="mdm_customer",
        icon="🤝", display="name",
        fields=(
            S("code", "客户编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "客户名称", required=True, max_len=80, searchable=True),
            E("type", "类型", "customer_type", default="company"),
            E("tier", "客户等级", "customer_tier", default="normal"),
            S("tax_id", "税号", max_len=40),
            S("contact", "联系人", max_len=40),
            S("phone", "电话", max_len=30),
            S("email", "邮箱", type="email", max_len=80),
            T("address", "地址"),
            S("currency", "结算币种", max_len=3, default="CNY"),
            R("payment_term_id", "付款条件", "mdm.payment_term"),
            M("credit_limit", "信用额度", default=0),
            S("salesperson", "销售负责人", max_len=40),
            B("active", "启用", default=True),
        ),
        actions=(
            Action("suggest", "下一步建议", handler="crm.customer_suggest",
                   description="按规则给出催收、回访、复购、推进商机等建议。"),
            Action("create_lead", "生成线索", handler="crm.customer_create_lead",
                   description="把建议落成一条线索，交给销售跟进。",
                   params=(
                       ActionParam("title", "建议主题", type="str"),
                       ActionParam("value", "预估金额", type="money", required=False),
                   )),
            Action("create_activity", "创建跟进活动", handler="crm.customer_create_activity",
                   description="创建电话/拜访/会议等跟进活动。",
                   params=(
                       ActionParam("type", "活动类型", type="enum",
                                   choices=(("call", "电话"), ("visit", "拜访"),
                                            ("email", "邮件"), ("meeting", "会议"),
                                            ("task", "任务"))),
                       ActionParam("subject", "主题", type="str"),
                       ActionParam("due_days", "几天后", type="int",
                                   required=False, default=3, min=0, max=30),
                   )),
        ),
    ))

    reg.add(Entity(
        key="mdm.supplier", name="供应商", module=MODULE_KEY, table="mdm_supplier",
        icon="🚚", display="name",
        fields=(
            S("code", "供应商编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "供应商名称", required=True, max_len=80, searchable=True),
            E("type", "类型", "supplier_type", default="material"),
            S("tax_id", "税号", max_len=40),
            S("contact", "联系人", max_len=40),
            S("phone", "电话", max_len=30),
            S("email", "邮箱", type="email", max_len=80),
            T("address", "地址"),
            S("currency", "结算币种", max_len=3, default="CNY"),
            R("payment_term_id", "付款条件", "mdm.payment_term"),
            I("lead_time_days", "交货周期(天)", default=7),
            M("rating", "绩效评分", default=0, help="0-100，由 assess_risk 计算"),
            E("risk_level", "风险等级", "supplier_risk", default="normal"),
            B("active", "启用", default=True),
        ),
        actions=(
            Action(
                "assess_risk", "评估供应商风险", handler="purchase.supplier_assess_risk",
                description="按准时交付率、检验合格率计算评分并写回风险等级。",
            ),
        ),
    ))

    reg.add(Entity(
        key="mdm.account", name="会计科目", module=MODULE_KEY, table="mdm_account",
        icon="🧾", label_fields=("code", "name"),
        fields=(
            S("code", "科目编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "科目名称", required=True, max_len=60, searchable=True),
            E("type", "科目类型", "account_type", required=True),
            S("parent_code", "上级科目", max_len=20),
            E("balance_dir", "余额方向", "balance_dir", default="debit"),
            B("is_leaf", "明细科目", default=True),
            B("active", "启用", default=True),
        ),
    ))

    reg.add(Entity(
        key="party.business_partner", name="业务伙伴", module=MODULE_KEY, table="",
        abstract=True, icon="🤝",
        description="客户与供应商的共同上位概念：有编码、名称、税号、联系方式。",
        fields=(),
    ))
