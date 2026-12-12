from __future__ import annotations

from .model import Entity, EnumDef, Module
from .enums import ENUMS


class RegistryError(RuntimeError):
    pass


class Registry:
    """In-memory catalogue of the whole enterprise model."""

    def __init__(self) -> None:
        self.entities: dict[str, Entity] = {}
        self.enums: dict[str, EnumDef] = {e.key: e for e in ENUMS}
        self.modules: list[Module] = []
        self._stack: list[Module] = []

    # -- construction ------------------------------------------------------
    def module(self, key: str, name: str, icon: str, description: str = "") -> Module:
        m = Module(key, name, icon, description)
        self.modules.append(m)
        self._stack.append(m)
        return m

    def add(self, entity: Entity) -> Entity:
        if entity.key in self.entities:
            raise RegistryError(f"duplicate entity key: {entity.key}")
        if not self._stack:
            raise RegistryError(f"entity {entity.key} declared outside a module")
        self.entities[entity.key] = entity
        self._stack[-1].entities.append(entity.key)
        return entity

    # -- lookups -----------------------------------------------------------
    def get(self, key: str) -> Entity:
        try:
            return self.entities[key]
        except KeyError:
            raise RegistryError(f"unknown entity: {key}") from None

    def enum(self, key: str) -> EnumDef:
        try:
            return self.enums[key]
        except KeyError:
            raise RegistryError(f"unknown enum: {key}") from None

    def module_of(self, entity_key: str) -> Module:
        for m in self.modules:
            if entity_key in m.entities:
                return m
        raise RegistryError(f"entity {entity_key} has no module")

    def refs_to(self, entity_key: str) -> list[tuple[Entity, object]]:
        """Every (entity, field) pointing at this entity."""
        out = []
        for e in self.entities.values():
            for f in e.fields:
                if f.type == "ref" and f.ref == entity_key:
                    out.append((e, f))
        return out

    def children_of(self, entity_key: str) -> list[tuple[Entity, object]]:
        return [(e, f) for e, f in self.refs_to(entity_key) if f.inline]

    # -- integrity ---------------------------------------------------------
    def validate(self) -> None:
        tables: dict[str, str] = {}
        for e in self.entities.values():
            if e.abstract:
                continue
            if e.table in tables:
                raise RegistryError(f"table {e.table} used by {tables[e.table]} and {e.key}")
            tables[e.table] = e.key

            names = [f.name for f in e.fields]
            if len(names) != len(set(names)):
                raise RegistryError(f"{e.key}: duplicate field name")
            if "id" in names:
                raise RegistryError(f"{e.key}: 'id' is reserved")

            for f in e.fields:
                if f.type not in {
                    "str", "text", "int", "decimal", "bool", "date", "datetime",
                    "time", "email", "url", "json", "enum", "ref", "money", "qty",
                }:
                    raise RegistryError(f"{e.key}.{f.name}: unknown type {f.type}")
                if f.enum and f.enum not in self.enums:
                    raise RegistryError(f"{e.key}.{f.name}: unknown enum {f.enum}")
                if f.type == "enum" and not f.enum and not f.choices:
                    raise RegistryError(f"{e.key}.{f.name}: enum needs enum= or choices=")
                if f.type == "ref":
                    if not f.ref:
                        raise RegistryError(f"{e.key}.{f.name}: ref needs a target")
                    if f.ref not in self.entities:
                        raise RegistryError(f"{e.key}.{f.name}: unknown ref target {f.ref}")

            if e.parent:
                parent = self.entities.get(e.parent)
                if parent is None:
                    raise RegistryError(f"{e.key}: unknown parent {e.parent}")
                if not parent.abstract:
                    raise RegistryError(f"{e.key}: parent {e.parent} must be abstract")
                seen = {e.key}
                cursor = parent
                while cursor is not None:
                    if cursor.key in seen:
                        raise RegistryError(f"{e.key}: parent cycle at {cursor.key}")
                    seen.add(cursor.key)
                    cursor = self.entities.get(cursor.parent) if cursor.parent else None

            if e.display and not e.label_fields and not e.field(e.display):
                raise RegistryError(f"{e.key}: display field {e.display!r} missing")
            for lf in e.label_fields:
                if not e.field(lf):
                    raise RegistryError(f"{e.key}: label field {lf!r} missing")

            if e.states:
                keys = {s.key for s in e.states}
                if len(keys) != len(e.states):
                    raise RegistryError(f"{e.key}: duplicate state key")
                if e.initial_state not in keys:
                    raise RegistryError(f"{e.key}: initial_state not in states")
                if "status" not in names:
                    raise RegistryError(f"{e.key}: stateful entity needs a 'status' field")
                seen_events: set[str] = set()
                for t in e.transitions:
                    if t.event in seen_events:
                        raise RegistryError(f"{e.key}: duplicate transition {t.event}")
                    seen_events.add(t.event)
                    if t.to not in keys:
                        raise RegistryError(f"{e.key}.{t.event}: target state {t.to} unknown")
                    for s in t.sources:
                        if s not in keys:
                            raise RegistryError(f"{e.key}.{t.event}: source state {s} unknown")
                for s in e.external_states:
                    if s not in keys:
                        raise RegistryError(f"{e.key}: external state {s} unknown")

            events = {t.event for t in e.transitions}
            seen_actions: set[str] = set()
            for a in e.actions:
                if a.name in seen_actions:
                    raise RegistryError(f"{e.key}: duplicate action {a.name}")
                if a.name in events:
                    raise RegistryError(f"{e.key}: action {a.name} collides with a transition")
                seen_actions.add(a.name)
                if not a.handler:
                    raise RegistryError(f"{e.key}.{a.name}: action needs a handler")
                if e.states:
                    for s in a.sources:
                        if s not in keys:
                            raise RegistryError(f"{e.key}.{a.name}: unknown source state {s}")
                elif a.sources:
                    raise RegistryError(f"{e.key}.{a.name}: sources on a stateless entity")

                param_names: set[str] = set()
                for p in a.params:
                    if p.name in param_names:
                        raise RegistryError(f"{e.key}.{a.name}: duplicate param {p.name}")
                    param_names.add(p.name)
                    if p.type not in {
                        "str", "text", "int", "decimal", "bool", "date", "enum", "ref",
                        "money", "qty",
                    }:
                        raise RegistryError(f"{e.key}.{a.name}.{p.name}: bad type {p.type}")
                    if p.type == "enum" and not p.enum and not p.choices:
                        raise RegistryError(f"{e.key}.{a.name}.{p.name}: enum needs a definition")
                    if p.enum and p.enum not in self.enums:
                        raise RegistryError(f"{e.key}.{a.name}.{p.name}: unknown enum {p.enum}")
                    if p.type == "ref":
                        if not p.ref or p.ref not in self.entities:
                            raise RegistryError(f"{e.key}.{a.name}.{p.name}: bad ref target")

            if e.numbering and "number" not in names:
                raise RegistryError(f"{e.key}: numbering needs a 'number' field")

    def summary(self) -> dict:
        return {
            "modules": len(self.modules),
            "entities": len(self.entities),
            "enums": len(self.enums),
            "fields": sum(len(e.fields) for e in self.entities.values()),
            "relations": sum(
                1 for e in self.entities.values() for f in e.fields if f.type == "ref"
            ),
            "state_machines": sum(1 for e in self.entities.values() if e.states),
            "actions": sum(len(e.actions) for e in self.entities.values()),
            "per_module": {
                m.key: {"name": m.name, "entities": len(m.entities)} for m in self.modules
            },
        }


def load() -> Registry:
    """Build the registry by importing every module in dependency order."""
    from .modules import MODULE_LOADERS

    reg = Registry()
    for loader in MODULE_LOADERS:
        loader(reg)
    reg.validate()
    return reg
