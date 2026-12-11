"""Agent tool surface: the same capabilities the MCP server exposes.

One registry serves three callers — the MCP server, the chat agent, and the
manual tool console in the UI — so an agent cannot reach anything a human
cannot, and every call goes through the same service layer with the same
validation and audit.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from .engine import repo, service
from .engine.repo import OperationError, RefIndex, ValidationError
from .onto import REGISTRY
from .supply import find_item, position


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _entity(key: str):
    entity = REGISTRY.entities.get(key)
    if entity is None:
        raise ValueError(f"未知实体：{key}")
    return entity


def tool_list_entities(session, args: dict) -> dict:
    module = args.get("module")
    rows = [
        {"key": e.key, "name": e.name, "module": e.module, "description": e.description}
        for e in REGISTRY.entities.values()
        if not module or e.module == module
    ]
    return {"count": len(rows), "entities": rows}


def tool_ontology_summary(session, args: dict) -> dict:
    return REGISTRY.summary()


def tool_describe_entity(session, args: dict) -> dict:
    entity = _entity(args["entity"])
    return {
        "key": entity.key,
        "name": entity.name,
        "module": entity.module,
        "description": entity.description,
        "fields": [
            {"name": f.name, "label": f.label, "type": f.type,
             "required": f.required, "enum": f.enum, "ref": f.ref,
             "formula": f.formula}
            for f in entity.fields
        ],
        "states": [{"key": s.key, "label": s.label} for s in entity.states],
        "transitions": [
            {"event": t.event, "label": t.label, "to": t.to,
             "sources": list(t.sources)}
            for t in entity.transitions
        ],
        "actions": [
            {"name": a.name, "label": a.label, "description": a.description,
             "sources": list(a.sources),
             "params": [
                 {"name": p.name, "label": p.label, "type": p.type,
                  "required": p.required, "enum": p.enum,
                  "choices": [k for k, _ in p.choices], "min": p.min, "max": p.max}
                 for p in a.params
             ]}
            for a in entity.actions
        ],
    }


def tool_search_objects(session, args: dict) -> dict:
    entity = _entity(args["entity"])
    rows, total = repo.list_rows(
        session, entity.key,
        q=args.get("query") or "",
        filters=args.get("filters") or {},
        page=int(args.get("page", 1)),
        per=min(int(args.get("limit", 10)), 50),
    )
    return {
        "total": total,
        "rows": [
            {"id": r.id, "label": r.label, "status": r.status,
             "data": {k: _jsonable(v) for k, v in r.raw.items()}}
            for r in rows
        ],
    }


def _resolve(session, entity, ident: str):
    """Accept either a record id or its human number (SO-2026-0005)."""
    obj = repo.get(session, entity.key, ident)
    if obj is not None:
        return obj
    if entity.field("number"):
        model = repo.MODELS[entity.key]
        obj = session.execute(
            select(model).where(model.number == ident)
        ).scalars().first()
    return obj


def tool_get_object(session, args: dict) -> dict:
    entity = _entity(args["entity"])
    obj = _resolve(session, entity, args["id"])
    if obj is None:
        raise ValueError(
            f"找不到对象：{args['id']}（需要 search_objects 返回的 id，或单号如 SO-2026-0005）"
        )
    view = repo.view(entity, obj, RefIndex(session))
    include_children = bool(args.get("include_children"))
    children = []
    for child, _field, rows in repo.children_rows(session, entity.key, obj.id):
        entry = {"entity": child.key, "name": child.name, "count": len(rows)}
        if include_children:
            entry["rows"] = [
                {"id": row.id, "label": row.label,
                 "data": {k: _jsonable(v) for k, v in row.raw.items()}}
                for row in rows[:50]
            ]
        children.append(entry)
    return {
        "id": view.id, "entity": entity.key, "label": view.label,
        "status": view.status, "status_label": view.status_label,
        "data": {k: _jsonable(v) for k, v in view.raw.items()},
        "children": children,
        "actions": service.describe_actions(entity, obj),
    }


def tool_list_actions(session, args: dict) -> dict:
    entity = _entity(args["entity"])
    obj = _resolve(session, entity, args["id"])
    if obj is None:
        raise ValueError(f"找不到对象：{args['id']}")
    actions = service.describe_actions(entity, obj)
    return {
        "id": obj.id, "status": getattr(obj, "status", None),
        "actions": actions,
        "enabled": [a["name"] for a in actions if a["enabled"]],
    }


def tool_inventory_position(session, args: dict) -> dict:
    item = find_item(session, str(args.get("item") or "").strip())
    if item is None:
        raise ValueError(f"找不到物料：{args.get('item')}")
    return _jsonable(position(session, item))


def tool_run_action(session, args: dict) -> dict:
    entity = _entity(args["entity"])
    obj = _resolve(session, entity, args["id"])
    if obj is None:
        raise ValueError(f"找不到对象：{args['id']}")
    result = service.apply_action(
        session,
        entity.key, obj.id, args["action"],
        args.get("params") or {},
        "agent",
    )
    return result


TOOLS: dict[str, dict] = {
    "list_entities": {
        "description": "列出本体中的所有实体类型，可按模块过滤。",
        "parameters": {
            "type": "object",
            "properties": {"module": {"type": "string", "description": "模块 key，如 sales"}},
            "required": [],
        },
        "fn": tool_list_entities,
    },
    "ontology_summary": {
        "description": "返回本体规模统计：模块数、实体数、字段数、关系数、状态机数、动作数。",
        "parameters": {"type": "object", "properties": {}, "required": []},
        "fn": tool_ontology_summary,
    },
    "describe_entity": {
        "description": "查看一个实体的字段、引用、状态机与可用动作。",
        "parameters": {
            "type": "object",
            "properties": {"entity": {"type": "string", "description": "实体 key，如 sales.order"}},
            "required": ["entity"],
        },
        "fn": tool_describe_entity,
    },
    "search_objects": {
        "description": "按关键词与字段过滤查询实体记录，返回 id、标题、状态与字段值。",
        "parameters": {
            "type": "object",
            "properties": {
                "entity": {"type": "string"},
                "query": {"type": "string", "description": "关键词，匹配可搜索字段"},
                "filters": {"type": "object", "description": "字段精确过滤，如 {\"status\":\"confirmed\"}"},
                "limit": {"type": "integer", "description": "最多返回条数，默认 10，上限 50"},
                "page": {"type": "integer"},
            },
            "required": ["entity"],
        },
        "fn": tool_search_objects,
    },
    "get_object": {
        "description": "读取一条记录的完整字段、子单据与当前可用动作。include_children=true 时连同子单据行一起返回。",
        "parameters": {
            "type": "object",
            "properties": {
                "entity": {"type": "string"},
                "id": {"type": "string"},
                "include_children": {"type": "boolean", "description": "是否返回子单据明细，默认 false"},
            },
            "required": ["entity", "id"],
        },
        "fn": tool_get_object,
    },
    "inventory_position": {
        "description": "查看某物料的供需平衡：现有库存、在途采购、生产需求、销售承诺、净缺口，以及候选供应商。",
        "parameters": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "description": "物料编码（如 RM-BEARING-6206）或 id"},
            },
            "required": ["item"],
        },
        "fn": tool_inventory_position,
    },
    "list_actions": {
        "description": "列出某个对象当前可执行的动作，带 enabled 与不可用原因。",
        "parameters": {
            "type": "object",
            "properties": {"entity": {"type": "string"}, "id": {"type": "string"}},
            "required": ["entity", "id"],
        },
        "fn": tool_list_actions,
    },
    "run_action": {
        "description": "在对象上执行一个动作。只能执行 list_actions 中 enabled 的动作。",
        "parameters": {
            "type": "object",
            "properties": {
                "entity": {"type": "string"},
                "id": {"type": "string"},
                "action": {"type": "string", "description": "动作名，如 apply_discount 或 confirm"},
                "params": {"type": "object", "description": "动作参数，如 {\"pct\": 10}"},
            },
            "required": ["entity", "id", "action"],
        },
        "fn": tool_run_action,
    },
}


def execute_tool(session, name: str, args: dict) -> tuple[bool, dict]:
    spec = TOOLS.get(name)
    if spec is None:
        return False, {"error": f"未知工具：{name}"}
    try:
        return True, spec["fn"](session, args or {})
    except (OperationError, ValidationError, ValueError, KeyError) as exc:
        detail = exc.errors if isinstance(exc, ValidationError) else str(exc)
        return False, {"error": detail}
    except Exception as exc:  # pragma: no cover - defensive
        return False, {"error": f"{type(exc).__name__}: {exc}"}


def openai_tools() -> list[dict]:
    """Tool definitions in the OpenAI/DeepSeek function-calling shape."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        }
        for name, spec in TOOLS.items()
    ]


def mcp_tools() -> list[dict]:
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["parameters"],
        }
        for name, spec in TOOLS.items()
    ]


def summarize(result: dict, limit: int = 300) -> str:
    text = json.dumps(result, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"
