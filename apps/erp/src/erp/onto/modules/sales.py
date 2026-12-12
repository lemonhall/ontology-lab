"""Sales: quote → order → delivery → invoice → collection.

The document chain is the point. In an ERP, a "sale" is not one record; it is a
chain of records with state, each of which moves stock or money exactly once.
"""

from __future__ import annotations

from ..model import (
    Action, ActionParam, B, D, DT, E, Entity, F, I, M, Q, R, S, T, State, Transition,
)

MODULE_KEY = "sales"


def _status(name: str = "status") -> E:
    return E(name, "状态", "sales_doc_status", default="draft")


def register(reg) -> None:
    reg.module("sales", "销售", "💼", "报价、订单、发货、开票、退货")

    reg.add(Entity(
        key="sales.quotation", name="报价单", module=MODULE_KEY, table="sales_quotation",
        icon="📝", display="number", numbering="QUO",
        fields=(
            S("number", "报价单号", max_len=32, readonly=True, list_visible=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            D("quote_date", "报价日期", required=True),
            D("requested_date", "客户要求交期"),
            D("promised_date", "承诺交期", readonly=True),
            D("valid_until", "有效期至"),
            S("currency", "币种", max_len=3, default="CNY"),
            R("payment_term_id", "付款条件", "mdm.payment_term"),
            M("total_amount", "金额合计", readonly=True),
            E("status", "状态", "quotation_status", default="draft"),
            S("salesperson", "销售员", max_len=40),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("sent", "已发送", "info"),
            State("accepted", "已接受", "ok"), State("rejected", "已拒绝", "bad"),
            State("expired", "已失效", "default"),
        ),
        initial_state="draft",
        transitions=(
            Transition("send", "发送报价", "sent", ("draft",)),
            Transition("accept", "客户接受", "accepted", ("sent",), primary=True),
            Transition("reject", "客户拒绝", "rejected", ("sent",), danger=True),
            Transition("expire", "标记失效", "expired", ("sent",)),
        ),
        actions=(
            Action(
                "promise", "测算承诺交期", handler="sales.quotation_promise",
                description="按可用量、物料齐套与产能测算可承诺交期，写回承诺交期。",
                sources=("draft", "sent"),
            ),
        ),
    ))

    reg.add(Entity(
        key="sales.quotation_line", name="报价行", module=MODULE_KEY, table="sales_quotation_line",
        icon="·", display="line_no",
        fields=(
            R("quotation_id", "报价单", "sales.quotation", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", required=True, default=1),
            M("unit_price", "单价", required=True, default=0),
            R("tax_code_id", "税码", "mdm.tax_code"),
            F("amount", "金额", "qty * unit_price", type="money"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="sales.order", name="销售订单", module=MODULE_KEY, table="sales_order",
        icon="🧾", display="number", numbering="SO",
        description="核心销售单据。确认后锁定承诺交期，发货与开票都挂在它下面。",
        fields=(
            S("number", "订单号", max_len=32, readonly=True),
            R("customer_id", "客户", "mdm.customer", required=True, searchable=True),
            D("order_date", "订单日期", required=True),
            D("delivery_date", "承诺交期"),
            S("currency", "币种", max_len=3, default="CNY"),
            R("payment_term_id", "付款条件", "mdm.payment_term"),
            R("warehouse_id", "发货仓库", "mdm.warehouse"),
            M("total_amount", "订单金额", readonly=True),
            Q("qty_total", "订单数量", readonly=True),
            E("status", "状态", "sales_doc_status", default="draft"),
            S("salesperson", "销售员", max_len=40),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("confirmed", "已确认", "info"),
            State("partially_delivered", "部分发货", "warn"),
            State("delivered", "已发货", "ok"), State("invoiced", "已开票", "ok"),
            State("closed", "已关闭", "default"), State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        external_states=("partially_delivered", "delivered", "invoiced"),
        transitions=(
            Transition("confirm", "确认订单", "confirmed", ("draft",),
                       handler="sales.order_confirm", primary=True,
                       confirm="确认后订单将进入可发货状态，是否继续？"),
            Transition("close", "关闭订单", "closed", ("delivered", "invoiced"),
                       handler="sales.order_close"),
            Transition("cancel", "取消订单", "cancelled", ("draft", "confirmed"),
                       handler="sales.order_cancel", danger=True,
                       confirm="取消后不可恢复，是否继续？"),
        ),
        actions=(
            Action(
                "recalculate", "重算金额", handler="sales.order_recalculate",
                description="按当前明细重算订单金额与数量，不改变状态。",
            ),
            Action(
                "apply_discount", "整单折扣", handler="sales.order_apply_discount",
                description="按百分比下调所有明细单价，然后重算总额。",
                sources=("draft", "confirmed"),
                params=(
                    ActionParam("pct", "折扣比例(%)", type="decimal", required=True,
                                min=0, max=50, help="0-50，例如 10 表示让价 10%"),
                ),
                confirm="折扣会直接修改明细单价，是否继续？",
            ),
        ),
    ))

    reg.add(Entity(
        key="sales.order_line", name="订单行", module=MODULE_KEY, table="sales_order_line",
        icon="·", display="line_no",
        fields=(
            R("order_id", "销售订单", "sales.order", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", required=True, default=1),
            M("unit_price", "单价", required=True, default=0),
            R("tax_code_id", "税码", "mdm.tax_code"),
            Q("shipped_qty", "已发数量", default=0, readonly=True),
            D("delivery_date", "行交期"),
            F("amount", "金额", "qty * unit_price", type="money"),
            T("note", "备注"),
        ),
        constraints=("qty > 0",),
    ))

    reg.add(Entity(
        key="sales.delivery", name="发货单", module=MODULE_KEY, table="sales_delivery",
        icon="🚚", display="number", numbering="DN",
        description="过账即出库：写库存移动、回写订单已发数量、推进订单状态。",
        fields=(
            S("number", "发货单号", max_len=32, readonly=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            R("order_id", "销售订单", "sales.order"),
            D("delivery_date", "发货日期", required=True),
            R("warehouse_id", "发货仓库", "mdm.warehouse", required=True),
            S("carrier", "承运商", max_len=40),
            S("tracking_no", "运单号", max_len=60),
            M("amount", "发货金额", readonly=True),
            E("status", "状态", "posting_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("posted", "已出库", "ok"),
            State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("post", "过账出库", "posted", ("draft",),
                       handler="sales.delivery_post", primary=True,
                       confirm="过账将减少库存并回写订单，是否继续？"),
            Transition("cancel", "取消", "cancelled", ("draft",), danger=True),
        ),
    ))

    reg.add(Entity(
        key="sales.delivery_line", name="发货行", module=MODULE_KEY, table="sales_delivery_line",
        icon="·", display="line_no",
        fields=(
            R("delivery_id", "发货单", "sales.delivery", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("order_line_id", "订单行", "sales.order_line"),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", required=True, default=0),
            R("lot_id", "批次", "inv.lot", help="过账时按先进先出自动分配"),
            T("note", "备注"),
        ),
        constraints=("qty > 0",),
    ))

    reg.add(Entity(
        key="sales.invoice", name="销售发票", module=MODULE_KEY, table="sales_invoice",
        icon="🧮", display="number", numbering="SI",
        description="过账生成应收账款凭证；收款单核销后自动变为已收清。",
        fields=(
            S("number", "发票号", max_len=32, readonly=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            R("order_id", "销售订单", "sales.order"),
            R("delivery_id", "发货单", "sales.delivery"),
            D("invoice_date", "开票日期", required=True),
            D("due_date", "到期日"),
            S("currency", "币种", max_len=3, default="CNY"),
            M("subtotal", "不含税金额", default=0),
            M("tax_amount", "税额", default=0),
            M("total_amount", "价税合计", default=0, readonly=True),
            M("paid_amount", "已收金额", default=0, readonly=True),
            E("status", "状态", "invoice_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("posted", "已入账", "info"),
            State("partially_paid", "部分收款", "warn"), State("paid", "已收清", "ok"),
            State("void", "已作废", "bad"),
        ),
        initial_state="draft",
        external_states=("partially_paid", "paid"),
        transitions=(
            Transition("post", "过账", "posted", ("draft",),
                       handler="sales.invoice_post", primary=True),
            Transition("void", "作废", "void", ("draft", "posted"), danger=True,
                       handler="sales.invoice_void", confirm="作废将冲销应收，是否继续？"),
        ),
    ))

    reg.add(Entity(
        key="sales.invoice_line", name="发票行", module=MODULE_KEY, table="sales_invoice_line",
        icon="·", display="line_no",
        fields=(
            R("invoice_id", "发票", "sales.invoice", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", default=1),
            M("unit_price", "单价", default=0),
            R("tax_code_id", "税码", "mdm.tax_code"),
            F("amount", "金额", "qty * unit_price", type="money"),
        ),
    ))

    reg.add(Entity(
        key="sales.return", name="销售退货", module=MODULE_KEY, table="sales_return",
        icon="↩️", display="number", numbering="SR",
        fields=(
            S("number", "退货单号", max_len=32, readonly=True),
            R("customer_id", "客户", "mdm.customer", required=True),
            R("delivery_id", "原发货单", "sales.delivery"),
            R("item_id", "退货物料", "mdm.item", required=True),
            R("warehouse_id", "退货仓库", "mdm.warehouse", required=True),
            D("return_date", "退货日期", required=True),
            S("reason", "退货原因", max_len=120),
            Q("qty_total", "退货数量", default=0),
            M("amount", "退货金额", default=0),
            B("restock", "是否重新入库", default=True),
            E("status", "状态", "return_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("approved", "已批准", "info"),
            State("received", "已入库", "ok"), State("closed", "已关闭", "default"),
        ),
        initial_state="draft",
        transitions=(
            Transition("approve", "批准退货", "approved", ("draft",), primary=True),
            Transition("receive", "收货入库", "received", ("approved",),
                       handler="sales.return_receive"),
            Transition("close", "关闭", "closed", ("received",)),
        ),
    ))

    reg.add(Entity(
        key="doc.sales_document", name="销售单据", module=MODULE_KEY, table="",
        abstract=True, icon="📄",
        description="报价、订单、发货、发票、退货的共同上位概念。",
        fields=(),
    ))
