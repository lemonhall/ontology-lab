"""Shared posting helpers used by every document flow."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..engine import repo
from ..engine.models import MODELS, model
from ..engine.repo import OperationError

# Chart of accounts (Chinese standard-ish). Seeds create exactly these.
ACCOUNTS = {
    "cash": "1001",
    "bank": "1002",
    "ar": "1122",
    "other_ar": "1221",
    "raw": "1403",
    "fg": "1405",
    "fa": "1601",
    "acc_dep": "1602",
    "ap": "2202",
    "salary": "2211",
    "tax": "2221",
    "capital": "4001",
    "retained": "4104",
    "cost": "5001",
    "overhead": "5101",
    "revenue": "6001",
    "cogs": "6401",
    "selling": "6601",
    "admin": "6602",
    "finance": "6603",
}

CENT = Decimal("0.01")


def account(session, code: str):
    m = model("mdm.account")
    row = session.execute(select(m).where(m.code == code)).scalar_one_or_none()
    if row is None:
        raise OperationError(f"缺少会计科目 {code}，请先执行数据初始化")
    return row


def post_journal(ctx, *, date, memo: str, source_type: str, source_id: str, lines) -> object | None:
    """Post a balanced journal. ``lines`` is an iterable of (account_code, debit, credit)."""
    entries = []
    total_debit = Decimal("0")
    total_credit = Decimal("0")
    for code, debit, credit in lines:
        d = Decimal(str(debit or 0)).quantize(CENT)
        c = Decimal(str(credit or 0)).quantize(CENT)
        if d == 0 and c == 0:
            continue
        entries.append((account(ctx.session, code), d, c))
        total_debit += d
        total_credit += c
    if not entries:
        return None
    if total_debit != total_credit:
        raise OperationError(f"凭证借贷不平：借 {total_debit} / 贷 {total_credit}")

    journal = ctx.create(
        "fin.journal",
        date=date,
        memo=memo,
        source_type=source_type,
        source_id=source_id,
        total_debit=total_debit,
        total_credit=total_credit,
        status="posted",
        note="由单据流转自动生成",
    )
    for index, (acc, d, c) in enumerate(entries, start=1):
        ctx.create(
            "fin.journal_line",
            journal_id=journal.id,
            line_no=index * 10,
            account_id=acc.id,
            debit=d,
            credit=c,
            memo=memo,
        )
    return journal


def stock_move(ctx, *, date, kind: str, item_id: str, warehouse_id: str, qty, unit_cost=None,
               ref_type: str = "", ref_id: str = "", lot_id: str | None = None, note: str = ""):
    item = repo.get(ctx.session, "mdm.item", item_id)
    if item is None:
        raise OperationError("物料不存在")
    cost = unit_cost if unit_cost is not None else (item.standard_cost or 0)
    return ctx.create(
        "inv.move",
        date=date,
        type=kind,
        item_id=item_id,
        warehouse_id=warehouse_id,
        qty=qty,
        unit_cost=cost,
        ref_type=ref_type,
        ref_id=ref_id,
        lot_id=lot_id,
        note=note,
    )


def require_stock(session, item_id: str, warehouse_id: str, qty: Decimal) -> None:
    on_hand = repo.stock_on_hand(session, item_id, warehouse_id)
    if on_hand < qty:
        item = repo.get(session, "mdm.item", item_id)
        code = getattr(item, "code", "?")
        raise OperationError(f"{code} 库存不足：现有 {on_hand}，需要 {qty}")


def tax_rate(session, tax_code_id: str | None) -> Decimal:
    if not tax_code_id:
        return Decimal("0")
    row = repo.get(session, "mdm.tax_code", tax_code_id)
    return Decimal(str(row.rate or 0)) if row else Decimal("0")


def inventory_account(item) -> str:
    """Which stock account an item lands in."""
    return ACCOUNTS["fg"] if getattr(item, "type", "") in ("fg", "wip") else ACCOUNTS["raw"]


def lines_of(session, key: str, field: str, ident: str) -> list:
    model = MODELS[key]
    stmt = select(model).where(getattr(model, field) == ident)
    if hasattr(model, "line_no"):
        stmt = stmt.order_by(model.line_no.asc())
    return list(session.execute(stmt).scalars().all())


def today() -> date:
    return date.today()
