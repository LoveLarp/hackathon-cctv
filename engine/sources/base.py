"""Common camera source interface and helpers."""
from __future__ import annotations

import random
import threading
import time
from abc import ABC, abstractmethod
from urllib.parse import quote, urlsplit, urlunsplit

import numpy as np

from engine.types import Frame


class SourceError(RuntimeError):
    pass


class Source(ABC):
    """open() → read() repeatedly → close().

    read() blocks until the next frame is available (or a short timeout) and returns a Frame,
    or None if the source produced nothing this time. It raises SourceError when the
    connection is broken; the caller (CameraManager) then reconnects with backoff.
    """

    kind: str = "base"

    def __init__(self, camera_id: int = 0, url: str = "", username: str = "", password: str = "",
                 options: dict | None = None):
        self.camera_id = camera_id
        self.url = url
        self.username = username or ""
        self.password = password or ""
        self.options = dict(options or {})
        self.seq = 0
        self.width = 0
        self.height = 0
        self.is_open = False
        self._fps = 0.0
        self._last_ts = 0.0
        self.last_error: str | None = None
        self.latency_ms: float | None = None

    # -------- subclass API
    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def _grab(self) -> np.ndarray | None:
        """Return the next BGR image, None if nothing yet, raise SourceError when broken."""

    def close(self) -> None:
        self.is_open = False

    # -------- shared
    def read(self) -> Frame | None:
        if not self.is_open:
            raise SourceError("source not open")
        t0 = time.time()
        img = self._grab()
        if img is None:
            return None
        now = time.time()
        if self.latency_ms is None or self.kind in ("snapshot",):
            self.latency_ms = (now - t0) * 1000.0
        if self._last_ts:
            dt = now - self._last_ts
            if dt > 0:
                inst = 1.0 / dt
                self._fps = inst if self._fps == 0 else self._fps * 0.9 + inst * 0.1
        self._last_ts = now
        self.height, self.width = img.shape[:2]
        self.seq += 1
        return Frame(camera_id=self.camera_id, ts=now, image=img, seq=self.seq)

    @property
    def fps(self) -> float:
        if self._last_ts and time.time() - self._last_ts > 5:
            return 0.0
        return round(self._fps, 2)

    def health(self) -> dict:
        return {"state": "online" if self.is_open and self._last_ts and time.time() - self._last_ts < 10
                else ("connecting" if self.is_open else "offline"),
                "fps": self.fps,
                "latency_ms": None if self.latency_ms is None else round(self.latency_ms),
                "last_frame_ts": self._last_ts,
                "error": self.last_error}

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *a):
        self.close()


def with_credentials(url: str, username: str, password: str) -> str:
    """Insert user:pass into a URL that has none (rtsp/http)."""
    if not username:
        return url
    parts = urlsplit(url)
    if not parts.scheme or "@" in parts.netloc:
        return url
    cred = quote(username, safe="")
    if password:
        cred += ":" + quote(password, safe="")
    return urlunsplit((parts.scheme, f"{cred}@{parts.netloc}", parts.path, parts.query, parts.fragment))


def redact(url: str) -> str:
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url
    host = parts.netloc.rsplit("@", 1)[1]
    return urlunsplit((parts.scheme, f"***@{host}", parts.path, parts.query, parts.fragment))


class Backoff:
    """Exponential backoff with jitter: 1, 2, 4, ... capped at `cap` seconds."""

    def __init__(self, base: float = 1.0, cap: float = 30.0, factor: float = 2.0, jitter: float = 0.2):
        self.base, self.cap, self.factor, self.jitter = base, cap, factor, jitter
        self.attempt = 0

    def next_delay(self) -> float:
        d = min(self.cap, self.base * (self.factor ** self.attempt))
        self.attempt += 1
        return d * (1.0 + random.uniform(-self.jitter, self.jitter))

    def reset(self) -> None:
        self.attempt = 0

    def wait(self, stop: threading.Event) -> bool:
        """Sleep for the next delay; returns False if `stop` was set meanwhile."""
        return not stop.wait(self.next_delay())
