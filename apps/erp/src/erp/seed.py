"""Seed a demo manufacturing company.

Everything is created through the same repository and transition engine the UI
uses, so a successful seed is also an end-to-end test of the ontology: if a ref
is wrong, an enum is missing or a posting is unbalanced, this script fails.

Run:
    uv run python -m erp.seed            # create if empty
    uv run python -m erp.seed --reset    # drop and rebuild
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from . import config
from .db import Database, from_env
from .engine import repo, service
from .engine.migrate import _fingerprint
from .engine.models import AppSetting, MODELS
from .engine.repo import OperationError
from .onto import REGISTRY
from . import flows  # noqa: F401  (registers transition handlers)

ACTOR = "seed"
TODAY = date.today()


def d(offset: int) -> date:
    return TODAY - timedelta(days=offset)


def period(months_back: int = 1) -> str:
    year, month = TODAY.year, TODAY.month - months_back
    while month <= 0:
        month += 12
        year -= 1
    return f"{year}-{month:02d}"


class Seeder:
    def __init__(self, session) -> None:
        self.s = session
        self.ids: dict[str, str] = {}

    # -- primitives --------------------------------------------------------
    def create(self, key: str, **data):
        obj = repo.create(self.s, key, data, ACTOR)
        return obj

    def transition(self, key: str, obj, event: str):
        return service.apply_transition(self.s, key, obj.id, event, ACTOR)

    def one(self, key: str, **filters):
        model = MODELS[key]
        stmt = select(model)
        for name, value in filters.items():
            stmt = stmt.where(getattr(model, name) == value)
        return self.s.execute(stmt).scalars().first()

    # -- sections ----------------------------------------------------------
    def org(self) -> None:
        company = self.create(
            "org.company", code="XAYT", name=config.COMPANY_LEGAL_NAME, short_name="雁塔精密",
            tax_id="91610113MA6U0000XX", address="西安市雁塔区丈八东路 12 号",
            phone="029-8888 0000", email="office@yanta-precision.example", currency="CNY",
            fiscal_month=1,
        )
        self.ids["company"] = company.id

        departments = {}
        for code, name in [
            ("GM", "总经理办公室"), ("SALES", "销售部"), ("PUR", "采购部"),
            ("PROD", "生产部"), ("QA", "质量部"), ("FIN", "财务部"),
            ("EAM", "设备部"), ("HR", "人力资源部"),
        ]:
            departments[code] = self.create(
                "org.department", code=code, name=name, company_id=company.id
            )
        self.ids.update({f"dept_{k}": v.id for k, v in departments.items()})

        for code, name, dept, kind in [
            ("CC-PROD1", "机加工车间", "PROD", "production"),
            ("CC-PROD2", "装配车间", "PROD", "production"),
            ("CC-QA", "质量成本", "QA", "service"),
            ("CC-SALES", "销售费用", "SALES", "sales"),
            ("CC-ADMIN", "管理费用", "GM", "admin"),
        ]:
            self.create("org.cost_center", code=code, name=name,
                        department_id=departments[dept].id, kind=kind, active=True)

        admin_role = self.create("auth.role", code="admin", name="系统管理员",
                                 permissions="*", note="全部模块")
        sales_role = self.create("auth.role", code="sales", name="销售",
                                 permissions="sales,mdm,inventory", note="销售与主数据")
        self.create("auth.role", code="purchase", name="采购",
                    permissions="purchase,mdm,inventory", note="采购与主数据")
        self.create("auth.role", code="production", name="生产",
                    permissions="production,inventory,mdm,quality,maintenance", note="生产相关")
        self.create("auth.role", code="finance", name="财务",
                    permissions="finance,mdm", note="财务相关")

        self.create("auth.user", username="admin", display_name="系统管理员",
                    role_id=admin_role.id, email="admin@yanta-precision.example", status="active")
        self.create("auth.user", username="liming", display_name="李明",
                    role_id=admin_role.id, status="active")
        self.create("auth.user", username="wangqiang", display_name="王强",
                    role_id=admin_role.id, status="active")
        self.create("auth.user", username="sales01", display_name="李明",
                    role_id=sales_role.id, status="active")
        self.create("auth.user", username="sales02", display_name="王强",
                    role_id=sales_role.id, status="active")

        self.create("auth.policy", role_id=sales_role.id, entity_key="sales.order",
                    scope="own", owner_field="salesperson")
        self.create("auth.policy", role_id=sales_role.id, entity_key="crm.opportunity",
                    scope="own", owner_field="owner")
        self.create("auth.policy", role_id=sales_role.id, entity_key="mdm.customer",
                    scope="all", hidden_fields="credit_limit")

    def master_data(self) -> None:
        uoms = {}
        for code, name, dec in [("PCS", "件", 0), ("KG", "千克", 3), ("M", "米", 2),
                                ("SET", "套", 0), ("H", "小时", 2)]:
            uoms[code] = self.create("mdm.uom", code=code, name=name, decimals=dec)
        self.ids.update({f"uom_{k}": v.id for k, v in uoms.items()})

        self.create("mdm.currency", code="CNY", name="人民币", symbol="¥", rate_to_cny=1)
        self.create("mdm.currency", code="USD", name="美元", symbol="$", rate_to_cny=Decimal("7.18"))

        vat_out = self.create("mdm.tax_code", code="VAT13", name="增值税 13%（销项）",
                              rate=13, kind="output")
        vat_in = self.create("mdm.tax_code", code="VAT13I", name="增值税 13%（进项）",
                             rate=13, kind="input")
        vat_svc = self.create("mdm.tax_code", code="VAT6", name="增值税 6%（服务）",
                              rate=6, kind="output")
        self.ids.update({"tax_out": vat_out.id, "tax_in": vat_in.id, "tax_svc": vat_svc.id})

        net30 = self.create("mdm.payment_term", code="NET30", name="月结 30 天", days=30)
        net60 = self.create("mdm.payment_term", code="NET60", name="月结 60 天", days=60)
        imm = self.create("mdm.payment_term", code="IMM", name="即期", days=0)
        self.ids.update({"pt_net30": net30.id, "pt_net60": net60.id, "pt_imm": imm.id})

        warehouses = {}
        for code, name, type_ in [("WH-RAW", "原料仓", "raw"), ("WH-FG", "成品仓", "fg"),
                                  ("WH-WIP", "在制仓", "wip"), ("WH-QC", "待检仓", "quarantine")]:
            warehouses[code] = self.create("mdm.warehouse", code=code, name=name, type=type_,
                                           manager="王强", active=True)
        self.ids.update({f"wh_{k.replace('-', '')}": v.id for k, v in warehouses.items()})

        for code, loc, zone, wh in [
            ("A-01", "钢材区", "A", "WH-RAW"), ("A-02", "铸件区", "A", "WH-RAW"),
            ("A-03", "标准件区", "A", "WH-RAW"), ("B-01", "成品区", "B", "WH-FG"),
            ("C-01", "在制品区", "C", "WH-WIP"),
        ]:
            self.create("mdm.location", warehouse_id=warehouses[wh].id, code=code, name=loc, zone=zone)

        work_centers = {}
        for code, name, dept, cap, rate in [
            ("WC-CNC", "数控加工中心", "PROD", 16, 120),
            ("WC-LATHE", "数控车床", "PROD", 16, 80),
            ("WC-ASSY", "装配线", "PROD", 8, 60),
            ("WC-PAINT", "喷涂线", "PROD", 8, 45),
            ("WC-QC", "检验台", "QA", 8, 40),
        ]:
            work_centers[code] = self.create(
                "mdm.work_center", code=code, name=name,
                department_id=self.ids[f"dept_{dept}"], capacity_hours=cap,
                cost_rate=rate, active=True,
            )
        self.ids.update({f"wc_{k.replace('-', '')}": v.id for k, v in work_centers.items()})

        # Chart of accounts
        for code, name, type_, parent in [
            ("1001", "库存现金", "asset", None), ("1002", "银行存款", "asset", None),
            ("1122", "应收账款", "asset", None), ("1221", "其他应收款", "asset", None),
            ("1403", "原材料", "asset", None), ("1405", "库存商品", "asset", None),
            ("1601", "固定资产", "asset", None), ("1602", "累计折旧", "asset", None),
            ("2202", "应付账款", "liability", None), ("2211", "应付职工薪酬", "liability", None),
            ("2221", "应交税费", "liability", None),
            ("4001", "实收资本", "equity", None), ("4104", "利润分配", "equity", None),
            ("5001", "生产成本", "cost", None), ("5101", "制造费用", "cost", None),
            ("6001", "主营业务收入", "revenue", None), ("6401", "主营业务成本", "cost", None),
            ("6601", "销售费用", "expense", None), ("6602", "管理费用", "expense", None),
            ("6603", "财务费用", "expense", None),
        ]:
            self.create("mdm.account", code=code, name=name, type=type_,
                        parent_code=parent, balance_dir="debit" if type_ in (
                            "asset", "expense", "cost") else "credit", is_leaf=True)

        items = {}
        item_rows = [
            # code, name, type, uom, spec, category, cost, price, safety, reorder, lot
            ("RM-STEEL-45", "45#优质碳素结构钢 φ80", "raw", "KG", "φ80×6000mm", "钢材", 6.5, 0, 500, 300, False),
            ("RM-CAST-01", "铸铁毛坯 HT250 壳体", "raw", "PCS", "GB-100 壳体毛坯", "铸件", 85, 0, 50, 30, True),
            ("RM-BEARING-6206", "深沟球轴承 6206", "component", "PCS", "6206-2RS", "轴承", 18, 0, 100, 60, True),
            ("RM-SEAL-35", "骨架油封 35×62×8", "component", "PCS", "NBR", "密封件", 3.2, 0, 200, 100, False),
            ("RM-BOLT-M8", "高强度螺栓 M8×30", "component", "PCS", "8.8 级", "标准件", 0.8, 0, 2000, 800, False),
            ("RM-PAINT-GY", "工业灰环氧漆", "consumable", "KG", "RAL7035", "辅料", 32, 0, 40, 20, False),
            ("SF-HOUSING-100", "齿轮箱壳体 GB-100", "wip", "PCS", "精加工壳体", "半成品", 320, 0, 10, 5, True),
            ("FG-GB-100", "齿轮箱 GB-100", "fg", "SET", "i=25 输入 1450rpm", "齿轮箱", 1250, 2350, 5, 3, True),
            ("FG-RD-50", "减速机 RD-50", "fg", "SET", "i=40 输出 36rpm", "减速机", 860, 1680, 5, 3, True),
            ("FG-FL-200", "法兰盘 FL-200", "fg", "PCS", "DN200 PN16", "法兰", 45, 96, 30, 20, True),
        ]
        for code, name, type_, uom, spec, category, cost, price, safety, reorder, lot in item_rows:
            items[code] = self.create(
                "mdm.item", code=code, name=name, type=type_, status="active",
                uom_id=uoms[uom].id, spec=spec, category=category,
                standard_cost=Decimal(str(cost)), sale_price=Decimal(str(price)),
                safety_stock=safety, reorder_point=reorder, lot_controlled=lot,
                default_warehouse_id=(warehouses["WH-FG"] if type_ == "fg" else warehouses["WH-RAW"]).id,
                tax_code_id=(vat_out if type_ in ("fg",) else vat_in).id,
                purchased=type_ in ("raw", "component", "consumable"),
                manufactured=type_ in ("fg", "wip"),
            )
        self.ids.update({f"item_{k}": v.id for k, v in items.items()})

        # BOMs
        def bom(item_code: str, version: str, lines: list[tuple[str, str, float, float]]) -> str:
            bom_row = self.create("mdm.bom", item_id=items[item_code].id, version=version,
                                  status="released", base_qty=1)
            for no, (component, qty, scrap) in enumerate(lines, start=1):
                self.create("mdm.bom_line", bom_id=bom_row.id, line_no=no * 10,
                            component_id=items[component].id, qty=Decimal(str(qty)),
                            scrap_pct=Decimal(str(scrap)))
            return bom_row.id

        self.ids["bom_housing"] = bom("SF-HOUSING-100", "V1", [
            ("RM-CAST-01", 1, 2), ("RM-BOLT-M8", 4, 1),
        ])
        self.ids["bom_gb100"] = bom("FG-GB-100", "V1", [
            ("SF-HOUSING-100", 1, 0), ("RM-BEARING-6206", 4, 0),
            ("RM-SEAL-35", 2, 2), ("RM-BOLT-M8", 12, 3), ("RM-PAINT-GY", 0.5, 5),
        ])
        self.ids["bom_rd50"] = bom("FG-RD-50", "V1", [
            ("RM-CAST-01", 1, 1), ("RM-BEARING-6206", 2, 0),
            ("RM-SEAL-35", 1, 2), ("RM-BOLT-M8", 8, 3), ("RM-PAINT-GY", 0.3, 5),
        ])
        self.ids["bom_fl200"] = bom("FG-FL-200", "V1", [
            ("RM-STEEL-45", 3.2, 5), ("RM-PAINT-GY", 0.1, 5),
        ])

        # Routings
        def routing(item_code: str, ops: list[tuple[int, str, str, float, float]]) -> str:
            routing_row = self.create("mdm.routing", item_id=items[item_code].id,
                                      version="V1", status="released")
            for seq, name, wc, setup, run in ops:
                self.create("mdm.routing_operation", routing_id=routing_row.id, seq=seq,
                            name=name, work_center_id=work_centers[wc].id,
                            setup_min=Decimal(str(setup)), run_min_per_unit=Decimal(str(run)))
            return routing_row.id

        self.ids["routing_gb100"] = routing("FG-GB-100", [
            (10, "粗加工", "WC-CNC", 30, 45), (20, "精加工", "WC-CNC", 15, 30),
            (30, "装配", "WC-ASSY", 10, 25), (40, "检验", "WC-QC", 5, 8),
            (50, "喷涂", "WC-PAINT", 10, 6),
        ])
        self.ids["routing_rd50"] = routing("FG-RD-50", [
            (10, "加工", "WC-CNC", 20, 25), (20, "装配", "WC-ASSY", 8, 18),
            (30, "检验", "WC-QC", 4, 6),
        ])
        self.ids["routing_fl200"] = routing("FG-FL-200", [
            (10, "车削", "WC-LATHE", 20, 12), (20, "检验", "WC-QC", 3, 3),
        ])

        customers = {}
        for code, name, type_, term, credit, sales, tier in [
            ("C-001", "陕西重工机械集团", "company", "NET30", 500000, "李明", "key"),
            ("C-002", "西安煤矿机械厂", "company", "NET60", 300000, "李明", "key"),
            ("C-003", "郑州中原传动设备", "dealer", "NET30", 200000, "李明", "normal"),
            ("C-004", "兰州石化装备", "oem", "NET60", 800000, "李明", "small"),
        ]:
            customers[code] = self.create(
                "mdm.customer", code=code, name=name, type=type_, tier=tier, tax_id=f"9161{code[-3:]}000000XX",
                contact="张经理", phone="139 0000 0000", email=f"{code.lower()}@customer.example",
                address="西安市雁塔区", currency="CNY",
                payment_term_id=self.ids[f"pt_{term.lower()}"], credit_limit=credit,
                salesperson=sales, active=True,
            )
        self.ids.update({f"cust_{k}": v.id for k, v in customers.items()})

        suppliers = {}
        for code, name, type_, term, lead in [
            ("S-001", "陕西龙钢材料有限公司", "material", "NET30", 5),
            ("S-002", "洛阳轴承集团", "parts", "NET30", 10),
            ("S-003", "西安精密铸造厂", "parts", "NET60", 7),
            ("S-004", "关中标准件商行", "parts", "IMM", 3),
        ]:
            suppliers[code] = self.create(
                "mdm.supplier", code=code, name=name, type=type_, tax_id=f"9161{code[-3:]}1111XX",
                contact="刘经理", phone="138 0000 0000", email=f"{code.lower()}@supplier.example",
                address="陕西省", currency="CNY",
                payment_term_id=self.ids[f"pt_{term.lower()}"], lead_time_days=lead, active=True,
            )
        self.ids.update({f"supp_{k}": v.id for k, v in suppliers.items()})

    def people(self) -> None:
        employees = {}
        for code, name, dept, position, salary in [
            ("E001", "张建国", "GM", "总经理", 30000),
            ("E002", "李明", "SALES", "销售经理", 12000),
            ("E003", "王强", "PUR", "采购主管", 11000),
            ("E004", "赵工", "PROD", "生产经理", 14000),
            ("E005", "陈静", "FIN", "会计", 10000),
            ("E006", "刘伟", "PROD", "数控操作工", 8000),
            ("E007", "马涛", "QA", "质检员", 8500),
        ]:
            employees[code] = self.create(
                "hr.employee", code=code, name=name,
                department_id=self.ids[f"dept_{dept}"], position=position,
                hire_date=d(900), status="active", salary=Decimal(str(salary)),
                phone="137 0000 0000", email=f"{code.lower()}@yanta-precision.example",
            )
        self.ids.update({f"emp_{k}": v.id for k, v in employees.items()})

        for code, manager in [("GM", "E001"), ("SALES", "E002"), ("PUR", "E003"),
                              ("PROD", "E004"), ("FIN", "E005"), ("QA", "E007")]:
            dept = self.one("org.department", code=code)
            repo.update(self.s, "org.department", dept.id,
                        {"manager_id": employees[manager].id}, ACTOR)

        self.create(
            "fin.bank_account", name="基本户", bank_name="中国银行西安雁塔支行",
            account_no="1020 0000 1111 2222", currency="CNY",
            balance=Decimal("5000000"), active=True,
        )
        self.create("fin.budget", year=TODAY.year, cost_center_id=self.one("org.cost_center", code="CC-PROD1").id,
                    account_id=self.one("mdm.account", code="5001").id, amount=Decimal("2000000"))
        self.create("fin.budget", year=TODAY.year, cost_center_id=self.one("org.cost_center", code="CC-ADMIN").id,
                    account_id=self.one("mdm.account", code="6602").id, amount=Decimal("800000"))

    def opening_journal(self) -> None:
        entries = [("1002", 5000000, 0), ("4001", 0, 5000000)]
        journal = self.create("fin.journal", date=d(120), memo="期初实收资本",
                              source_type="manual", status="posted",
                              total_debit=Decimal("5000000"), total_credit=Decimal("5000000"))
        for index, (code, debit, credit) in enumerate(entries, start=1):
            self.create("fin.journal_line", journal_id=journal.id, line_no=index * 10,
                        account_id=self.one("mdm.account", code=code).id,
                        debit=Decimal(str(debit)), credit=Decimal(str(credit)), memo="期初")

    # -- transactions ------------------------------------------------------
    def purchase(self, supplier: str, order_date: date, receipt_date: date | None,
                 invoice_date: date | None, lines: list[tuple[str, float, float]],
                 expected_date: date | None = None) -> dict:
        order = self.create(
            "purchase.order", supplier_id=self.ids[f"supp_{supplier}"],
            order_date=order_date, expected_date=expected_date or receipt_date or order_date,
            currency="CNY", payment_term_id=self.ids["pt_net30"],
            warehouse_id=self.ids["wh_WHRAW"], buyer="王强",
        )
        for index, (item, qty, price) in enumerate(lines, start=1):
            self.create("purchase.order_line", order_id=order.id, line_no=index * 10,
                        item_id=self.ids[f"item_{item}"], qty=Decimal(str(qty)),
                        unit_price=Decimal(str(price)), tax_code_id=self.ids["tax_in"])
        self.transition("purchase.order", order, "submit")
        self.transition("purchase.order", order, "approve")
        self.transition("purchase.order", order, "order")

        receipt = None
        if receipt_date:
            receipt = self.create(
                "purchase.receipt", supplier_id=order.supplier_id, order_id=order.id,
                receipt_date=receipt_date, warehouse_id=self.ids["wh_WHRAW"],
            )
            order_lines = repo.list_rows(self.s, "purchase.order_line", filters={"order_id": order.id}, per=100)[0]
            for line in order_lines:
                self.create("purchase.receipt_line", receipt_id=receipt.id,
                            line_no=line.raw["line_no"], order_line_id=line.id,
                            item_id=line.raw["item_id"], qty=line.raw["qty"])
            self.transition("purchase.receipt", receipt, "post")

        invoice = None
        if invoice_date and receipt is not None:
            invoice = self.create(
                "purchase.invoice", supplier_id=order.supplier_id, order_id=order.id,
                receipt_id=receipt.id, invoice_date=invoice_date,
                due_date=invoice_date + timedelta(days=30), currency="CNY",
            )
            order_lines = repo.list_rows(self.s, "purchase.order_line", filters={"order_id": order.id}, per=100)[0]
            for line in order_lines:
                self.create("purchase.invoice_line", invoice_id=invoice.id,
                            line_no=line.raw["line_no"], item_id=line.raw["item_id"],
                            qty=line.raw["qty"], unit_price=line.raw["unit_price"],
                            tax_code_id=self.ids["tax_in"])
            self.transition("purchase.invoice", invoice, "post")
        return {"order": order, "receipt": receipt, "invoice": invoice}

    def produce(self, item: str, qty: float, start: date, due: date, complete: bool) -> dict:
        order = self.create(
            "prod.order", item_id=self.ids[f"item_{item}"],
            qty_planned=Decimal(str(qty)), start_date=start, due_date=due,
            warehouse_id=self.ids["wh_WHFG"],
        )
        self.transition("prod.order", order, "release")
        self.transition("prod.order", order, "start")
        if complete:
            self.create("prod.report", order_id=order.id, operation_seq=10,
                        work_center_id=self.ids["wc_WCCNC"], report_date=due,
                        qty_good=Decimal(str(qty)), qty_scrap=Decimal("0"),
                        hours=Decimal(str(round(qty * 0.75, 2))), operator="刘伟")
            self.transition("prod.order", order, "complete")
        return {"order": order}

    def sell(self, customer: str, order_date: date, lines: list[tuple[str, float, float]],
             deliver_on: date | None = None, invoice_on: date | None = None,
             pay_on: date | None = None, due_days: int = 30) -> dict:
        order = self.create(
            "sales.order", customer_id=self.ids[f"cust_{customer}"],
            order_date=order_date, delivery_date=deliver_on or order_date,
            currency="CNY", payment_term_id=self.ids["pt_net30"],
            warehouse_id=self.ids["wh_WHFG"], salesperson="李明",
        )
        for index, (item, qty, price) in enumerate(lines, start=1):
            self.create("sales.order_line", order_id=order.id, line_no=index * 10,
                        item_id=self.ids[f"item_{item}"], qty=Decimal(str(qty)),
                        unit_price=Decimal(str(price)), tax_code_id=self.ids["tax_out"],
                        delivery_date=deliver_on or order_date)
        self.transition("sales.order", order, "confirm")

        delivery = None
        if deliver_on:
            delivery = self.create(
                "sales.delivery", customer_id=order.customer_id, order_id=order.id,
                delivery_date=deliver_on, warehouse_id=self.ids["wh_WHFG"],
                carrier="顺丰重货", tracking_no=f"SF{order.number[-4:]}{TODAY.strftime('%m%d')}",
            )
            order_lines = repo.list_rows(self.s, "sales.order_line",
                                         filters={"order_id": order.id}, per=100)[0]
            for line in order_lines:
                self.create("sales.delivery_line", delivery_id=delivery.id,
                            line_no=line.raw["line_no"], order_line_id=line.id,
                            item_id=line.raw["item_id"], qty=line.raw["qty"])
            self.transition("sales.delivery", delivery, "post")

        invoice = None
        if invoice_on and delivery is not None:
            invoice = self.create(
                "sales.invoice", customer_id=order.customer_id, order_id=order.id,
                delivery_id=delivery.id, invoice_date=invoice_on,
                due_date=invoice_on + timedelta(days=due_days), currency="CNY",
            )
            order_lines = repo.list_rows(self.s, "sales.order_line",
                                         filters={"order_id": order.id}, per=100)[0]
            for line in order_lines:
                self.create("sales.invoice_line", invoice_id=invoice.id,
                            line_no=line.raw["line_no"], item_id=line.raw["item_id"],
                            qty=line.raw["qty"], unit_price=line.raw["unit_price"],
                            tax_code_id=self.ids["tax_out"])
            self.transition("sales.invoice", invoice, "post")

        payment = None
        if pay_on and invoice is not None:
            payment = self.create(
                "fin.payment", direction="in", partner_type="customer",
                partner_id=order.customer_id, partner_name="客户",
                date=pay_on, amount=invoice.total_amount, method="bank",
                bank_account_id=self.one("fin.bank_account").id,
                ref_type="sales.invoice", ref_id=invoice.id,
            )
            self.transition("fin.payment", payment, "post")
        return {"order": order, "delivery": delivery, "invoice": invoice, "payment": payment}

    def supply_events(self) -> None:
        supplier = self.one("mdm.supplier", code="S-002")
        item = self.one("mdm.item", code="RM-BEARING-6206")
        event = self.create(
            "scm.disruption",
            supplier_id=supplier.id, item_id=item.id,
            qty_short=Decimal("400"), expected_date=d(-3), delay_days=10,
            severity="high",
            reason="上游轴承钢供应紧张，本批 400 件需延期 10 天。",
        )
        self.transition("scm.disruption", event, "submit")

    def quality_complaint(self) -> None:
        item = self.one("mdm.item", code="FG-GB-100")
        lot = self.s.execute(
            select(MODELS["inv.lot"]).where(MODELS["inv.lot"].item_id == item.id)
            .order_by(MODELS["inv.lot"].created_at)
        ).scalars().first()
        delivery = self.s.execute(
            select(MODELS["sales.delivery"]).order_by(MODELS["sales.delivery"].created_at)
        ).scalars().first()
        customer = self.one("mdm.customer", code="C-001")
        ncr = self.create(
            "qm.ncr", source="客户投诉", item_id=item.id,
            lot_id=lot.id if lot else None,
            customer_id=customer.id,
            delivery_id=delivery.id if delivery else None,
            qty=Decimal("2"), defect_code="D-11",
            description="客户反馈齿轮箱运行异响，疑似装配质量问题",
            disposition="pending", date=d(2), owner="马涛",
        )
        self.transition("qm.ncr", ncr, "submit")

    def crm(self) -> None:
        self.create("crm.contact", customer_id=self.ids["cust_C-001"], name="张伟",
                    title="采购经理", phone="139 1000 1000", email="zhang@c001.example",
                    is_primary=True)
        self.create("crm.contact", customer_id=self.ids["cust_C-001"], name="李娜",
                    title="技术主管", phone="139 1000 1001", is_primary=False)
        self.create("crm.contact", customer_id=self.ids["cust_C-002"], name="王强",
                    title="设备科长", phone="139 1000 1002", is_primary=True)

        def new_lead(name, source, value, rating, contact, phone):
            return self.create(
                "crm.lead", name=name, contact_name=contact, phone=phone,
                source=source, industry="装备制造", region="陕西",
                estimated_value=Decimal(str(value)), rating=rating, owner="李明",
            )

        demo_lead = new_lead("西安航天动力研究所", "exhibition", 800000, "hot", "刘总", "138 2000 2000")
        self.transition("crm.lead", demo_lead, "contact")
        self.transition("crm.lead", demo_lead, "qualify")

        converted = new_lead("宝鸡石油钢管", "referral", 300000, "warm", "赵经理", "138 2000 2001")
        self.transition("crm.lead", converted, "contact")
        self.transition("crm.lead", converted, "qualify")
        self.transition("crm.lead", converted, "convert")

        lost = new_lead("咸阳彩虹光电", "website", 150000, "cold", "陈工", "138 2000 2002")
        self.transition("crm.lead", lost, "contact")
        self.transition("crm.lead", lost, "lose")

        contacted = new_lead("渭南热力公司", "inbound", 200000, "warm", "周主任", "138 2000 2003")
        self.transition("crm.lead", contacted, "contact")

        new_lead("汉中航空零组件", "cold_call", 500000, "hot", "马总", "138 2000 2004")

        def new_opportunity(name, customer, amount, close_days=30):
            return self.create(
                "crm.opportunity", name=name, customer_id=self.ids[f"cust_{customer}"],
                amount=Decimal(str(amount)), probability=10,
                expected_close_date=TODAY + timedelta(days=close_days), owner="李明",
            )

        negotiation = new_opportunity("陕西重工 GB-100 年度框架", "C-001", 600000, 20)
        for event in ("qualify", "propose", "negotiate"):
            self.transition("crm.opportunity", negotiation, event)

        proposal = new_opportunity("西安煤矿 RD-50 替换项目", "C-002", 280000, 45)
        for event in ("qualify", "propose"):
            self.transition("crm.opportunity", proposal, event)

        won = new_opportunity("兰州石化 FL-200 备件", "C-004", 150000, -10)
        for event in ("qualify", "propose", "negotiate", "win"):
            self.transition("crm.opportunity", won, event)

        self.create("crm.activity", type="visit", subject="拜访陕西重工采购部",
                    customer_id=self.ids["cust_C-001"], due_date=d(3), done=True, owner="李明")
        self.create("crm.activity", type="call", subject="回访西安煤矿设备科",
                    customer_id=self.ids["cust_C-002"], due_date=d(-2), done=False, owner="李明")
        self.create("crm.activity", type="meeting", subject="航天动力方案评审",
                    lead_id=demo_lead.id, due_date=d(-5), done=False, owner="李明")

        urgent = self.create(
            "crm.ticket", customer_id=self.ids["cust_C-001"],
            subject="齿轮箱运行异响", description="客户反馈 GB-100 在满载时出现规律性异响",
            severity="urgent", owner="马涛", opened_at=d(3), sla_due=d(-1),
        )
        self.transition("crm.ticket", urgent, "start")

        normal = self.create(
            "crm.ticket", customer_id=self.ids["cust_C-002"],
            subject="减速机漏油", description="输出轴端面渗油",
            severity="normal", owner="马涛", opened_at=d(1), sla_due=d(-5),
        )
        self.transition("crm.ticket", normal, "start")

        smoking = self.create(
            "crm.ticket", customer_id=self.ids["cust_C-002"],
            subject="设备冒烟", description="客户反馈减速机冒烟，已紧急停机，等待处理",
            severity="normal", opened_at=date.today(), sla_due=TODAY + timedelta(days=1),
        )

        resolved = self.create(
            "crm.ticket", customer_id=self.ids["cust_C-003"],
            subject="法兰盘安装孔位偏差", description="客户反馈孔距与图纸不符",
            severity="high", owner="马涛", opened_at=d(12), sla_due=d(5),
            resolution="确认为客户图纸版本错误，已提供新版安装说明",
        )
        self.transition("crm.ticket", resolved, "start")
        self.transition("crm.ticket", resolved, "resolve")

    def mes(self) -> None:
        from datetime import datetime as _dt, time as _time
        Order = MODELS["prod.order"]
        cnc = self.one("eam.equipment", code="EQ-CNC-01")
        wc = self.one("mdm.work_center", code="WC-CNC")
        running = self.s.execute(
            select(Order).where(Order.status == "in_progress").order_by(Order.created_at)
        ).scalars().first()
        completed = self.s.execute(
            select(Order).where(Order.status == "completed").order_by(Order.created_at)
        ).scalars().first()

        today_report = self.create(
            "prod.report", order_id=running.id if running else None,
            operation_seq=10, work_center_id=wc.id, report_date=TODAY,
            qty_good=Decimal("8"), qty_scrap=Decimal("1"), hours=Decimal("6"),
            operator="王师傅",
        )
        yesterday = TODAY - timedelta(days=1)
        old_report = self.create(
            "prod.report", order_id=completed.id if completed else None,
            operation_seq=10, work_center_id=wc.id, report_date=yesterday,
            qty_good=Decimal("20"), qty_scrap=Decimal("1"), hours=Decimal("7.5"),
            operator="王师傅",
        )

        self.create(
            "mes.check", report_id=today_report.id, result="pass",
            defect_qty=Decimal("0"), inspector="马涛", checked_at=TODAY,
        )
        self.create(
            "mes.check", report_id=old_report.id, result="fail",
            defect_qty=Decimal("2"), inspector="马涛", checked_at=yesterday,
        )

        closed = self.create(
            "mes.downtime", equipment_id=cnc.id, work_center_id=wc.id,
            reason="breakdown",
            started_at=_dt.combine(yesterday, _time(14, 0)),
            ended_at=_dt.combine(yesterday, _time(14, 40)),
            minutes=40, status="closed", note="主轴报警，更换编码器",
        )
        self.create(
            "mes.downtime", equipment_id=cnc.id, work_center_id=wc.id,
            reason="breakdown",
            started_at=_dt.combine(TODAY, _time(9, 10)),
            minutes=0, status="open", note="刀库换刀失败，等待维修",
        )

    def semantics(self) -> None:
        admin = self.one("auth.user", username="admin")
        terms = [
            ("客户档案", "客户, 客户主数据, account", "销售对象的主数据", "mdm.customer", "name", ""),
            ("应收未收", "应收账款, 应收, AR", "已开票但尚未收回的金额", "sales.invoice", "total_amount", "元"),
            ("商机", "销售机会, opportunity", "有金额、阶段与赢率的机会", "crm.opportunity", "amount", "元"),
            ("停机", "设备停机, downtime", "设备或工作中心的停机事件", "mes.downtime", "minutes", "分钟"),
            ("安全库存", "库存下限", "触发补货的库存下限", "mdm.item", "safety_stock", ""),
            ("良率", "合格率, yield", "良品 /（良品 + 报废）", "prod.report", "qty_good", "%"),
            ("信用额度", "授信额度", "客户可赊销的上限", "mdm.customer", "credit_limit", "元"),
            ("批次", "lot, 批号", "可追溯到生产与采购的物料批次", "inv.lot", "number", ""),
            ("OEE", "设备综合效率", "可用率 × 性能 × 良率", "mes.downtime", "minutes", "%"),
            ("销售管道", "pipeline, 管道", "未赢单商机的加权金额", "crm.opportunity", "amount", "元"),
        ]
        for name, synonyms, definition, entity_key, field_name, unit in terms:
            self.create("meta.term", name=name, synonyms=synonyms,
                        definition=definition, entity_key=entity_key,
                        field_name=field_name, unit=unit, owner="数据治理组",
                        owner_id=admin.id if admin else None, status="published",
                        effective_from=TODAY - timedelta(days=365))

        metrics = [
            ("应收未收", "receivable", "已开票未收款合计", "Σ(发票金额 - 已收)", "元"),
            ("库存金额", "inventory_value", "现存量 × 标准成本", "Σ(现存量 × 标准成本)", "元"),
            ("按期交付率", "otif", "准时收货 / 总收货", "准时收货数 ÷ 收货单数", "%"),
            ("加权管道", "pipeline_weighted", "未赢单商机按赢率加权", "Σ(金额 × 赢率)", "元"),
            ("超期工单", "overdue_tickets", "超过 SLA 且未闭环的工单", "count(sla_due < 今天)", "个"),
        ]
        for name, code, definition, formula, unit in metrics:
            self.create("meta.metric", name=name, code=code, definition=definition,
                        formula=formula, unit=unit, owner="数据治理组")

        rules = [
            ("工单超 SLA", "crm.ticket",
             "sla_due and status in ('new','in_progress') and days_since(sla_due) > 0",
             "工单已超 SLA", "high"),
            ("客户应收超信用", "mdm.customer",
             "(related_sum('sales.invoice','customer_id','total_amount',{'status':('posted','partially_paid')})"
             " - related_sum('sales.invoice','customer_id','paid_amount',{'status':('posted','partially_paid')}))"
             " > credit_limit > 0",
             "客户应收超过信用额度", "high"),
            ("谈判商机停滞", "crm.opportunity",
             "status == 'negotiation' and days_since(updated_at) > 30",
             "谈判商机超过 30 天未更新", "normal"),
            ("停机超时", "mes.downtime",
             "status == 'open' and minutes_since(started_at) > 60",
             "停机超过 60 分钟仍未关闭", "high"),
            ("库存低于安全库存", "mdm.item",
             "safety_stock and related_sum('inv.move','item_id','qty') < safety_stock",
             "库存低于安全库存", "normal"),
        ]
        created = []
        for name, subject, condition, message, severity in rules:
            created.append(self.create(
                "meta.rule", name=name, subject=subject, condition=condition,
                message=message, severity=severity, enabled=True,
                owner_id=admin.id if admin else None, status="published",
                effective_from=TODAY - timedelta(days=30),
            ))
        for rule in created:
            try:
                service.apply_action(self.s, "meta.rule", rule.id, "run", "seed")
            except Exception:
                pass

    def contracts(self) -> None:
        admin = self.one("auth.user", username="admin")
        delivery_due = TODAY + timedelta(days=20)
        payment_due = TODAY + timedelta(days=10)
        contract = self.create(
            "contract.contract", title="西安煤矿减速机年度供货合同",
            counterparty="西安煤矿机械厂", direction="sales", status="active",
            signed_date=TODAY - timedelta(days=30),
            effective_date=TODAY - timedelta(days=30),
            expiry_date=TODAY + timedelta(days=335),
            amount=Decimal("1200000"), owner="李明",
        )
        clauses = [
            (1, "confidentiality", "未经对方书面同意，任何一方不得向第三方披露本合同及履行过程中知悉的商业秘密。"),
            (2, "ip_license", "甲方授予乙方在全球范围内不可撤销的再许可权利，乙方可自行决定再许可对象。"),
            (3, "payment", "合同生效后 10 日内支付合同总额的 50%。"),
            (4, "delivery", "乙方应于 2027 年 1 月 15 日前完成全部交付。"),
            (5, "transfer", "乙方有权在未通知甲方的情况下转让本合同项下的全部权利义务。"),
        ]
        for no, kind, text in clauses:
            self.create("contract.clause", contract_id=contract.id, clause_no=no,
                        type=kind, text=text)
        delivery = self.create(
            "contract.obligation", contract_id=contract.id, party="them",
            kind="delivery", due_date=delivery_due, status="pending",
        )
        self.create(
            "contract.obligation", contract_id=contract.id, party="us",
            kind="payment", due_date=payment_due, precondition_id=delivery.id,
            status="pending",
        )
        self.create("contract.right", contract_id=contract.id, party="them",
                    kind="transfer", allowed=True, requires_notice=False)
        self.create("contract.right", contract_id=contract.id, party="us",
                    kind="audit", allowed=True, requires_notice=True)

        rules = [
            ("合同：保密与再许可冲突", "contract.contract",
             "has_clause('confidentiality') and has_clause('ip_license') and clause_contains('ip_license', '再许可')",
             "保密条款与知识产权再许可条款冲突", "high"),
            ("合同：付款早于交付", "contract.contract",
             "obligation_due('payment') and obligation_due('delivery') and obligation_due('payment') < obligation_due('delivery')",
             "付款义务早于交付义务", "high"),
            ("合同：未通知即可转让", "contract.contract",
             "right_allows('transfer', 'them') and not right_requires_notice('transfer', 'them')",
             "对方可在未通知情况下转让合同", "high"),
        ]
        for name, subject, condition, message, severity in rules:
            self.create("meta.rule", name=name, subject=subject, condition=condition,
                        message=message, severity=severity, enabled=True,
                        owner_id=admin.id if admin else None, status="published",
                        effective_from=TODAY - timedelta(days=30))
        self.create("meta.rule", name="合同：草稿规则（待发布）",
                    subject="contract.contract",
                    condition="has_clause('confidentiality') and has_clause('transfer')",
                    message="保密与转让条款组合待评估", severity="normal",
                    enabled=True, owner_id=admin.id if admin else None,
                    status="draft", effective_from=TODAY)
        try:
            service.apply_action(self.s, "contract.contract", contract.id, "review", "seed")
        except Exception:
            pass

    def governance(self) -> None:
        admin = self.one("auth.user", username="admin")
        standards = [
            ("PII-NAME", "个人信息-姓名", "custom", "", "str", "姓名、手机、邮箱等个人信息"),
            ("MONEY", "金额字段", "type", "money", "money", "金额必须用 money 类型"),
            ("CODE", "编码命名", "naming", "^[A-Za-z0-9][A-Za-z0-9_-]*$", "str", "编码只允许字母、数字、下划线、短横线"),
            ("REQUIRED", "必填字段", "required", "", "", "关键字段必须 required"),
        ]
        for code, name, kind, pattern, applies, desc in standards:
            self.create("meta.standard", code=code, name=name, kind=kind,
                        pattern=pattern, applies_type=applies, description=desc, enabled=True)

        annotations = [
            ("mdm.customer", "name", "客户名称", "客户主数据名称", "主数据,PII", "PII-NAME"),
            ("mdm.customer", "credit_limit", "信用额度", "允许赊销上限", "金额,敏感", "MONEY"),
            ("mdm.item", "code", "物料编码", "物料唯一编码", "主数据", "CODE"),
            ("sales.order", "total_amount", "订单总额", "含税总额", "金额", "MONEY"),
            ("sales.order_line", "qty", "数量", "订单行数量", "数量", ""),
        ]
        for entity_key, field_name, alias, desc, tags, standard in annotations:
            self.create("meta.annotation", entity_key=entity_key, field_name=field_name,
                        alias=alias, description=desc, tags=tags, standard_code=standard)

        existing = {(a.entity_key, a.field_name) for a in self.s.query(MODELS["meta.annotation"]).all()}
        for entity in REGISTRY.entities.values():
            if entity.abstract:
                continue
            for field in entity.fields:
                if (entity.key, field.name) in existing:
                    continue
                tags = []
                standard = ""
                if field.type == "money":
                    tags.append("金额"); standard = "MONEY"
                elif field.type == "qty":
                    tags.append("数量")
                elif field.type in ("date", "datetime"):
                    tags.append("日期")
                if field.name in ("name", "phone", "email"):
                    tags.append("PII")
                if field.required and not standard:
                    standard = "REQUIRED"
                self.create("meta.annotation", entity_key=entity.key,
                            field_name=field.name, alias=field.label,
                            description=field.help or "",
                            tags=",".join(tags), standard_code=standard)

        lineage = [
            ("sales.order_line", "qty", "sales.order", "total_amount", "derived", "qty * price", "订单行数量参与总额计算"),
            ("sales.order_line", "price", "sales.order", "total_amount", "derived", "qty * price", "订单行单价参与总额计算"),
            ("sales.order", "total_amount", "sales.invoice", "total_amount", "copied", "total_amount", "开票金额来自订单"),
            ("sales.order", "id", "sales.delivery", "order_id", "reference", "order_id", "发货单引用订单"),
            ("purchase.order_line", "qty", "purchase.receipt_line", "qty", "copied", "qty", "收货数量来自采购行"),
            ("production.order", "qty", "inv.move", "qty", "aggregated", "sum(qty)", "完工入库数量"),
            ("crm.lead", "company", "crm.customer", "name", "copied", "company", "线索转化客户"),
            ("sales.invoice", "total_amount", "finance.journal_line", "debit", "derived", "total_amount", "应收凭证金额"),
        ]
        for source_entity, source_field, target_entity, target_field, kind, expression, desc in lineage:
            self.create("meta.lineage", source_entity=source_entity, source_field=source_field,
                        target_entity=target_entity, target_field=target_field,
                        kind=kind, expression=expression, description=desc)

        quality_rules = [
            ("客户名称非空", "mdm.customer", "name", "not_null", "", "high"),
            ("物料编码唯一", "mdm.item", "code", "unique", "", "high"),
            ("订单行数量范围", "sales.order_line", "qty", "range", "0,100000", "normal"),
            ("客户邮箱格式", "mdm.customer", "email", "regex", "^[^@]+@[^@]+$", "normal"),
        ]
        for name, entity_key, field_name, kind, params, severity in quality_rules:
            self.create("meta.quality_rule", name=name, entity_key=entity_key,
                        field_name=field_name, kind=kind, params=params,
                        severity=severity, enabled=True)

        cqs = [
            ("CQ-01", "哪些客户受断供影响？", "mdm.customer,sales.order,mdm.bom_line", "断供影响", "/demo/supply", "answered", "演示里有完整链路"),
            ("CQ-02", "这个批次流向了哪些客户？", "inv.lot,traceability,sales.delivery", "批次追溯", "/demo/quality", "answered", "追溯页可查"),
            ("CQ-03", "付款早于交付的合同有哪些？", "contract.contract,contract.obligation", "合同时间线", "/demo/contract", "answered", "规则 + 证据"),
            ("CQ-04", "某供应商断供会影响多少营收？", "mdm.supplier,mdm.bom_line,sales.order", "断供影响", "/demo/supply", "partial", "能算数量，营收影响还没算"),
            ("CQ-05", "合同转让权是否覆盖全部客户？", "contract.right,mdm.customer", "转让权", "/demo/contract", "missing", "还没有客户级覆盖分析"),
        ]
        for code, question, entities, rules, demo, status, note in cqs:
            self.create("meta.competency_question", code=code, question=question,
                        entities=entities, rules=rules, demo=demo,
                        status=status, note=note)

        snapshot = {e.key: [f.name for f in e.fields] for e in REGISTRY.entities.values()}
        self.create("meta.model_release", version=1, fingerprint=_fingerprint(),
                    summary=json.dumps(REGISTRY.summary(), ensure_ascii=False),
                    snapshot=json.dumps(snapshot, ensure_ascii=False),
                    note="初始版本", released_by="seed", released_at=datetime.now())

    def operations(self) -> None:
        # Equipment
        equipment = {}
        for code, name, model, wc, pdate in [
            ("EQ-CNC-01", "立式加工中心", "VMC850", "WC-CNC", d(1200)),
            ("EQ-CNC-02", "立式加工中心", "VMC1160", "WC-CNC", d(800)),
            ("EQ-LATHE-01", "数控车床", "CK6150", "WC-LATHE", d(1500)),
            ("EQ-ASSY-01", "装配线", "ZL-20", "WC-ASSY", d(600)),
            ("EQ-PAINT-01", "喷涂线", "PT-8", "WC-PAINT", d(400)),
        ]:
            equipment[code] = self.create(
                "eam.equipment", code=code, name=name, model=model,
                work_center_id=self.ids[f"wc_{wc.replace('-', '')}"], location="1 号车间",
                purchase_date=pdate, status="running", last_maintenance=d(60),
                next_maintenance=d(-30),
            )
        done = self.create("eam.work_order", equipment_id=equipment["EQ-CNC-01"].id,
                           type="preventive", priority="normal",
                           planned_date=d(30), description="季度保养：更换主轴油、检查导轨")
        self.transition("eam.work_order", done, "plan")
        self.transition("eam.work_order", done, "start")
        self.transition("eam.work_order", done, "finish")

        # Payroll for last month
        for code, base in [("E001", 30000), ("E002", 12000), ("E003", 11000),
                           ("E004", 14000), ("E005", 10000), ("E006", 8000), ("E007", 8500)]:
            payroll = self.create(
                "hr.payroll", employee_id=self.ids[f"emp_{code}"], period=period(1),
                base=Decimal(str(base)), allowance=Decimal(str(round(base * 0.1))),
                deduction=Decimal(str(round(base * 0.08))),
            )
            self.transition("hr.payroll", payroll, "confirm")
            if code == "E001":
                self.transition("hr.payroll", payroll, "pay")

        # Attendance sample
        for code in ("E006", "E007"):
            self.create("hr.attendance", employee_id=self.ids[f"emp_{code}"], date=d(1),
                        check_in="08:28", check_out="17:35", hours=Decimal("8.1"), type="work")


def seed(session) -> None:
    seeder = Seeder(session)

    seeder.org()
    seeder.master_data()
    seeder.people()
    seeder.opening_journal()

    # Procurement builds the raw stock.
    seeder.purchase("S-001", d(60), d(56), d(50), [
        ("RM-STEEL-45", 2000, 6.5), ("RM-CAST-01", 100, 85), ("RM-PAINT-GY", 50, 32),
    ])
    seeder.purchase("S-002", d(50), d(45), d(40), [
        ("RM-BEARING-6206", 400, 18), ("RM-SEAL-35", 200, 3.2),
        ("RM-BOLT-M8", 5000, 0.8),
    ], expected_date=d(48))
    seeder.purchase("S-003", d(20), d(15), None, [("RM-CAST-01", 200, 85)])

    # Production: housings first, then the two finished products.
    seeder.produce("SF-HOUSING-100", 30, d(35), d(32), complete=True)
    seeder.produce("FG-GB-100", 20, d(30), d(26), complete=True)
    seeder.produce("FG-RD-50", 15, d(20), d(18), complete=True)
    seeder.produce("FG-FL-200", 50, d(10), d(-5), complete=False)
    seeder.produce("FG-RD-50", 10, d(2), d(-6), complete=False)

    # Sales: one collected, one open, two confirmed, one this month.
    seeder.sell("C-001", d(28), [("FG-GB-100", 5, 2350)], d(26), d(25), d(20))
    seeder.sell("C-002", d(22), [("FG-RD-50", 10, 1680)], d(16), d(15), None, due_days=10)
    seeder.sell("C-003", d(12), [("FG-FL-200", 30, 96)], None, None, None)
    seeder.sell("C-004", d(8), [("FG-GB-100", 3, 2350)], None, None, None)
    seeder.sell("C-002", d(3), [("FG-GB-100", 2, 2350)], d(2), d(1), d(0))

    # Quotation in flight.
    quote = seeder.create("sales.quotation", customer_id=seeder.ids["cust_C-002"],
                          quote_date=d(5), requested_date=TODAY + timedelta(days=14),
                          valid_until=d(-25), currency="CNY",
                          salesperson="李明")
    seeder.create("sales.quotation_line", quotation_id=quote.id, line_no=10,
                  item_id=seeder.ids["item_FG-GB-100"], qty=Decimal("20"),
                  unit_price=Decimal("2280"), tax_code_id=seeder.ids["tax_out"])
    seeder.transition("sales.quotation", quote, "send")

    seeder.supply_events()
    seeder.quality_complaint()
    seeder.crm()

    # Quality records
    receipt_line = repo.list_rows(
        session, "purchase.receipt_line",
        filters={"item_id": seeder.ids["item_RM-BEARING-6206"]}, per=5,
    )[0][0]
    inspection = seeder.create(
        "qm.inspection", type="incoming", ref_type="purchase.receipt",
        ref_id=receipt_line.raw["receipt_id"], item_id=seeder.ids["item_RM-BEARING-6206"],
        qty=Decimal("400"), sample_size=Decimal("20"), status="pending",
        inspector="马涛", inspection_date=d(45), defect_qty=Decimal("0"),
    )
    seeder.transition("qm.inspection", inspection, "pass")

    seal_line = repo.list_rows(session, "purchase.receipt_line",
                               filters={"item_id": seeder.ids["item_RM-SEAL-35"]}, per=5)[0][0]
    failed = seeder.create(
        "qm.inspection", type="incoming", ref_type="purchase.receipt",
        ref_id=seal_line.raw["receipt_id"], item_id=seeder.ids["item_RM-SEAL-35"],
        qty=Decimal("200"), sample_size=Decimal("20"), status="pending",
        inspector="马涛", inspection_date=d(44), defect_qty=Decimal("8"),
    )
    seeder.transition("qm.inspection", failed, "fail")

    ncr = seeder.create(
        "qm.ncr", source="终检", item_id=seeder.ids["item_FG-FL-200"],
        qty=Decimal("2"), defect_code="D-07", description="法兰端面划伤",
        disposition="rework", status="draft", date=d(9), owner="赵工",
    )
    seeder.transition("qm.ncr", ncr, "submit")

    seeder.operations()
    seeder.mes()
    seeder.semantics()
    seeder.contracts()
    seeder.governance()

    # An approval waiting for a human.
    seeder.create(
        "wf.approval", doc_type="sales.order", title="C-003 法兰盘订单 8% 折让申请",
        requester="李明", approver="张建国", comment="客户年采购量达标",
    )


def main(argv: list[str]) -> int:
    reset = "--reset" in argv
    db: Database = from_env()
    if reset:
        db.drop_all()
    db.create_all()

    with db.session() as session:
        existing = session.get(AppSetting, "seeded_at")
        if existing is not None and not reset:
            print("数据库已有种子数据，跳过。使用 --reset 重建。")
            return 0
        print("开始写入演示数据……")
        try:
            seed(session)
        except Exception:
            session.rollback()
            raise
        session.add(AppSetting(key="seeded_at", value=TODAY.isoformat()))
        session.commit()

    with db.session() as session:
        counts = {}
        for key, entity in REGISTRY.entities.items():
            if entity.abstract:
                continue
            model = MODELS[key]
            counts[key] = session.execute(
                select(func.count()).select_from(model)
            ).scalar_one()
    total = sum(counts.values())
    print(f"完成：{len(counts)} 张业务表，共 {total} 条记录。")
    for module in REGISTRY.modules:
        n = sum(counts.get(k, 0) for k in module.entities)
        print(f"  {module.icon} {module.name}: {n} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
