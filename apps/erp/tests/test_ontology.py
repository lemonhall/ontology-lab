"""The ontology itself: integrity, coverage, formulas, constraints."""

from __future__ import annotations

import pytest

from erp.engine.formula import check, evaluate
from erp.onto import REGISTRY


def test_registry_is_valid():
    REGISTRY.validate()
    assert len(REGISTRY.modules) == 16
    assert len(REGISTRY.entities) == 93


def test_every_module_has_entities():
    for module in REGISTRY.modules:
        assert module.entities, f"{module.key} is empty"


def test_entity_keys_are_unique_and_namespaced():
    for key, entity in REGISTRY.entities.items():
        assert "." in key
        assert key in REGISTRY.module_of(key).entities


def test_all_relations_point_to_declared_entities():
    for entity in REGISTRY.entities.values():
        for f in entity.fields:
            if f.type == "ref":
                assert f.ref in REGISTRY.entities, f"{entity.key}.{f.name}"


def test_stateful_entities_are_reachable():
    for entity in REGISTRY.entities.values():
        if not entity.states:
            continue
        reachable = {entity.initial_state} | set(entity.external_states)
        changed = True
        while changed:
            changed = False
            for t in entity.transitions:
                if not t.sources or any(s in reachable for s in t.sources):
                    if t.to not in reachable:
                        reachable.add(t.to)
                        changed = True
        declared = {s.key for s in entity.states}
        external = set(entity.external_states)
        assert declared == reachable | external, (
            f"{entity.key}: states neither reachable nor declared external: "
            f"{declared - reachable - external}"
        )


def test_formulas_evaluate():
    value = evaluate("qty * unit_price", {"qty": 3, "unit_price": "2.5"})
    assert float(value) == 7.5
    assert float(evaluate("counted_qty - system_qty", {"counted_qty": 9, "system_qty": 4})) == 5
    assert float(evaluate("base + allowance - deduction", {"base": 100, "allowance": 10, "deduction": 3})) == 107
    assert float(evaluate("a / 0", {"a": 1})) == 0


def test_constraints():
    assert check("qty > 0", {"qty": 5})
    assert not check("qty > 0", {"qty": 0})
    assert not check("qty > 0", {})


def test_display_and_label_fields_resolve():
    for entity in REGISTRY.entities.values():
        if entity.display:
            assert entity.field(entity.display) is not None
        for name in entity.label_fields:
            assert entity.field(name) is not None


def test_every_entity_has_a_name_label_and_table():
    for entity in REGISTRY.entities.values():
        if entity.abstract:
            assert entity.name and entity.icon
            continue
        assert entity.name and entity.table and entity.icon
        for f in entity.fields:
            assert f.name and f.label
