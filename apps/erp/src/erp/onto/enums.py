"""Global enumerations.

Enums live in one place because they are shared vocabulary: a status word used
by sales must mean the same thing when procurement, production and finance use
it. That is exactly the kind of thing an ontology is supposed to guarantee.
"""

from __future__ import annotations

from .model import EnumDef

ENUMS: tuple[EnumDef, ...] = (
    # ---- generic ---------------------------------------------------------
    EnumDef("active", "状态", (("active", "启用"), ("inactive", "停用"))),
    EnumDef("yesno", "是否", (("yes", "是"), ("no", "否"))),
    EnumDef("doc_status", "单据状态", (
        ("draft", "草稿"), ("open", "进行中"), ("released", "已下达"),
        ("done", "已完成"), ("cancelled", "已取消"), ("closed", "已关闭"),
    )),
    EnumDef("posting_status", "过账状态", (
        ("draft", "草稿"), ("posted", "已过账"), ("cancelled", "已取消"),
    )),

    # ---- master data -----------------------------------------------------
    EnumDef("item_type", "物料类型", (
        ("raw", "原材料"), ("component", "零部件"), ("wip", "半成品"),
        ("fg", "成品"), ("service", "服务"), ("consumable", "低值易耗"),
    )),
    EnumDef("item_status", "物料状态", (
        ("active", "启用"), ("phase_out", "停用中"), ("obsolete", "已废弃"),
    )),
    EnumDef("warehouse_type", "仓库类型", (
        ("raw", "原料仓"), ("wip", "在制仓"), ("fg", "成品仓"),
        ("consignment", "寄售仓"), ("quarantine", "待检仓"),
    )),
    EnumDef("payment_method", "收付方式", (
        ("bank", "银行转账"), ("cash", "现金"), ("acceptance", "承兑汇票"),
        ("offset", "对冲"), ("other", "其他"),
    )),
    EnumDef("account_type", "科目类型", (
        ("asset", "资产"), ("liability", "负债"), ("equity", "所有者权益"),
        ("revenue", "收入"), ("expense", "费用"), ("cost", "成本"),
    )),
    EnumDef("balance_dir", "余额方向", (("debit", "借方"), ("credit", "贷方"))),
    EnumDef("currency", "币种", (("CNY", "人民币"), ("USD", "美元"), ("EUR", "欧元"))),

    # ---- partners --------------------------------------------------------
    EnumDef("customer_type", "客户类型", (
        ("company", "企业"), ("individual", "个人"), ("dealer", "经销商"),
        ("oem", "主机厂"),
    )),
    EnumDef("supplier_type", "供应商类型", (
        ("material", "原料供应商"), ("parts", "零部件供应商"),
        ("service", "外协服务"), ("equipment", "设备供应商"),
    )),

    # ---- sales -----------------------------------------------------------
    EnumDef("sales_doc_status", "销售单据状态", (
        ("draft", "草稿"), ("confirmed", "已确认"), ("partially_delivered", "部分发货"),
        ("delivered", "已发货"), ("invoiced", "已开票"), ("closed", "已关闭"),
        ("cancelled", "已取消"),
    )),
    EnumDef("quotation_status", "报价状态", (
        ("draft", "草稿"), ("sent", "已发送"), ("accepted", "已接受"),
        ("rejected", "已拒绝"), ("expired", "已失效"),
    )),
    EnumDef("return_status", "退货状态", (
        ("draft", "草稿"), ("approved", "已批准"), ("received", "已收货"),
        ("closed", "已关闭"),
    )),

    # ---- purchase --------------------------------------------------------
    EnumDef("purchase_doc_status", "采购单据状态", (
        ("draft", "草稿"), ("submitted", "已提交"), ("approved", "已批准"),
        ("ordered", "已下单"), ("partially_received", "部分到货"),
        ("received", "已到货"), ("invoiced", "已开票"), ("closed", "已关闭"),
        ("cancelled", "已取消"),
    )),
    EnumDef("receipt_status", "收货状态", (
        ("draft", "草稿"), ("posted", "已入库"), ("cancelled", "已取消"),
    )),
    EnumDef("invoice_status", "发票状态", (
        ("draft", "草稿"), ("posted", "已入账"), ("paid", "已付清"),
        ("partially_paid", "部分收付"), ("void", "已作废"),
    )),

    # ---- inventory -------------------------------------------------------
    EnumDef("move_type", "库存移动类型", (
        ("receipt", "采购入库"), ("issue", "领料出库"), ("transfer", "调拨"),
        ("adjust_in", "盘盈"), ("adjust_out", "盘亏"),
        ("production_in", "生产入库"), ("consumption", "生产耗用"),
        ("sales_out", "销售出库"), ("sales_return", "销售退回"),
        ("purchase_return", "采购退回"), ("scrap", "报废"),
    )),
    EnumDef("lot_status", "批次状态", (
        ("available", "可用"), ("quarantine", "待检"), ("blocked", "冻结"),
        ("consumed", "已用完"),
    )),
    EnumDef("count_status", "盘点状态", (
        ("draft", "草稿"), ("counting", "盘点中"), ("posted", "已过账"),
        ("cancelled", "已取消"),
    )),

    # ---- production ------------------------------------------------------
    EnumDef("prod_status", "生产订单状态", (
        ("draft", "草稿"), ("released", "已下达"), ("in_progress", "生产中"),
        ("completed", "已完工"), ("closed", "已关闭"), ("cancelled", "已取消"),
    )),
    EnumDef("plan_status", "计划状态", (
        ("draft", "草稿"), ("approved", "已批准"), ("executing", "执行中"),
        ("done", "已完成"),
    )),

    # ---- quality ---------------------------------------------------------
    EnumDef("inspection_type", "检验类型", (
        ("incoming", "来料检验"), ("process", "过程检验"), ("final", "成品检验"),
    )),
    EnumDef("inspection_result", "检验结果", (
        ("pending", "待检"), ("pass", "合格"), ("fail", "不合格"),
        ("partial", "让步接收"),
    )),
    EnumDef("ncr_disposition", "不合格处置", (
        ("rework", "返工"), ("scrap", "报废"), ("return", "退货"),
        ("use_as_is", "让步使用"), ("pending", "待定"),
    )),

    # ---- maintenance -----------------------------------------------------
    EnumDef("equipment_status", "设备状态", (
        ("running", "运行"), ("idle", "闲置"), ("maintenance", "保养中"),
        ("breakdown", "故障"), ("retired", "报废"),
    )),
    EnumDef("wo_type", "工单类型", (
        ("preventive", "预防性保养"), ("corrective", "故障维修"),
        ("inspection", "点检"), ("improvement", "改造"),
    )),
    EnumDef("wo_status", "工单状态", (
        ("draft", "草稿"), ("planned", "已计划"), ("in_progress", "执行中"),
        ("done", "已完成"), ("cancelled", "已取消"),
    )),

    # ---- finance ---------------------------------------------------------
    EnumDef("journal_status", "凭证状态", (
        ("draft", "草稿"), ("posted", "已过账"), ("void", "已作废"),
    )),
    EnumDef("payment_direction", "收付方向", (("in", "收款"), ("out", "付款"))),
    EnumDef("payment_status", "收付状态", (
        ("draft", "草稿"), ("posted", "已过账"), ("void", "已作废"),
    )),
    EnumDef("asset_status", "资产状态", (
        ("in_use", "在用"), ("idle", "闲置"), ("disposed", "已处置"),
    )),

    # ---- hr --------------------------------------------------------------
    EnumDef("employee_status", "员工状态", (
        ("active", "在职"), ("probation", "试用"), ("leave", "休假"),
        ("resigned", "离职"),
    )),
    EnumDef("attendance_type", "考勤类型", (
        ("work", "出勤"), ("leave", "请假"), ("sick", "病假"),
        ("overtime", "加班"), ("absent", "缺勤"),
    )),
    EnumDef("payroll_status", "工资单状态", (
        ("draft", "草稿"), ("confirmed", "已确认"), ("paid", "已发放"),
    )),

    # ---- workflow --------------------------------------------------------
    EnumDef("approval_status", "审批状态", (
        ("pending", "待审批"), ("approved", "已通过"), ("rejected", "已驳回"),
        ("withdrawn", "已撤回"),
    )),
    EnumDef("priority", "优先级", (("low", "低"), ("normal", "中"), ("high", "高"), ("urgent", "紧急"))),

    # ---- supply chain events --------------------------------------------
    EnumDef("severity", "严重程度", (
        ("low", "低"), ("normal", "中"), ("high", "高"), ("critical", "紧急"),
    )),
    EnumDef("disruption_status", "断供事件状态", (
        ("draft", "草稿"), ("open", "已上报"), ("assessed", "已评估"),
        ("mitigated", "已缓解"), ("closed", "已关闭"),
    )),
    EnumDef("impact_kind", "影响类型", (
        ("stock", "现有库存"), ("in_transit", "在途"),
        ("production", "生产需求"), ("sales", "销售需求"), ("summary", "净缺口"),
    )),
    EnumDef("supplier_risk", "供应商风险", (
        ("low", "低"), ("normal", "中"), ("high", "高"), ("critical", "紧急"),
    )),

    # ---- CRM -------------------------------------------------------------
    EnumDef("lead_source", "线索来源", (
        ("website", "官网"), ("referral", "转介绍"), ("exhibition", "展会"),
        ("cold_call", "陌拜"), ("partner", "渠道"), ("inbound", "主动来电"),
    )),
    EnumDef("lead_status", "线索状态", (
        ("new", "新线索"), ("contacted", "已联系"), ("qualified", "已确认"),
        ("converted", "已转化"), ("lost", "已放弃"),
    )),
    EnumDef("lead_rating", "线索评级", (
        ("hot", "热"), ("warm", "温"), ("cold", "冷"),
    )),
    EnumDef("opportunity_stage", "商机阶段", (
        ("prospecting", "初步接触"), ("qualification", "需求确认"),
        ("proposal", "方案报价"), ("negotiation", "商务谈判"),
        ("won", "赢单"), ("lost", "输单"),
    )),
    EnumDef("activity_type", "活动类型", (
        ("call", "电话"), ("visit", "拜访"), ("email", "邮件"),
        ("meeting", "会议"), ("task", "任务"),
    )),
    EnumDef("ticket_status", "工单状态", (
        ("new", "待处理"), ("in_progress", "处理中"),
        ("resolved", "已解决"), ("closed", "已关闭"),
    )),
    EnumDef("ticket_severity", "工单严重度", (
        ("low", "低"), ("normal", "中"), ("high", "高"), ("urgent", "紧急"),
    )),
    EnumDef("customer_tier", "客户等级", (
        ("key", "重点客户"), ("normal", "普通"), ("small", "小客户"),
    )),

    # ---- MES -------------------------------------------------------------
    EnumDef("downtime_reason", "停机原因", (
        ("breakdown", "设备故障"), ("setup", "换型调试"), ("material", "缺料"),
        ("quality", "质量异常"), ("planned", "计划保养"), ("other", "其他"),
    )),
    EnumDef("downtime_status", "停机状态", (
        ("open", "进行中"), ("closed", "已关闭"),
    )),
    EnumDef("mes_check_result", "过程检验结果", (
        ("pass", "合格"), ("fail", "不合格"),
    )),

    # ---- semantics / reasoning ------------------------------------------
    EnumDef("finding_status", "推断状态", (
        ("open", "待处理"), ("closed", "已关闭"),
    )),
    EnumDef("execution_status", "执行状态", (
        ("ok", "成功"), ("error", "失败"),
    )),
    EnumDef("pending_status", "待确认状态", (
        ("pending", "待确认"), ("confirmed", "已确认"),
        ("cancelled", "已取消"), ("expired", "已过期"),
    )),
    EnumDef("rule_status", "规则状态", (
        ("draft", "草稿"), ("published", "已发布"), ("retired", "已停用"),
    )),
    EnumDef("policy_scope", "数据范围", (
        ("all", "全部"), ("own", "本人"),
    )),
    EnumDef("standard_kind", "标准类型", (
        ("naming", "命名"), ("type", "类型"), ("required", "必填"), ("custom", "自定义"),
    )),
    EnumDef("quality_kind", "质量规则类型", (
        ("not_null", "非空"), ("unique", "唯一"), ("range", "范围"),
        ("regex", "正则"), ("enum", "枚举"),
    )),
    EnumDef("decision_status", "决策状态", (
        ("proposed", "已提议"), ("approved", "已批准"),
        ("rejected", "已驳回"), ("executed", "已执行"),
    )),
    EnumDef("decision_kind", "决策类型", (
        ("assess", "评估"), ("approve", "批准"), ("execute", "执行"), ("reject", "驳回"),
    )),
    EnumDef("receipt_status", "回执状态", (
        ("pending", "待确认"), ("confirmed", "已确认"), ("failed", "失败"),
    )),
    EnumDef("quality_status", "质量问题状态", (
        ("open", "待处理"), ("closed", "已关闭"),
    )),
    EnumDef("cq_status", "问题覆盖", (
        ("answered", "能答"), ("partial", "部分"), ("missing", "不能"),
    )),
    EnumDef("lineage_kind", "血缘类型", (
        ("copied", "复制"), ("derived", "计算"), ("aggregated", "汇总"),
        ("reference", "引用"),
    )),

    # ---- contract --------------------------------------------------------
    EnumDef("contract_direction", "合同方向", (
        ("sales", "销售合同"), ("purchase", "采购合同"),
    )),
    EnumDef("contract_status", "合同状态", (
        ("draft", "草稿"), ("active", "生效"), ("closed", "结束"),
    )),
    EnumDef("clause_type", "条款类型", (
        ("confidentiality", "保密"), ("ip_license", "知识产权授权"),
        ("payment", "付款"), ("delivery", "交付"), ("transfer", "转让"),
        ("termination", "终止"), ("liability", "责任"), ("other", "其他"),
    )),
    EnumDef("obligation_party", "义务方", (
        ("us", "我方"), ("them", "对方"),
    )),
    EnumDef("obligation_kind", "义务类型", (
        ("payment", "付款"), ("delivery", "交付"), ("notice", "通知"),
        ("confidentiality", "保密"),
    )),
    EnumDef("obligation_status", "义务状态", (
        ("pending", "待履行"), ("done", "已履行"), ("overdue", "已逾期"),
    )),
    EnumDef("right_kind", "权利类型", (
        ("transfer", "转让"), ("termination", "终止"),
        ("audit", "审计"), ("sublicense", "再许可"),
    )),
)

ENUM_BY_KEY = {e.key: e for e in ENUMS}
