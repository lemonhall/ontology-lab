from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from ..db import Database, from_env
from . import api, chat, contract, crm, crud, demo, governance, graph, mes, modeling, ontology, pages, semantics, whatif

STATIC_DIR = Path(__file__).parent / "static"


def create_app(db: Database | None = None) -> FastAPI:
    database = db or from_env()
    database.create_all()

    app = FastAPI(
        title="Ontology Lab ERP",
        description="实验性制造业 ERP：正交模块齐全、本体优先、深度刻意做浅。",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.db = database
    app.state.chats = {}
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    app.include_router(pages.router)
    app.include_router(crud.router)
    app.include_router(api.router)
    app.include_router(chat.router)
    app.include_router(demo.router)
    app.include_router(crm.router)
    app.include_router(mes.router)
    app.include_router(semantics.router)
    app.include_router(contract.router)
    app.include_router(whatif.router)
    app.include_router(graph.router)
    app.include_router(modeling.router)
    app.include_router(ontology.router)
    app.include_router(governance.router)
    return app
