"""Demo: one customer order through sales, inventory, finance."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo
from .engine.models import MODELS
from .onto import REGISTRY

TITLE = "一张订单，走完销售、库存、财务"
SUBTITLE = "同一个客户、同一张订单，穿过四个模块；每一步都看得见单据和金额。"
STEPS = ["开场", "客户下单", "订单确认", "发货", "开票", "收款", "凭证", "一图总结"]
TOTAL = 7


def goto(session, step: int) -> dict:
    step = max(0, min(int(step), TOTAL))
    Order = MODELS["sales.order"]
    Delivery = MODELS["sales.delivery"]
    Invoice = MODELS["sales.invoice"]
    Payment = MODELS["fin.payment"]
    Journal = MODELS["fin.journal"]
    refs = repo.RefIndex(session)

    orders = list(session.execute(select(Order).order_by(Order.created_at)).scalars())
    order = next((o for o in orders if session.execute(
        select(Invoice).where(Invoice.order_id == o.id)
    ).scalars().first()), orders[0] if orders else None)
    customer = session.get(MODELS["mdm.customer"], order.customer_id) if order else None
    delivery = session.execute(
        select(Delivery).where(Delivery.order_id == order.id)
    ).scalars().first() if order else None
    invoice = session.execute(
        select(Invoice).where(Invoice.order_id == order.id)
    ).scalars().first() if order else None
    payment = session.execute(
        select(Payment).where(Payment.ref_id == (invoice.id if invoice else ""))
    ).scalars().first() if invoice else None
    journal = session.execute(
        select(Journal).where(Journal.source_id == (invoice.id if invoice else ""))
    ).scalars().first() if invoice else None
    lines = list(session.execute(
        select(MODELS["sales.order_line"]).where(
            MODELS["sales.order_line"].order_id == order.id
        )
    ).scalars()) if order else []

    status_label = {"draft": "草稿", "confirmed": "已确认", "delivered": "已发货",
                    "invoiced": "已开票", "paid": "已收款", "closed": "已关闭"}
    payload = {
        "step": step, "total": TOTAL, "title": "", "lead": "",
        "tool": None, "ontology": "", "note": "",
        "order": order, "customer": customer, "delivery": delivery,
        "invoice": invoice, "payment": payment, "journal": journal,
        "lines": lines,
    }

    if step == 0:
        payload.update(
            title="一张订单，走完四个模块",
            lead="同一张订单，在销售、库存、财务里是同一个对象，不是一个系统的单据号。",
            note="每一步显示真实单据号与金额。",
        )
    elif step == 1:
        payload.update(
            title="第 1 步：客户下单",
            lead=f"{customer.name if customer else ''} 下了 {order.number}，金额 {order.total_amount:,.2f}。",
            ontology="sales.order + order_line + customer",
            note=f"{len(lines)} 行明细。",
        )
    elif step == 2:
        payload.update(
            title="第 2 步：订单状态",
            lead=f"这张订单已经走到「{status_label.get(order.status, order.status)}」，承诺交期 {order.delivery_date}。",
            ontology="Transition：draft → confirmed",
            note="确认动作留下执行事件与审计。",
        )
    elif step == 3:
        payload.update(
            title="第 3 步：发货",
            lead=(f"发货单 {delivery.number}，金额 {delivery.amount:,.2f}。" if delivery
                  else "还没有发货单。"),
            ontology="sales.delivery.order_id → sales.order",
            note="库存移动挂在发货单上，库存 = 移动流水之和。",
        )
    elif step == 4:
        payload.update(
            title="第 4 步：开票",
            lead=(f"发票 {invoice.number}，金额 {invoice.total_amount:,.2f}，到期 {invoice.due_date}。"
                  if invoice else "还没有发票。"),
            ontology="sales.invoice.order_id → sales.order",
            note="发票金额来自订单，不是重新算的。",
        )
    elif step == 5:
        payload.update(
            title="第 5 步：收款",
            lead=(f"收款单 {payment.number}，金额 {payment.amount:,.2f}。" if payment
                  else "还没有收款单，形成应收。"),
            ontology="fin.payment.ref_id → sales.invoice",
            note="收款写回发票的 paid_amount。",
        )
    elif step == 6:
        payload.update(
            title="第 6 步：凭证",
            lead=(f"凭证 {journal.number}，借 {journal.total_debit:,.2f} / 贷 {journal.total_credit:,.2f}。"
                  if journal else "还没有凭证。"),
            ontology="fin.journal.source_id → sales.invoice",
            note="借贷平衡是硬约束。",
        )
    else:
        payload.update(
            title="第 7 步：一图总结",
            lead="客户 → 订单 → 发货 → 发票 → 收款 → 凭证，一条链上的同一个对象。",
            ontology="跨模块主线：同一个 order_id 贯穿到底",
            note="KPI 与回执见页面顶部。",
        )
    return payload
