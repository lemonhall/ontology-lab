"""Graph data for the ontology and instance neighborhood."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from ..engine import repo
from ..engine.models import MODELS
from ..onto import REGISTRY
from .deps import current_user, db_session
from .templating import render

router = APIRouter()

LABEL_FIELDS = ("number", "name", "title", "code", "subject")


def _label(obj) -> str:
    for name in LABEL_FIELDS:
        value = getattr(obj, name, None)
        if value:
            return str(value)
    clause_no = getattr(obj, "clause_no", None)
    if clause_no is not None:
        return f"第{clause_no}条"
    kind = getattr(obj, "kind", None)
    if kind:
        return str(kind)
    kind = getattr(obj, "type", None)
    if kind:
        return str(kind)
    message = getattr(obj, "message", None)
    if message:
        return str(message)[:24]
    return obj.id[:8]


@router.get("/graph")
def graph_page(request: Request, session=Depends(db_session),
               user=Depends(current_user)):
    return render(request, session, "graph.html")


@router.get("/graph.json")
def graph_json():
    nodes = [
        {"id": entity.key, "label": entity.name, "module": entity.module}
        for entity in REGISTRY.entities.values()
    ]
    edges = []
    for entity in REGISTRY.entities.values():
        for field in entity.fields:
            if field.type == "ref" and field.ref in REGISTRY.entities:
                edges.append({
                    "source": entity.key,
                    "target": field.ref,
                    "label": field.label,
                    "field": field.name,
                })
    return {"nodes": nodes, "edges": edges}


@router.get("/graph/instance/{key}/{ident}")
def graph_instance(key: str, ident: str, session=Depends(db_session)):
    entity = REGISTRY.entities.get(key)
    if entity is None:
        raise HTTPException(status_code=404, detail="unknown entity")
    obj = repo.get(session, key, ident)
    if obj is None:
        raise HTTPException(status_code=404, detail="not found")

    center_id = f"{key}:{ident}"
    nodes: dict[str, dict] = {
        center_id: {"id": center_id, "label": _label(obj), "entity": key,
                    "module": entity.module, "center": True},
    }
    edges: list[dict] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(other_entity, other, center=False):
        node_id = f"{other_entity.key}:{other.id}"
        nodes.setdefault(node_id, {
            "id": node_id, "label": _label(other), "entity": other_entity.key,
            "module": other_entity.module, "center": center,
        })
        return node_id

    for field in entity.fields:
        if field.type != "ref" or field.ref not in REGISTRY.entities:
            continue
        target_id = getattr(obj, field.name, None)
        if not target_id:
            continue
        target = repo.get(session, field.ref, target_id)
        if target is None:
            continue
        node_id = add_node(REGISTRY.get(field.ref), target)
        key_tuple = (center_id, node_id, field.name)
        if key_tuple not in seen_edges:
            seen_edges.add(key_tuple)
            edges.append({"source": center_id, "target": node_id,
                          "label": field.label})

    for other in REGISTRY.entities.values():
        model = MODELS.get(other.key)
        if model is None:
            continue
        for field in other.fields:
            if field.type != "ref" or field.ref != key:
                continue
            rows = session.execute(
                select(model).where(getattr(model, field.name) == ident).limit(8)
            ).scalars()
            for row in rows:
                node_id = add_node(other, row)
                key_tuple = (node_id, center_id, field.name)
                if key_tuple not in seen_edges:
                    seen_edges.add(key_tuple)
                    edges.append({"source": node_id, "target": center_id,
                                  "label": field.label})

    return {"nodes": list(nodes.values()), "edges": edges,
            "center": center_id, "entity": key, "id": ident}
