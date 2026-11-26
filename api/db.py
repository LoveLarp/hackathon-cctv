"""SQLite engine (WAL) and session helpers shared by the platform and the modules."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine


def make_engine(path: Path | str) -> Engine:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 15},
                        pool_pre_ping=True)

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=15000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


def create_all(eng: Engine) -> None:
    """Create every table registered on SQLModel.metadata (platform + imported modules)."""
    from . import models  # noqa: F401  (registers platform tables)

    SQLModel.metadata.create_all(eng)


@contextmanager
def session_scope(eng: Engine) -> Iterator[Session]:
    with Session(eng, expire_on_commit=False) as s:
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
