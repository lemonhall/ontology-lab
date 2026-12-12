"""Guided demo registry: each scenario walks a throwaway copy of the database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from . import (
    demo_atp, demo_contract, demo_crm, demo_governance, demo_mes, demo_model, demo_ontology, demo_quality, demo_spine,
    demo_supplier, demo_supply,
)
from .db import Database

SCENARIOS = {
    "supply": demo_supply,
    "atp": demo_atp,
    "supplier": demo_supplier,
    "quality": demo_quality,
    "crm": demo_crm,
    "mes": demo_mes,
    "contract": demo_contract,
    "governance": demo_governance,
    "model": demo_model,
    "ontology": demo_ontology,
    "spine": demo_spine,
}


def demo_path(main: Database) -> Path:
    return main.path.parent / "_demo" / "demo.db"


def reset(main: Database, demo: Database) -> None:
    """Overwrite the demo database with a fresh copy of the real one."""
    demo.dispose()
    demo.path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(main.path))
    target = sqlite3.connect(str(demo.path))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def catalog() -> list[dict]:
    return [
        {"key": key, "title": module.TITLE, "subtitle": module.SUBTITLE,
         "total": module.TOTAL}
        for key, module in SCENARIOS.items()
    ]


def scenario(key: str):
    module = SCENARIOS.get(key)
    if module is None:
        raise KeyError(key)
    return module


def goto(main: Database, demo: Database, scenario_key: str, step: int) -> dict:
    module = scenario(scenario_key)
    reset(main, demo)
    with demo.session() as session:
        payload = module.goto(session, max(0, min(int(step), module.TOTAL)))
        session.commit()
    payload["scenario"] = scenario_key
    payload["scenario_title"] = module.TITLE
    return payload
