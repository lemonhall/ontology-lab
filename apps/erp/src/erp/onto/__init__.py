from __future__ import annotations

import dataclasses

from .registry import Registry, load

REGISTRY: Registry = load()

PARENTS = {
    "mdm.customer": "party.business_partner",
    "mdm.supplier": "party.business_partner",
    "sales.quote": "doc.sales_document",
    "sales.order": "doc.sales_document",
    "sales.delivery": "doc.sales_document",
    "sales.invoice": "doc.sales_document",
    "sales.return": "doc.sales_document",
    "purchase.order": "doc.procurement_document",
    "purchase.receipt": "doc.procurement_document",
    "fin.journal": "doc.financial_document",
}
for _key, _parent in PARENTS.items():
    if _key in REGISTRY.entities:
        REGISTRY.entities[_key] = dataclasses.replace(
            REGISTRY.entities[_key], parent=_parent
        )

__all__ = ["REGISTRY", "Registry", "load"]


RELATION_SEMANTICS = {
    ("sales.order", "customer_id"): {"inverse": "orders"},
    ("sales.delivery", "order_id"): {"inverse": "deliveries"},
    ("sales.invoice", "order_id"): {"inverse": "invoices"},
    ("purchase.receipt", "order_id"): {"inverse": "receipts"},
    ("contract.clause", "contract_id"): {"inverse": "clauses"},
    ("mdm.bom_line", "component_id"): {"transitive": True, "inverse": "used_in"},
}
for (_key, _field), _attrs in RELATION_SEMANTICS.items():
    _entity = REGISTRY.entities.get(_key)
    if _entity is None:
        continue
    _fields = tuple(
        dataclasses.replace(f, **_attrs) if f.name == _field else f
        for f in _entity.fields
    )
    REGISTRY.entities[_key] = dataclasses.replace(_entity, fields=_fields)
