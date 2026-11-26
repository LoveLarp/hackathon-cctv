"""Per-app shared state, reachable from routes as request.app.state.ctx."""
from __future__ import annotations

import collections
import logging
import secrets
import threading
import time
from pathlib import Path

from fastapi import Request
from sqlmodel import Session, select

from engine.platedb import PlateIndex, PlateRecord

from .hub import Hub
from .models import Plate
from .settings_store import SettingsStore


class RingLog(logging.Handler):
    """Keeps the last N formatted log lines for /api/system/logs."""

    def __init__(self, size: int = 2000):
        super().__init__(logging.INFO)
        self.lines: collections.deque[str] = collections.deque(maxlen=size)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record))
        except Exception:  # noqa: BLE001
            pass


class AppContext:
    def __init__(self, data_dir: Path, db, testing: bool):
        self.data_dir = data_dir
        self.db = db
        self.testing = testing
        self.secret = self._load_secret()
        self.settings = SettingsStore(db)
        self.hub = Hub()
        self.plate_index = PlateIndex()
        self.plates_lock = threading.Lock()
        self.started_ts = time.time()
        self.log = RingLog()
        self.adapter = None
        self.runtime = None
        self.jobs = None
        self.refresh_plates()

    def _load_secret(self) -> str:
        p = self.data_dir / "secret.key"
        if p.exists():
            return p.read_text().strip()
        key = secrets.token_hex(32)
        p.write_text(key)
        try:
            p.chmod(0o600)
        except OSError:
            pass
        return key

    def refresh_plates(self) -> None:
        with Session(self.db) as s:
            rows = s.exec(select(Plate)).all()
        self.plate_index.replace(PlateRecord(r.plate, r.category, r.valid_from, r.valid_to, r.owner) for r in rows)


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
