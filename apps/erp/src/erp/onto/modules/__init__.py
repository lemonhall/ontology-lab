"""Module definitions.

Order matters a little: modules are loaded in this order so that refs can be
declared before they are validated (validation runs at the end anyway, but the
navigation menu and the ontology export preserve this ordering).
"""

from __future__ import annotations

from . import core, mdm, sales, purchase, inventory, production, quality, maintenance, finance, hr, workflow, scm, crm, mes, meta, contract

MODULE_LOADERS = (
    core.register,
    mdm.register,
    sales.register,
    purchase.register,
    scm.register,
    inventory.register,
    production.register,
    quality.register,
    maintenance.register,
    finance.register,
    hr.register,
    workflow.register,
    crm.register,
    mes.register,
    meta.register,
    contract.register,
)
