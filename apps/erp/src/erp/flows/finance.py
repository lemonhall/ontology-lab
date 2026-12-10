"""Finance flows: posting, voiding, and invoice settlement."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..engine.repo import OperationError
from ..engine.service import handler
from .common import ACCOUNTS, lines_of, post_journal

CENT = Decimal("0.01")


@handler("finance.journal_post")
def journal_post(ctx) -> None:
    journal = ctx.row
    lines = lines_of(ctx.session, "fin.journal_line", "journal_id", journal.id)
    if not lines:
        raise OperationError("凭证没有分录")
    debit = sum((Decimal(str(l.debit or 0)) for l in lines), Decimal("0"))
    credit = sum((Decimal(str(l.credit or 0)) for l in lines), Decimal("0"))
    if debit != credit:
        raise OperationError(f"借贷不平：借 {debit} / 贷 {credit}")
    if debit == 0:
        raise OperationError("凭证金额为零")
    journal.total_debit = debit
    journal.total_credit = credit


@handler("finance.journal_void")
def journal_void(ctx) -> None:
    # Balances only count posted journals, so voiding is enough to exclude it.
    pass


def _invoice_of(ctx, payment):
    key = payment.ref_type or ""
    if key not in ("sales.invoice", "purchase.invoice"):
        raise OperationError("收付款单必须关联一张销售发票或采购发票")
    invoice = ctx.get(key, payment.ref_id)
    if invoice is None:
        raise OperationError("找不到要核销的发票")
    return invoice


@handler("finance.payment_post")
def payment_post(ctx) -> None:
    payment = ctx.row
    amount = Decimal(str(payment.amount or 0))
    if amount <= 0:
        raise OperationError("收付款金额必须大于 0")

    invoice = _invoice_of(ctx, payment)
    outstanding = Decimal(str(invoice.total_amount or 0)) - Decimal(str(invoice.paid_amount or 0))
    if amount > outstanding + CENT:
        raise OperationError(f"核销金额 {amount:,.2f} 超过发票未结金额 {outstanding:,.2f}")

    new_paid = Decimal(str(invoice.paid_amount or 0)) + amount
    invoice.paid_amount = new_paid
    total = Decimal(str(invoice.total_amount or 0))
    invoice.status = "paid" if new_paid >= total - CENT else "partially_paid"

    if payment.direction == "in":
        lines = [(ACCOUNTS["bank"], amount, 0), (ACCOUNTS["ar"], 0, amount)]
    else:
        lines = [(ACCOUNTS["ap"], amount, 0), (ACCOUNTS["bank"], 0, amount)]

    post_journal(
        ctx,
        date=payment.date or date.today(),
        memo=f"{'收款' if payment.direction == 'in' else '付款'} {payment.number} / {invoice.number}",
        source_type="fin.payment",
        source_id=payment.id,
        lines=lines,
    )

    bank = ctx.get("fin.bank_account", payment.bank_account_id) if payment.bank_account_id else None
    if bank is not None:
        delta = amount if payment.direction == "in" else -amount
        bank.balance = Decimal(str(bank.balance or 0)) + delta


@handler("finance.payment_void")
def payment_void(ctx) -> None:
    payment = ctx.row
    if payment.status != "posted":
        return
    amount = Decimal(str(payment.amount or 0))
    invoice = _invoice_of(ctx, payment)
    paid = Decimal(str(invoice.paid_amount or 0)) - amount
    invoice.paid_amount = max(paid, Decimal("0"))
    total = Decimal(str(invoice.total_amount or 0))
    if invoice.paid_amount <= 0:
        invoice.status = "posted"
    elif invoice.paid_amount >= total - CENT:
        invoice.status = "paid"
    else:
        invoice.status = "partially_paid"

    if payment.direction == "in":
        lines = [(ACCOUNTS["ar"], amount, 0), (ACCOUNTS["bank"], 0, amount)]
    else:
        lines = [(ACCOUNTS["bank"], amount, 0), (ACCOUNTS["ap"], 0, amount)]
    post_journal(
        ctx,
        date=date.today(),
        memo=f"作废收付款 {payment.number}",
        source_type="fin.payment",
        source_id=payment.id,
        lines=lines,
    )

    bank = ctx.get("fin.bank_account", payment.bank_account_id) if payment.bank_account_id else None
    if bank is not None:
        delta = -amount if payment.direction == "in" else amount
        bank.balance = Decimal(str(bank.balance or 0)) + delta
