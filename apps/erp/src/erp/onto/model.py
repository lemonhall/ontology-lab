"""Ontology metamodel.

Every business entity in this ERP is declared here first, in plain data. The
declaration is the single source of truth: tables, forms, list views, APIs,
audit records and the exported ontology all derive from these objects.

The point is deliberately ontological: an ERP is a set of entities, the
relations between them, the states they move through, and the constraints
that must hold. Writing that down explicitly (rather than letting it live
implicitly in hand-written SQL and templates) is what makes the system
inspectable — and, for this lab, exportable.
"""

from __future__ import annotations

from dataclasses import dataclass, field as _field
from typing import Any

# ---------------------------------------------------------------------------
# Field types understood by the engine
# ---------------------------------------------------------------------------

SCALAR_TYPES = {
    "str", "text", "int", "decimal", "bool", "date", "datetime", "time",
    "email", "url", "json", "enum", "ref", "money", "qty",
}


@dataclass(frozen=True)
class Field:
    """One property of an entity.

    ``formula`` makes the field derived: it is never stored, it is evaluated
    against the row when the row is read. Formulas are pure arithmetic over
    sibling fields plus ``sum``/``min``/``max``/``round``.
    """

    name: str
    label: str
    type: str = "str"
    required: bool = False
    unique: bool = False
    default: Any = None
    enum: str | None = None
    ref: str | None = None
    max_len: int | None = None
    decimals: int = 2
    help: str = ""
    choices: tuple[tuple[str, str], ...] = ()
    formula: str | None = None
    list_visible: bool = True
    form_visible: bool = True
    searchable: bool = False
    readonly: bool = False
    inline: bool = False          # child-of: rendered on the parent's detail page
    group: str = ""               # form section heading
    placeholder: str = ""
    inverse: str = ""             # inverse relation name on the target entity
    transitive: bool = False      # relation is transitive (e.g. BOM)
    cardinality: str = "many_to_one"  # many_to_one | one_to_many | many_to_many

    # ---- declarations helpers -------------------------------------------
    @property
    def is_ref(self) -> bool:
        return self.type == "ref"

    @property
    def is_enum(self) -> bool:
        return self.type == "enum" or bool(self.choices)

    @property
    def is_numeric(self) -> bool:
        return self.type in ("int", "decimal", "money", "qty")

    @property
    def is_derived(self) -> bool:
        return bool(self.formula)

    @property
    def sql_type(self) -> str:
        return self.type


@dataclass(frozen=True)
class State:
    key: str
    label: str
    tone: str = "default"  # default | info | ok | warn | bad


@dataclass(frozen=True)
class Transition:
    event: str
    label: str
    to: str
    sources: tuple[str, ...] = ()
    confirm: str = ""
    handler: str = ""
    primary: bool = False
    danger: bool = False
    style: str = ""  # button class


@dataclass(frozen=True)
class ActionParam:
    """One typed input of an Action."""

    name: str
    label: str
    type: str = "str"          # str | text | int | decimal | bool | date | enum | ref
    required: bool = True
    enum: str | None = None
    choices: tuple[tuple[str, str], ...] = ()
    ref: str | None = None
    default: Any = None
    help: str = ""
    min: float | None = None
    max: float | None = None

    def to_field(self) -> Field:
        """Reuse the field coercion/validation rules for action parameters."""
        return Field(
            self.name, self.label, self.type,
            required=self.required, enum=self.enum, choices=self.choices,
            ref=self.ref, help=self.help,
        )


@dataclass(frozen=True)
class Action:
    """A callable operation on an entity, beyond a state transition.

    Actions are the P-style write surface: discoverable, typed, validated and
    audited. They may or may not change status; if they do, prefer a Transition.
    """

    name: str
    label: str
    handler: str
    description: str = ""
    params: tuple[ActionParam, ...] = ()
    sources: tuple[str, ...] = ()   # allowed statuses; empty means any
    confirm: str = ""
    primary: bool = False
    danger: bool = False
    requires_confirmation: bool = False


@dataclass(frozen=True)
class Entity:
    key: str
    name: str
    module: str
    table: str
    fields: tuple[Field, ...]
    description: str = ""
    icon: str = "·"
    display: str = ""              # which field labels the record
    numbering: str | None = None   # document-number prefix
    states: tuple[State, ...] = ()
    initial_state: str = ""
    transitions: tuple[Transition, ...] = ()
    actions: tuple[Action, ...] = ()
    # States this entity can only enter because *another* document acted on it
    # (e.g. a sales order becomes "delivered" when a delivery is posted).
    external_states: tuple[str, ...] = ()
    sort: str = "-created_at"
    abstract: bool = False
    parent: str | None = None
    search_fields: tuple[str, ...] = ()
    label_fields: tuple[str, ...] = ()   # overrides display when set
    constraints: tuple[str, ...] = ()    # boolean expressions that must hold

    # ---- helpers --------------------------------------------------------
    def field(self, name: str) -> Field | None:
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def field_names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)

    def stored_fields(self) -> tuple[Field, ...]:
        return tuple(f for f in self.fields if not f.is_derived)

    def list_fields(self) -> tuple[Field, ...]:
        return tuple(
            f for f in self.fields
            if f.list_visible and not f.inline and not (self.states and f.name == "status")
        )

    def form_fields(self) -> tuple[Field, ...]:
        return tuple(
            f for f in self.fields
            if f.form_visible and not f.is_derived and not f.inline and not f.readonly
        )

    def inline_fields(self) -> tuple[Field, ...]:
        return tuple(f for f in self.fields if f.inline)

    def state(self, key: str) -> State | None:
        for s in self.states:
            if s.key == key:
                return s
        return None

    def transitions_from(self, state: str) -> tuple[Transition, ...]:
        return tuple(
            t for t in self.transitions
            if not t.sources or state in t.sources
        )

    def action(self, name: str) -> Action | None:
        for a in self.actions:
            if a.name == name:
                return a
        return None

    def actions_for(self, state: str) -> tuple[Action, ...]:
        return tuple(
            a for a in self.actions
            if not a.sources or state in a.sources
        )

    @property
    def is_transactional(self) -> bool:
        return bool(self.states)


@dataclass(frozen=True)
class EnumDef:
    key: str
    name: str
    values: tuple[tuple[str, str], ...]

    def label(self, value: str) -> str:
        for v, lab in self.values:
            if v == value:
                return lab
        return value or ""

    def get(self, value: str) -> str:
        return self.label(value)

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(v for v, _ in self.values)


@dataclass
class Module:
    key: str
    name: str
    icon: str
    description: str = ""
    entities: list[str] = _field(default_factory=list)


# ---------------------------------------------------------------------------
# Compact declaration helpers — keep the module files readable
# ---------------------------------------------------------------------------

def S(name: str, label: str, type: str = "str", **kw) -> Field:
    """Short string (also used for email/url, which are strings with a hint)."""
    return Field(name, label, type, **kw)


def T(name: str, label: str, **kw) -> Field:
    """Long text."""
    return Field(name, label, "text", **kw)


def I(name: str, label: str, **kw) -> Field:
    return Field(name, label, "int", **kw)


def M(name: str, label: str, **kw) -> Field:
    """Money: 2 decimals."""
    return Field(name, label, "money", decimals=2, **kw)


def Q(name: str, label: str, **kw) -> Field:
    """Quantity: 3 decimals."""
    return Field(name, label, "qty", decimals=3, **kw)


def B(name: str, label: str, **kw) -> Field:
    return Field(name, label, "bool", **kw)


def D(name: str, label: str, **kw) -> Field:
    return Field(name, label, "date", **kw)


def DT(name: str, label: str, **kw) -> Field:
    return Field(name, label, "datetime", **kw)


def R(name: str, label: str, ref: str, **kw) -> Field:
    return Field(name, label, "ref", ref=ref, **kw)


def E(name: str, label: str, enum: str | None = None, **kw) -> Field:
    return Field(name, label, "enum", enum=enum, **kw)


def F(name: str, label: str, formula: str, type: str = "decimal", **kw) -> Field:
    return Field(name, label, type, formula=formula, readonly=True, **kw)
