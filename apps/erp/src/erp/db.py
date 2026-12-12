from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


class Database:
    """One SQLite file, one connection pool, one declarative base."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            f"sqlite:///{self.path.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

        @event.listens_for(self.engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver detail
            cur = dbapi_connection.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

    def create_all(self) -> None:
        from .engine.migrate import ensure_schema
        self.schema = ensure_schema(self.engine)

    def drop_all(self) -> None:
        # The ontology contains a legitimate reference cycle
        # (department.manager → employee.department), so FK enforcement is
        # relaxed for the drop and restored immediately after.
        with self.engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            Base.metadata.drop_all(conn)
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")

    def session(self):
        return self.Session()

    def dispose(self) -> None:
        self.engine.dispose()


def from_env() -> Database:
    from .config import DB_PATH

    return Database(DB_PATH)
