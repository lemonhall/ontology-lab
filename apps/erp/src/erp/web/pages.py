"""Dashboard, reports, MRP and the ontology browser."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import func, select

from .. import config
from ..engine import repo
from ..engine.models import MODELS
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()

D = Decimal


def _dec(value) -> Decimal:
    return Decimal(str(value or 0))


def _money(value) -> str:
    return f"{_dec(value):,.2f}"


def _month_key(d: date) -> str:
    return d.strftime("%Y-%m")


def _last_months(n: int) -> list[str]:
    today = date.today()
    out = []
    year, month = today.year, today.month
    for _ in range(n):
        out.append(f"{year}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return list(reversed(out))


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------

@router.get("/")
def dashboard(request: Request, session=Depends(db_session), user=Depends(current_user)):
    today = date.today()
    month_start = today.replace(day=1)

    Invoice = MODELS["sales.invoice"]
    invoices = list(session.execute(select(Invoice)).scalars())
    active = [i for i in invoices if i.status in ("posted", "partially_paid", "paid")]
    month_sales = sum((_dec(i.total_amount) for i in active
                       if i.invoice_date and i.invoice_date >= month_start), D(0))
    open_ar = sum((_dec(i.total_amount) - _dec(i.paid_amount) for i in invoices
                   if i.status in ("posted", "partially_paid")), D(0))

    Item = MODELS["mdm.item"]
    items = list(session.execute(select(Item)).scalars())
    stock_value = D(0)
    low_stock = []
    for item in items:
        qty = repo.stock_on_hand(session, item.id)
        stock_value += qty * _dec(item.standard_cost)
        if (item.reorder_point or 0) > 0 and qty < _dec(item.reorder_point):
            low_stock.append({
                "id": item.id, "code": item.code, "name": item.name,
                "on_hand": f"{qty:,.3f}", "reorder_point": f"{_dec(item.reorder_point):,.0f}",
                "safety_stock": f"{_dec(item.safety_stock):,.0f}",
            })

    overdue = [
        {"id": i.id, "number": i.number, "due": i.due_date, "amount": _dec(i.total_amount) - _dec(i.paid_amount)}
        for i in invoices
        if i.status in ("posted", "partially_paid") and i.due_date and i.due_date < today
    ]
    overdue_total = _money(sum((o["amount"] for o in overdue), D(0)))

    Approval = MODELS["wf.approval"]
    pending = list(session.execute(
        select(Approval).where(Approval.status == "pending")
    ).scalars())

    Order = MODELS["prod.order"]
    prod_orders_all = list(session.execute(select(Order)).scalars())
    wip_count = sum(1 for o in prod_orders_all if o.status in ("released", "in_progress"))

    months = _last_months(6)
    monthly = {m: D(0) for m in months}
    for inv in active:
        if inv.invoice_date:
            key = _month_key(inv.invoice_date)
            if key in monthly:
                monthly[key] += _dec(inv.total_amount)
    top = max(monthly.values()) if monthly else D(0)
    chart = [
        {
            "label": m[5:] + "月",
            "short": (f"{monthly[m] / 10000:,.0f}万" if monthly[m] else ""),
            "pct": max(2, float(monthly[m] / top * 100)) if top else 2,
        }
        for m in months
    ]

    recent_orders = repo.list_rows(session, "sales.order", per=6)[0]
    prod_rows = repo.list_rows(session, "prod.order", per=6)[0]

    kpis = [
        {"label": "本月开票额", "value": f"¥{_money(month_sales)}", "hint": "已过账销售发票", "tone": "ok"},
        {"label": "未结应收", "value": f"¥{_money(open_ar)}", "hint": f"{len(overdue)} 张逾期", "tone": "warn" if overdue else "default"},
        {"label": "库存总值", "value": f"¥{_money(stock_value)}", "hint": "按标准成本计价", "tone": "default"},
        {"label": "在制工单", "value": str(wip_count), "hint": f"待审批 {len(pending)} 条", "tone": "default"},
    ]

    return render(
        request, session, "dashboard.html",
        today_text=today.isoformat(), kpis=kpis, chart=chart,
        low_stock=low_stock, overdue=overdue, overdue_total=overdue_total,
        pending=pending, wip_count=wip_count,
        recent_orders=recent_orders, prod_orders=prod_rows,
    )


# ---------------------------------------------------------------------------
# reports
# ---------------------------------------------------------------------------

@router.get("/reports")
def reports_index(request: Request, session=Depends(db_session), user=Depends(current_user)):
    return render(request, session, "reports.html")


def _invoice_stats(session):
    Invoice = MODELS["sales.invoice"]
    invoices = list(session.execute(select(Invoice)).scalars())
    active = [i for i in invoices if i.status in ("posted", "partially_paid", "paid")]
    return invoices, active


@router.get("/reports/sales")
def report_sales(request: Request, session=Depends(db_session), user=Depends(current_user)):
    invoices, active = _invoice_stats(session)

    Customer = MODELS["mdm.customer"]
    customers = {c.id: c for c in session.execute(select(Customer)).scalars()}
    by_customer = defaultdict(lambda: {"total": D(0), "count": 0, "open": D(0)})
    for inv in active:
        entry = by_customer[inv.customer_id]
        entry["total"] += _dec(inv.total_amount)
        entry["count"] += 1
        entry["open"] += _dec(inv.total_amount) - _dec(inv.paid_amount)
    customer_rows = sorted(
        [
            {"name": customers[cid].name if cid in customers else cid,
             "total": _money(v["total"]), "count": v["count"], "open": _money(v["open"])}
            for cid, v in by_customer.items()
        ],
        key=lambda r: r["total"], reverse=True,
    )

    InvoiceLine = MODELS["sales.invoice_line"]
    Item = MODELS["mdm.item"]
    items = {i.id: i for i in session.execute(select(Item)).scalars()}
    active_ids = {i.id for i in active}
    lines = list(session.execute(select(InvoiceLine)).scalars())
    by_item = defaultdict(lambda: {"qty": D(0), "amount": D(0)})
    for line in lines:
        if line.invoice_id not in active_ids:
            continue
        entry = by_item[line.item_id]
        entry["qty"] += _dec(line.qty)
        entry["amount"] += _dec(line.qty) * _dec(line.unit_price)
    item_rows = sorted(
        [
            {"code": items[i].code if i in items else "?", "name": items[i].name if i in items else i,
             "qty": f"{v['qty']:,.0f}", "amount": _money(v["amount"])}
            for i, v in by_item.items()
        ],
        key=lambda r: r["amount"], reverse=True,
    )

    months = _last_months(6)
    monthly = {m: D(0) for m in months}
    for inv in active:
        if inv.invoice_date and _month_key(inv.invoice_date) in monthly:
            monthly[_month_key(inv.invoice_date)] += _dec(inv.total_amount)
    month_rows = [{"label": m, "amount": _money(monthly[m])} for m in months]

    total = sum((_dec(i.total_amount) for i in active), D(0))
    collected = sum((_dec(i.paid_amount) for i in active), D(0))

    return render(
        request, session, "report_sales.html",
        customer_rows=customer_rows, item_rows=item_rows, month_rows=month_rows,
        total=_money(total), collected=_money(collected),
        open_amount=_money(total - collected),
        invoice_count=len(invoices),
    )


@router.get("/reports/purchase")
def report_purchase(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Invoice = MODELS["purchase.invoice"]
    Supplier = MODELS["mdm.supplier"]
    suppliers = {s.id: s for s in session.execute(select(Supplier)).scalars()}
    invoices = list(session.execute(select(Invoice)).scalars())
    active = [i for i in invoices if i.status in ("posted", "partially_paid", "paid")]

    by_supplier = defaultdict(lambda: {"total": D(0), "count": 0})
    for inv in active:
        entry = by_supplier[inv.supplier_id]
        entry["total"] += _dec(inv.total_amount)
        entry["count"] += 1
    supplier_rows = sorted(
        [{"name": suppliers[sid].name if sid in suppliers else sid,
          "total": _money(v["total"]), "count": v["count"]}
         for sid, v in by_supplier.items()],
        key=lambda r: r["total"], reverse=True,
    )

    Item = MODELS["mdm.item"]
    items = {i.id: i for i in session.execute(select(Item)).scalars()}
    Line = MODELS["purchase.invoice_line"]
    active_ids = {i.id for i in active}
    by_item = defaultdict(lambda: {"qty": D(0), "amount": D(0)})
    for line in session.execute(select(Line)).scalars():
        if line.invoice_id not in active_ids:
            continue
        entry = by_item[line.item_id]
        entry["qty"] += _dec(line.qty)
        entry["amount"] += _dec(line.qty) * _dec(line.unit_price)
    item_rows = [{"code": items[i].code if i in items else "?",
                  "name": items[i].name if i in items else i,
                  "qty": f"{v['qty']:,.0f}", "amount": _money(v["amount"])}
                 for i, v in by_item.items()]

    return render(
        request, session, "report_purchase.html",
        supplier_rows=supplier_rows, item_rows=item_rows,
        total=_money(sum((_dec(i.total_amount) for i in active), D(0))),
        open_amount=_money(sum((_dec(i.total_amount) - _dec(i.paid_amount) for i in active), D(0))),
    )


@router.get("/reports/inventory")
def report_inventory(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Item = MODELS["mdm.item"]
    Warehouse = MODELS["mdm.warehouse"]
    Move = MODELS["inv.move"]
    warehouses = {w.id: w for w in session.execute(select(Warehouse)).scalars()}
    items = list(session.execute(select(Item)).scalars())

    by_warehouse = defaultdict(lambda: D(0))
    by_item = []
    for item in items:
        qty = repo.stock_on_hand(session, item.id)
        if qty == 0:
            continue
        value = qty * _dec(item.standard_cost)
        by_item.append({
            "id": item.id, "code": item.code, "name": item.name,
            "qty": f"{qty:,.3f}", "cost": _money(item.standard_cost), "value": _money(value),
        })
    for move in session.execute(select(Move)).scalars():
        by_warehouse[move.warehouse_id] += _dec(move.qty) * _dec(move.unit_cost)

    by_item.sort(key=lambda r: r["value"], reverse=True)
    warehouse_rows = [{"name": warehouses[w].name if w in warehouses else w,
                       "value": _money(v)} for w, v in by_warehouse.items()]

    low = []
    for item in items:
        qty = repo.stock_on_hand(session, item.id)
        if (item.reorder_point or 0) > 0 and qty < _dec(item.reorder_point):
            low.append({"code": item.code, "name": item.name, "qty": f"{qty:,.3f}",
                        "reorder": f"{_dec(item.reorder_point):,.0f}",
                        "safety": f"{_dec(item.safety_stock):,.0f}"})

    return render(
        request, session, "report_inventory.html",
        item_rows=by_item, warehouse_rows=warehouse_rows, low=low,
        total=_money(sum((_dec(r["value"].replace(",", "")) for r in by_item), D(0))),
    )


@router.get("/reports/finance")
def report_finance(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Account = MODELS["mdm.account"]
    JournalLine = MODELS["fin.journal_line"]
    Journal = MODELS["fin.journal"]

    accounts = {a.id: a for a in session.execute(select(Account)).scalars()}
    rows = session.execute(
        select(JournalLine.account_id, func.sum(JournalLine.debit), func.sum(JournalLine.credit))
        .join(Journal, JournalLine.journal_id == Journal.id)
        .where(Journal.status == "posted")
        .group_by(JournalLine.account_id)
    ).all()

    trial = []
    totals = {"debit": D(0), "credit": D(0)}
    revenue = D(0)
    cost = D(0)
    expense = D(0)
    for account_id, debit, credit in rows:
        acc = accounts.get(account_id)
        if acc is None:
            continue
        d = _dec(debit)
        c = _dec(credit)
        totals["debit"] += d
        totals["credit"] += c
        trial.append({
            "code": acc.code, "name": acc.name, "type": acc.type,
            "debit": _money(d), "credit": _money(c),
            "balance": _money(d - c),
        })
        if acc.type == "revenue":
            revenue += c - d
        elif acc.type == "cost":
            cost += d - c
        elif acc.type == "expense":
            expense += d - c

    trial.sort(key=lambda r: r["code"])
    gross = revenue - cost
    net = gross - expense

    AR = MODELS["sales.invoice"]
    AP = MODELS["purchase.invoice"]
    ar_open = sum((_dec(i.total_amount) - _dec(i.paid_amount)
                   for i in session.execute(select(AR)).scalars()
                   if i.status in ("posted", "partially_paid")), D(0))
    ap_open = sum((_dec(i.total_amount) - _dec(i.paid_amount)
                   for i in session.execute(select(AP)).scalars()
                   if i.status in ("posted", "partially_paid")), D(0))

    return render(
        request, session, "report_finance.html",
        trial=trial, totals={"debit": _money(totals["debit"]), "credit": _money(totals["credit"])},
        pl=[
            {"label": "营业收入", "value": _money(revenue)},
            {"label": "营业成本", "value": _money(cost)},
            {"label": "毛利", "value": _money(gross), "strong": True},
            {"label": "期间费用", "value": _money(expense)},
            {"label": "利润总额", "value": _money(net), "strong": True},
        ],
        ar_open=_money(ar_open), ap_open=_money(ap_open),
    )


@router.get("/reports/production")
def report_production(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Order = MODELS["prod.order"]
    Item = MODELS["mdm.item"]
    items = {i.id: i for i in session.execute(select(Item)).scalars()}
    orders = list(session.execute(select(Order)).scalars())

    by_status = defaultdict(int)
    for order in orders:
        by_status[order.status] += 1

    rows = []
    for order in sorted(orders, key=lambda o: o.created_at, reverse=True):
        planned = _dec(order.qty_planned)
        done = _dec(order.qty_completed)
        rows.append({
            "id": order.id, "number": order.number,
            "item": items[order.item_id].name if order.item_id in items else "?",
            "planned": f"{planned:,.0f}", "done": f"{done:,.0f}",
            "progress": f"{min(100, float(done / planned * 100)):.0f}%" if planned else "0%",
            "cost": _money(order.actual_cost),
            "status": order.status,
        })

    return render(
        request, session, "report_production.html",
        rows=rows, by_status=dict(by_status),
        total=len(orders),
        completed=by_status.get("completed", 0),
    )


# ---------------------------------------------------------------------------
# MRP
# ---------------------------------------------------------------------------

@router.get("/mrp")
def mrp_page(request: Request, session=Depends(db_session), user=Depends(current_user)):
    Item = MODELS["mdm.item"]
    items = [i for i in session.execute(select(Item)).scalars() if i.manufactured]
    return render(request, session, "mrp.html", items=items, result=None, form={})


@router.post("/mrp")
async def mrp_run(request: Request, session=Depends(db_session), user=Depends(current_user)):
    form = await request.form()
    Item = MODELS["mdm.item"]
    items = [i for i in session.execute(select(Item)).scalars() if i.manufactured]
    item_id = form.get("item_id")
    try:
        qty = Decimal(str(form.get("qty") or "0"))
    except Exception:
        qty = D(0)

    item = session.get(Item, item_id) if item_id else None
    if item is None or qty <= 0:
        return render(request, session, "mrp.html", items=items, result=None,
                      form={"item_id": item_id, "qty": form.get("qty")},
                      error="请选择物料并输入大于 0 的数量")

    on_hand = repo.stock_on_hand(session, item.id)
    safety = _dec(item.safety_stock)
    net = qty + safety - on_hand
    result = {"item": item, "qty": qty, "on_hand": on_hand, "safety": safety,
              "net": net, "rows": [], "action": "none"}

    if net <= 0:
        result["action"] = "covered"
        return render(request, session, "mrp.html", items=items, result=result,
                      form={"item_id": item_id, "qty": form.get("qty")})

    Bom = MODELS["mdm.bom"]
    bom = session.execute(
        select(Bom).where(Bom.item_id == item.id, Bom.status == "released")
    ).scalars().first()
    if bom is None:
        result["action"] = "no_bom"
        return render(request, session, "mrp.html", items=items, result=result,
                      form={"item_id": item_id, "qty": form.get("qty")})

    BomLine = MODELS["mdm.bom_line"]
    Component = MODELS["mdm.item"]
    Supplier = MODELS["mdm.supplier"]
    ratio = net / _dec(bom.base_qty or 1)
    for line in session.execute(select(BomLine).where(BomLine.bom_id == bom.id)).scalars():
        component = session.get(Component, line.component_id)
        required = _dec(line.qty) * ratio * (1 + _dec(line.scrap_pct) / 100)
        available = repo.stock_on_hand(session, line.component_id)
        shortage = required - available
        if shortage <= 0:
            continue
        action = "采购"
        lead = "—"
        if component is not None and component.manufactured:
            action = "自制"
            lead = "按 BOM 下达"
        else:
            PurchaseLine = MODELS["purchase.order_line"]
            PurchaseOrder = MODELS["purchase.order"]
            last_line = session.execute(
                select(PurchaseLine).where(PurchaseLine.item_id == line.component_id)
            ).scalars().first()
            if last_line is not None:
                last_order = session.get(PurchaseOrder, last_line.order_id)
                supplier = session.get(Supplier, last_order.supplier_id) if last_order else None
                if supplier is not None:
                    lead = f"{supplier.name} · {supplier.lead_time_days or 0} 天"
        result["rows"].append({
            "code": component.code if component else "?",
            "name": component.name if component else "?",
            "required": f"{required:,.3f}",
            "available": f"{available:,.3f}",
            "shortage": f"{shortage:,.3f}",
            "action": action,
            "lead": lead,
        })
    result["action"] = "plan"
    return render(request, session, "mrp.html", items=items, result=result,
                  form={"item_id": item_id, "qty": form.get("qty")})


# ---------------------------------------------------------------------------
# ontology browser + exports
# ---------------------------------------------------------------------------

@router.get("/ontology")
def ontology_page(request: Request, session=Depends(db_session), user=Depends(current_user)):
    selected = request.query_params.get("entity") or "sales.order"
    entity = REGISTRY.entities.get(selected) or REGISTRY.entities["sales.order"]
    outgoing = []
    for f in entity.fields:
        if f.type == "ref":
            target = REGISTRY.get(f.ref)
            outgoing.append({"field": f.name, "label": f.label, "target": target})
    incoming = []
    for other, field in REGISTRY.refs_to(entity.key):
        incoming.append({"entity": other, "field": field})
    return render(
        request, session, "ontology.html",
        summary=REGISTRY.summary(), entity=entity,
        outgoing=outgoing, incoming=incoming,
        enums=sorted({f.enum for e in REGISTRY.entities.values() for f in e.fields if f.enum}),
    )


def _field_json(f) -> dict:
    return {
        "name": f.name, "label": f.label, "type": f.type,
        "required": f.required, "unique": f.unique,
        "enum": f.enum, "ref": f.ref, "formula": f.formula,
        "max_len": f.max_len, "help": f.help, "inline": f.inline,
    }


def _entity_json(entity) -> dict:
    return {
        "key": entity.key, "name": entity.name, "module": entity.module,
        "table": entity.table, "icon": entity.icon, "description": entity.description,
        "numbering": entity.numbering, "display": entity.display,
        "label_fields": list(entity.label_fields), "constraints": list(entity.constraints),
        "states": [{"key": s.key, "label": s.label, "tone": s.tone} for s in entity.states],
        "initial_state": entity.initial_state,
        "transitions": [
            {"event": t.event, "label": t.label, "to": t.to,
             "sources": list(t.sources), "handler": t.handler}
            for t in entity.transitions
        ],
        "actions": [
            {"name": a.name, "label": a.label, "description": a.description,
             "handler": a.handler, "sources": list(a.sources),
             "params": [
                 {"name": p.name, "label": p.label, "type": p.type,
                  "required": p.required, "enum": p.enum,
                  "choices": [{"key": k, "label": v} for k, v in p.choices],
                  "default": p.default, "min": p.min, "max": p.max, "help": p.help}
                 for p in a.params
             ]}
            for a in entity.actions
        ],
        "fields": [_field_json(f) for f in entity.fields],
    }


@router.get("/ontology.json")
def ontology_json():
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "summary": REGISTRY.summary(),
        "modules": [
            {"key": m.key, "name": m.name, "icon": m.icon,
             "description": m.description, "entities": list(m.entities)}
            for m in REGISTRY.modules
        ],
        "enums": [
            {"key": e.key, "name": e.name, "values": [{"key": k, "label": v} for k, v in e.values]}
            for e in REGISTRY.enums.values()
        ],
        "entities": [_entity_json(e) for e in REGISTRY.entities.values()],
    }
    return JSONResponse(payload)


def _ttl_escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


@router.get("/ontology.ttl", response_class=PlainTextResponse)
def ontology_ttl():
    lines = [
        "@prefix erp: <https://ontology-lab.local/erp#> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "",
        "erp:EnterpriseOntology a owl:Ontology ;",
        f'    rdfs:label "{_ttl_escape(config.APP_NAME)} 业务本体"@zh ;',
        f'    rdfs:comment "由实验性 ERP 自动导出，{datetime.now():%Y-%m-%d %H:%M}"@zh .',
        "",
        "erp:Action a owl:Class ; rdfs:label \"动作\"@zh .",
        "",
    ]
    for module in REGISTRY.modules:
        lines.append(
            f'erp:module_{module.key} a owl:Ontology ; rdfs:label "{_ttl_escape(module.name)}"@zh .'
        )
    lines.append("")

    for entity in REGISTRY.entities.values():
        cls = entity.key.replace(".", "_")
        lines.append(f"erp:{cls} a owl:Class ;")
        lines.append(f'    rdfs:label "{_ttl_escape(entity.name)}"@zh ;')
        lines.append(f'    rdfs:isDefinedBy erp:module_{entity.module} ;')
        if entity.description:
            lines.append(f'    rdfs:comment "{_ttl_escape(entity.description)}"@zh ;')
        lines.append(f"    erp:tableName \"{entity.table}\" .")
        for f in entity.fields:
            prop = f"{cls}_{f.name}"
            if f.type == "ref":
                kind = "owl:ObjectProperty"
                rng = "erp:" + f.ref.replace(".", "_")
            elif f.type == "enum":
                kind = "owl:DatatypeProperty"
                rng = "xsd:string"
            elif f.type in ("int",):
                kind = "owl:DatatypeProperty"
                rng = "xsd:integer"
            elif f.type in ("money", "decimal", "qty"):
                kind = "owl:DatatypeProperty"
                rng = "xsd:decimal"
            elif f.type == "bool":
                kind = "owl:DatatypeProperty"
                rng = "xsd:boolean"
            elif f.type in ("date",):
                kind = "owl:DatatypeProperty"
                rng = "xsd:date"
            elif f.type in ("datetime",):
                kind = "owl:DatatypeProperty"
                rng = "xsd:dateTime"
            else:
                kind = "owl:DatatypeProperty"
                rng = "xsd:string"
            lines.append(f"erp:{prop} a {kind} ;")
            lines.append(f'    rdfs:label "{_ttl_escape(f.label)}"@zh ;')
            lines.append(f"    rdfs:domain erp:{cls} ;")
            lines.append(f"    rdfs:range {rng} .")
        for action in entity.actions:
            lines.append(f"erp:action_{cls}_{action.name} a erp:Action ;")
            lines.append(f'    rdfs:label "{_ttl_escape(action.label)}"@zh ;')
            lines.append(f"    rdfs:domain erp:{cls} ;")
            if action.sources:
                states = "、".join(action.sources)
                lines.append(f'    rdfs:comment "仅限状态：{_ttl_escape(states)}"@zh ;')
            lines.append(f"    erp:handler \"{action.handler}\" .")
        lines.append("")

    for enum in REGISTRY.enums.values():
        lines.append(f"erp:enum_{enum.key} a owl:Class ; rdfs:label \"{_ttl_escape(enum.name)}\"@zh .")
        for key, label in enum.values:
            lines.append(
                f'erp:enum_{enum.key}_{key} a erp:enum_{enum.key} ; rdfs:label "{_ttl_escape(label)}"@zh .'
            )
        lines.append("")
    return PlainTextResponse("\n".join(lines))


@router.get("/ontology.shacl.ttl", response_class=PlainTextResponse)
def ontology_shacl():
    lines = [
        "@prefix erp: <https://ontology-lab.local/erp#> .",
        "@prefix sh: <http://www.w3.org/ns/shacl#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "",
    ]
    for entity in REGISTRY.entities.values():
        cls = entity.key.replace(".", "_")
        blocks = []
        for f in entity.fields:
            if f.name == "number":
                continue
            parts = [f"sh:path erp:{cls}_{f.name}"]
            if f.type == "ref":
                parts.append("sh:class erp:" + f.ref.replace(".", "_"))
            else:
                xsd = {"int": "xsd:integer", "money": "xsd:decimal", "qty": "xsd:decimal",
                       "decimal": "xsd:decimal", "bool": "xsd:boolean", "date": "xsd:date",
                       "datetime": "xsd:dateTime"}.get(f.type, "xsd:string")
                parts.append(f"sh:datatype {xsd}")
            if f.required:
                parts.append("sh:minCount 1")
            if f.type == "enum" and f.enum and f.enum in REGISTRY.enums:
                values = " ".join(f'"{key}"' for key, _ in REGISTRY.enums[f.enum].values)
                parts.append(f"sh:in ( {values} )")
            blocks.append("sh:property [ " + " ; ".join(parts) + " ]")
        body = " ;\n        ".join(blocks) if blocks else 'sh:description "no properties"'
        lines.append(f"erp:{cls}Shape a sh:NodeShape ;\n    sh:targetClass erp:{cls} ;\n        {body} .")
        lines.append("")
    return PlainTextResponse("\n".join(lines))


# ---------------------------------------------------------------------------
# misc
# ---------------------------------------------------------------------------

@router.post("/switch-user")
async def switch_user(request: Request, session=Depends(db_session)):
    form = await request.form()
    user_id = form.get("user_id")
    response = RedirectResponse("/", status_code=303)
    if user_id:
        response.set_cookie("erp_user", user_id, httponly=True, samesite="lax")
    return response


@router.get("/health")
def health():
    return {"status": "ok", "entities": len(REGISTRY.entities)}
