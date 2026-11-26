"""HTTP snapshot polling: GET a JPEG every `interval_s` (or 1/fps)."""
from __future__ import annotations

import time

import cv2
import numpy as np

from engine.sources.base import Source, SourceError, redact


class SnapshotSource(Source):
    """options: interval_s (default 1.0), timeout_s (default 5), auth "basic" | "digest"."""

    kind = "snapshot"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._session = None
        self._next = 0.0

    def open(self) -> None:
        import requests

        self.close()
        self._session = requests.Session()
        if self.username:
            self._session.auth = requests.auth.HTTPDigestAuth(self.username, self.password) \
                if self.options.get("auth") == "digest" else (self.username, self.password)
        self.is_open = True
        self._next = 0.0
        self._fetch()  # fail fast if the URL is wrong
        self._next = 0.0

    def _fetch(self) -> np.ndarray:
        import requests

        t0 = time.time()
        try:
            r = self._session.get(self.url, timeout=float(self.options.get("timeout_s", 5)))
            if r.status_code == 401 and not isinstance(self._session.auth, requests.auth.HTTPDigestAuth) and self.username:
                self._session.auth = requests.auth.HTTPDigestAuth(self.username, self.password)
                r = self._session.get(self.url, timeout=float(self.options.get("timeout_s", 5)))
        except Exception as e:
            raise SourceError(f"snapshot request failed ({redact(self.url)}): {e}")
        if r.status_code != 200:
            raise SourceError(f"snapshot HTTP {r.status_code}")
        img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise SourceError("snapshot is not an image")
        self.latency_ms = (time.time() - t0) * 1000
        return img

    def _grab(self) -> np.ndarray | None:
        interval = float(self.options.get("interval_s", 1.0))
        now = time.time()
        if now < self._next:
            time.sleep(self._next - now)
        self._next = time.time() + interval
        return self._fetch()

    def close(self) -> None:
        super().close()
        if self._session is not None:
            self._session.close()
        self._session = None
