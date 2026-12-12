"""Materialised ontology inference: subclass, inverse links, transitive BOM."""

from __future__ import annotations

from sqlalchemy import select

from .engine import repo
from .engine.models import MODELS
from .onto import REGISTRY


def ancestors(key: str) -> list[str]:
    out = []
    entity = REGISTRY.entities.get(key)
    while entity is not None and entity.parent:
        out.append(entity.parent)
        entity = REGISTRY.entities.get(entity.parent)
    return out


def descendants(key: str) -> list[str]:
    return [e.key for e in REGISTRY.entities.values() if key in ancestors(e.key)]


def infer(session, actor: str = "system") -> dict:
    Inference = MODELS["meta.inference"]
    session.query(Inference).delete()
    facts: set[tuple[str, str, str, str]] = set()

    for entity in REGISTRY.entities.values():
        if entity.abstract:
            continue
        for parent in ancestors(entity.key):
            facts.add((entity.key, "subClassOf", parent, "class-hierarchy"))

    for entity in REGISTRY.entities.values():
        if entity.abstract:
            continue
        model = MODELS.get(entity.key)
        if model is None:
            continue
        for field in entity.fields:
            if field.type != "ref" or not field.inverse:
                continue
            rows = session.execute(select(model).limit(30)).scalars()
            for row in rows:
                target_id = getattr(row, field.name, None)
                if not target_id:
                    continue
                facts.add((
                    f"{field.ref}:{target_id}", field.inverse,
                    f"{entity.key}:{row.id}", f"{entity.key}.{field.name}",
                ))

    BomLine = MODELS.get("mdm.bom_line")
    Bom = MODELS.get("mdm.bom")
    if BomLine is not None and Bom is not None:
        bom_items = {bom.id: bom.item_id for bom in session.execute(select(Bom)).scalars()}
        edges = {}
        for line in session.execute(select(BomLine)).scalars():
            parent = bom_items.get(line.bom_id)
            if parent:
                edges.setdefault(parent, set()).add(line.component_id)
        for start in edges:
            seen = set()
            frontier = list(edges.get(start, ()))
            depth = 0
            while frontier and depth < 4:
                nxt = []
                for component in frontier:
                    if component in seen:
                        continue
                    seen.add(component)
                    facts.add((f"mdm.item:{start}", "dependsOn",
                               f"mdm.item:{component}", "bom-transitive"))
                    nxt.extend(edges.get(component, ()))
                frontier = nxt
                depth += 1

    for subject, predicate, obj, source in sorted(facts):
        repo.create(session, "meta.inference", {
            "subject": subject[:120], "predicate": predicate[:60],
            "object": obj[:120], "derived_by": source,
        }, actor)
    return {"facts": len(facts)}
