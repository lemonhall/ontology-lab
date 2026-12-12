"""Document flows. Importing this package registers every handler."""

from __future__ import annotations

from . import contract, crm, finance, inventory, mes, meta, misc, production, purchase, quality, sales, scm  # noqa: F401
from .common import ACCOUNTS, post_journal, stock_move  # noqa: F401

__all__ = ["ACCOUNTS", "post_journal", "stock_move"]
