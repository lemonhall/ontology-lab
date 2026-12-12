"""Inventory: every unit of stock is the sum of the moves that touched it.

There is no mutable "on hand" column anywhere in this schema. On-hand is a
query over the move ledger. That choice is what makes the ledger the ontology's
ground truth for physical reality.
"""

from __future__ import annotations

from ..model import Action, ActionParam, B, D, E, Entity, F, I, M, Q, R, S, T, State, Transition

MODULE_KEY = "inventory"


def register(reg) -> None:
    reg.module("inventory", "库存", "📦", "出入库流水、批次、盘点")

    reg.add(Entity(
        key="inv.move", name="库存移动", module=MODULE_KEY, table="inv_move",
        icon="🔁", display="number", numbering="SM",
        description="库存唯一真相来源。数量带符号：入库为正，出库为负。",
        fields=(
            S("number", "单号", max_len=32, readonly=True),
            D("date", "日期", required=True),
            E("type", "移动类型", "move_type", required=True, default="receipt"),
            R("item_id", "物料", "mdm.item", required=True, searchable=True),
            R("warehouse_id", "仓库", "mdm.warehouse", required=True),
            R("location_id", "库位", "mdm.location"),
            R("lot_id", "批次", "inv.lot"),
            Q("qty", "数量", required=True, help="入库为正，出库为负"),
            M("unit_cost", "单位成本", default=0),
            F("amount", "成本金额", "qty * unit_cost", type="money"),
            S("ref_type", "来源单据类型", max_len=40),
            S("ref_id", "来源单据", max_len=40),
            T("note", "备注"),
        ),
        constraints=("qty != 0",),
    ))

    reg.add(Entity(
        key="inv.lot", name="批次", module=MODULE_KEY, table="inv_lot",
        icon="🏷", display="number", numbering="LOT",
        fields=(
            S("number", "批次号", max_len=32, readonly=True),
            R("item_id", "物料", "mdm.item", required=True),
            D("mfg_date", "生产日期"),
            D("expiry_date", "失效日期"),
            S("supplier_lot", "供应商批次", max_len=40),
            E("status", "状态", "lot_status", default="available"),
            T("note", "备注"),
        ),
        actions=(
            Action(
                "block", "冻结批次", handler="inventory.lot_block",
                description="把批次状态改为冻结，出库时会被排除。",
                requires_confirmation=True,
                params=(
                    ActionParam("reason", "冻结原因", type="str", required=False),
                ),
            ),
        ),
    ))

    reg.add(Entity(
        key="inv.count", name="盘点单", module=MODULE_KEY, table="inv_count",
        icon="📊", display="number", numbering="IC",
        fields=(
            S("number", "盘点单号", max_len=32, readonly=True),
            R("warehouse_id", "仓库", "mdm.warehouse", required=True),
            D("count_date", "盘点日期", required=True),
            E("status", "状态", "count_status", default="draft"),
            T("note", "备注"),
        ),
        states=(
            State("draft", "草稿"), State("counting", "盘点中", "info"),
            State("posted", "已过账", "ok"), State("cancelled", "已取消", "bad"),
        ),
        initial_state="draft",
        transitions=(
            Transition("start", "开始盘点", "counting", ("draft",), primary=True),
            Transition("post", "盘点过账", "posted", ("counting",),
                       handler="inventory.count_post",
                       confirm="过账将按差异生成盘盈盘亏移动，是否继续？"),
            Transition("cancel", "取消", "cancelled", ("draft", "counting"), danger=True),
        ),
    ))

    reg.add(Entity(
        key="inv.count_line", name="盘点行", module=MODULE_KEY, table="inv_count_line",
        icon="·", display="line_no",
        fields=(
            R("count_id", "盘点单", "inv.count", required=True, inline=True),
            I("line_no", "行号", default=10),
            R("item_id", "物料", "mdm.item", required=True),
            R("lot_id", "批次", "inv.lot"),
            Q("system_qty", "系统数量", default=0, readonly=True),
            Q("counted_qty", "实盘数量", default=0),
            F("diff", "差异", "counted_qty - system_qty", type="qty"),
            T("note", "备注"),
        ),
    ))
