"""Per-app shared state, reachable from routes as request.app.state.ctx."""
from __future__ import annotations

import collections
import logging
import secrets
import time
from pathlib import Path

from fastapi import Request

from .hub import Hub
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
        self.started_ts = time.time()
        self.log = RingLog()
        self.adapter = None
        self.runtime = None
        self.jobs = None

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


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
