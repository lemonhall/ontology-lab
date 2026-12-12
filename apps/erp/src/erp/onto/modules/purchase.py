"""Procurement: requisition → purchase order → goods receipt → invoice → payment.

Deliberately parallel to sales: the same five shapes, mirrored. An ontology
should make that symmetry visible rather than accidental.
"""

from __future__ import annotations

from ..model import B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "purchase"


def register(reg) -> None:
    reg.module("purchase", "采购", "🛒", "请购、采购订单、到货、发票校验、退货")

    reg.add(Entity(
        key="purchase.requisition", name="请购单", module=MODULE_KEY, table="purchase_requisition",
        icon="📋", display="number", numbering="PR",
        fields=(
            S("number", "请购单号", max_len=32, readonly=True),
            S("requester", "请购人", max_len=40),
            R("department_id", "请购部门", "org.department"),
            D("request_date", "请购日期", required=True),
            D("needed_date", "需求日期"),
            M("total_amount", "预估金额", readonly=True),
            E("status", "状态", "purchase_doc_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("submitted", "已提交", "info"),
            State("approved", "已批准", "ok"), State("closed", "已关闭", "default"),
            State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("submit", "提交审批", "submitted", ("draft",), primary=True),
            Transition("approve", "批准", "approved", ("submitted",),
                       handler="purchase.requisition_approve"),
            Transition("close", "关闭", "closed", ("approved", "submitted")),
            Transition("cancel", "取消", "cancelled", ("draft",), danger=True),
        ),
    ))

    reg.add(Entity(
        key="purchase.requisition_line", name="请购行", module=MODULE_KEY, table="purchase_requisition_line",
        icon="·", display="line_no",
        fields=(
            R("requisition_id", "请购单", "purchase.requisition", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", required=True, default=1),
            M("est_price", "预估单价", default=0),
            R("suggested_supplier_id", "建议供应商", "mdm.supplier"),
            F("amount", "预估金额", "qty * est_price", type="money"),
            T("note", "备注"),
        ),
    ))

    reg.add(Entity(
        key="purchase.order", name="采购订单", module=MODULE_KEY, table="purchase_order",
        icon="📑", display="number", numbering="PO",
        fields=(
            S("number", "订单号", max_len=32, readonly=True),
            R("supplier_id", "供应商", "mdm.supplier", required=True, searchable=True),
            D("order_date", "订单日期", required=True),
            D("expected_date", "预计到货"),
            S("currency", "币种", max_len=3, default="CNY"),
            R("payment_term_id", "付款条件", "mdm.payment_term"),
            R("warehouse_id", "收货仓库", "mdm.warehouse"),
            M("total_amount", "订单金额", readonly=True),
            E("status", "状态", "purchase_doc_status", default="draft"),
            S("buyer", "采购员", max_len=40),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("submitted", "已提交", "info"),
            State("approved", "已批准", "info"), State("ordered", "已下单", "warn"),
            State("partially_received", "部分到货", "warn"),
            State("received", "已到货", "ok"), State("invoiced", "已开票", "ok"),
            State("closed", "已关闭", "default"), State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        external_states=("partially_received", "received", "invoiced"),
        transitions=(
            Transition("submit", "提交审批", "submitted", ("draft",)),
            Transition("approve", "批准", "approved", ("submitted",)),
            Transition("order", "下达供应商", "ordered", ("approved",),
                       handler="purchase.order_place", primary=True),
            Transition("close", "关闭", "closed", ("received", "invoiced")),
            Transition("cancel", "取消", "cancelled", ("draft", "submitted"), danger=True),
        ),
    ))

    reg.add(Entity(
        key="purchase.order_line", name="采购行", module=MODULE_KEY, table="purchase_order_line",
        icon="·", display="line_no",
        fields=(
            R("order_id", "采购订单", "purchase.order", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", required=True, default=1),
            M("unit_price", "单价", required=True, default=0),
            R("tax_code_id", "税码", "mdm.tax_code"),
            Q("received_qty", "已到货数量", default=0, readonly=True),
            F("amount", "金额", "qty * unit_price", type="money"),
            T("note", "备注"),
        ),
        constraints=("qty > 0",),
    ))

    reg.add(Entity(
        key="purchase.receipt", name="收货单", module=MODULE_KEY, table="purchase_receipt",
        icon="📦", display="number", numbering="GR",
        description="过账即入库：写库存移动、回写采购订单到货数量。",
        fields=(
            S("number", "收货单号", max_len=32, readonly=True),
            R("supplier_id", "供应商", "mdm.supplier", required=True),
            R("order_id", "采购订单", "purchase.order"),
            D("receipt_date", "收货日期", required=True),
            R("warehouse_id", "仓库", "mdm.warehouse", required=True),
            E("status", "状态", "posting_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("posted", "已入库", "ok"),
            State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("post", "过账入库", "posted", ("draft",),
                       handler="purchase.receipt_post", primary=True,
                       confirm="过账将增加库存并回写订单，是否继续？"),
            Transition("cancel", "取消", "cancelled", ("draft",), danger=True),
        ),
    ))

    reg.add(Entity(
        key="purchase.receipt_line", name="收货行", module=MODULE_KEY, table="purchase_receipt_line",
        icon="·", display="line_no",
        fields=(
            R("receipt_id", "收货单", "purchase.receipt", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("order_line_id", "采购行", "purchase.order_line"),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "收货数量", required=True, default=0),
            R("lot_id", "批次", "inv.lot"),
            T("note", "备注"),
        ),
        constraints=("qty > 0",),
    ))

    reg.add(Entity(
        key="purchase.invoice", name="采购发票", module=MODULE_KEY, table="purchase_invoice",
        icon="🧾", display="number", numbering="PI",
        description="三单匹配：采购订单、收货单、发票数量与金额一致性检查。",
        fields=(
            S("number", "发票号", max_len=32, readonly=True),
            R("supplier_id", "供应商", "mdm.supplier", required=True),
            R("order_id", "采购订单", "purchase.order"),
            R("receipt_id", "收货单", "purchase.receipt"),
            D("invoice_date", "开票日期", required=True),
            D("due_date", "到期日"),
            S("currency", "币种", max_len=3, default="CNY"),
            M("subtotal", "不含税金额", default=0),
            M("tax_amount", "税额", default=0),
            M("total_amount", "价税合计", default=0, readonly=True),
            M("paid_amount", "已付金额", default=0, readonly=True),
            E("status", "状态", "invoice_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("posted", "已入账", "info"),
            State("partially_paid", "部分付款", "warn"), State("paid", "已付清", "ok"),
            State("void", "已作废", "bad"),
        ),
        initial_state="draft",
        external_states=("partially_paid", "paid"),
        transitions=(
            Transition("post", "过账", "posted", ("draft",),
                       handler="purchase.invoice_post", primary=True),
            Transition("void", "作废", "void", ("draft", "posted"), danger=True,
                       handler="purchase.invoice_void"),
        ),
    ))

    reg.add(Entity(
        key="purchase.invoice_line", name="采购发票行", module=MODULE_KEY, table="purchase_invoice_line",
        icon="·", display="line_no",
        fields=(
            R("invoice_id", "采购发票", "purchase.invoice", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            Q("qty", "数量", default=1),
            M("unit_price", "单价", default=0),
            R("tax_code_id", "税码", "mdm.tax_code"),
            F("amount", "金额", "qty * unit_price", type="money"),
        ),
    ))

    reg.add(Entity(
        key="purchase.return", name="采购退货", module=MODULE_KEY, table="purchase_return",
        icon="🔙", display="number", numbering="PRT",
        fields=(
            S("number", "退货单号", max_len=32, readonly=True),
            R("supplier_id", "供应商", "mdm.supplier", required=True),
            R("receipt_id", "原收货单", "purchase.receipt"),
            R("item_id", "退货物料", "mdm.item", required=True),
            R("warehouse_id", "退货仓库", "mdm.warehouse", required=True),
            D("return_date", "退货日期", required=True),
            S("reason", "退货原因", max_len=120),
            Q("qty_total", "退货数量", default=0),
            M("amount", "退货金额", default=0),
            E("status", "状态", "return_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("approved", "已批准", "info"),
            State("received", "已出库", "ok"), State("closed", "已关闭", "default"),
        ),
        initial_state="draft",
        transitions=(
            Transition("approve", "批准退货", "approved", ("draft",), primary=True),
            Transition("ship", "退货出库", "received", ("approved",),
                       handler="purchase.return_ship"),
            Transition("close", "关闭", "closed", ("received",)),
        ),
    ))

    reg.add(Entity(
        key="doc.procurement_document", name="采购单据", module=MODULE_KEY, table="",
        abstract=True, icon="📄",
        description="请购、采购订单、收货的共同上位概念。",
        fields=(),
    ))
