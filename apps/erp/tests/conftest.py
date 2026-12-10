from __future__ import annotations

import pytest

from erp.db import Database
from erp.seed import seed


@pytest.fixture(scope="session")
def demo_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("erp") / "demo.db"
    db = Database(path)
    db.create_all()
    with db.session() as session:
        seed(session)
        session.commit()
    yield db
    db.dispose()


@pytest.fixture()
def session(demo_db):
    session = demo_db.session()
    yield session
    session.rollback()
    session.close()


@pytest.fixture()
def client(demo_db):
    from fastapi.testclient import TestClient

    from erp.web.app import create_app

    app = create_app(demo_db)
    return TestClient(app)
