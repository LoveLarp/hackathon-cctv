"""Glue between a module and the platform's Services: settings, DB engine, time, exports."""
from __future__ import annotations

import csv
import io
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, create_engine

ALMATY = ZoneInfo("Asia/Almaty")


def clock_scale(services) -> float:
    """How many module-clock seconds pass per second of real motion: 1 live, `speedup` in a test job.
    Multiply physical tolerances (jitter, re-id windows, confirmation delays) by it; never legal limits."""
    try:
        v = float(getattr(services, "clock_scale", 1.0) or 1.0)
    except (TypeError, ValueError):
        return 1.0
    return v if v > 0 else 1.0


def get_engine(services, tables: list) -> object:
    """The platform hands its SQLModel engine through the `_db_engine` setting. Without one
    (unit tests, standalone runs) a private in-memory SQLite is used."""
    engine = None
    try:
        engine = services.setting("_db_engine")
    except Exception:
        engine = None
    if engine is None:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
    SQLModel.metadata.create_all(engine, tables=[t.__table__ for t in tables])
    _add_missing_columns(engine, [t.__table__ for t in tables])
    return engine


def _add_missing_columns(engine, tables: list) -> None:
    """create_all never alters an existing table: add nullable columns a newer model has gained."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(engine)
        for tbl in tables:
            have = {c["name"] for c in insp.get_columns(tbl.name)}
            for col in tbl.columns:
                if col.name not in have and col.nullable:
                    ddl = col.type.compile(dialect=engine.dialect)
                    with engine.begin() as conn:
                        conn.execute(text(f'ALTER TABLE "{tbl.name}" ADD COLUMN "{col.name}" {ddl}'))
    except Exception:  # noqa: BLE001  a failed migration must not stop the platform
        pass


class Settings:
    """Reads settings with a short cache. Dotted keys fall back to the nested object, so both
    `setting("yl.grace_1_4")` and `setting("yl")["grace_1_4"]` styles work."""

    def __init__(self, services, ttl: float = 5.0):
        self._s = services
        self._ttl = ttl
        self._cache: dict[str, tuple[float, object]] = {}

    def get(self, key: str, default=None):
        hit = self._cache.get(key)
        mono = time.monotonic()
        if hit and mono - hit[0] < self._ttl:
            return hit[1]
        val = self._lookup(key, default)
        self._cache[key] = (mono, val)
        return val

    def _lookup(self, key: str, default):
        try:
            v = self._s.setting(key, None)
        except Exception:
            v = None
        if v is None and "." in key:
            head, rest = key.split(".", 1)
            try:
                parent = self._s.setting(head, None)
            except Exception:
                parent = None
            if isinstance(parent, dict):
                v = parent.get(rest)
        return default if v is None else v

    def clear(self) -> None:
        self._cache.clear()


def fmt_dt(ts: float | None, tz: ZoneInfo = ALMATY) -> str:
    if ts is None:
        return "—"
    return datetime.fromtimestamp(ts, tz).strftime("%d.%m.%Y %H:%M:%S")


def fmt_duration(seconds: float | None) -> str:
    s = int(round(seconds or 0))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def fmt_kzt(amount: int | float) -> str:
    return f"{int(amount):,}".replace(",", " ") + " ₸"


def csv_bytes(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return ("﻿" + buf.getvalue()).encode("utf-8")   # BOM so Excel opens Cyrillic correctly


def snapshot_bytes(services, snapshot_id: int | None, kind: str) -> bytes | None:
    """JPEG bytes of a stored snapshot (`frame`, `car` or `plate`) via the optional
    `Services.snapshot_image(id, kind)`; None when unavailable."""
    if not snapshot_id:
        return None
    fn = getattr(services, "snapshot_image", None)
    if fn is None:
        return None
    try:
        return fn(snapshot_id, kind)
    except Exception:
        return None
