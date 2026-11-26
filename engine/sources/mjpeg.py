"""MJPEG over HTTP (multipart/x-mixed-replace). Frames are cut at JPEG SOI/EOI markers,
which works regardless of how a camera formats its multipart boundaries."""
from __future__ import annotations

import cv2
import numpy as np

from engine.sources.base import Source, SourceError, redact

_SOI, _EOI = b"\xff\xd8", b"\xff\xd9"


class MjpegSource(Source):
    """options: timeout_s (default 8), chunk (default 16 KiB), max_buffer (default 8 MiB)."""

    kind = "mjpeg"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._resp = None
        self._it = None
        self._buf = bytearray()

    def open(self) -> None:
        import requests

        self.close()
        auth = None
        if self.username:
            auth = requests.auth.HTTPDigestAuth(self.username, self.password) \
                if self.options.get("auth") == "digest" else (self.username, self.password)
        try:
            self._resp = requests.get(self.url, stream=True, auth=auth,
                                      timeout=float(self.options.get("timeout_s", 8)))
        except Exception as e:
            raise SourceError(f"mjpeg connect failed ({redact(self.url)}): {e}")
        if self._resp.status_code == 401 and auth and not isinstance(auth, requests.auth.HTTPDigestAuth):
            self._resp.close()
            self._resp = requests.get(self.url, stream=True, auth=requests.auth.HTTPDigestAuth(self.username, self.password),
                                      timeout=float(self.options.get("timeout_s", 8)))
        if self._resp.status_code != 200:
            code = self._resp.status_code
            self._resp.close()
            raise SourceError(f"mjpeg HTTP {code}")
        self._it = self._resp.iter_content(chunk_size=int(self.options.get("chunk", 16384)))
        self._buf.clear()
        self.is_open = True
        self.last_error = None

    def _grab(self) -> np.ndarray | None:
        max_buf = int(self.options.get("max_buffer", 8 << 20))
        while True:
            start = self._buf.find(_SOI)
            if start >= 0:
                end = self._buf.find(_EOI, start + 2)
                if end >= 0:
                    jpg = bytes(self._buf[start:end + 2])
                    del self._buf[:end + 2]
                    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        return img
                    continue
                if start > 0:
                    del self._buf[:start]
            elif len(self._buf) > 1:
                del self._buf[:-1]
            try:
                chunk = next(self._it)
            except StopIteration:
                raise SourceError("mjpeg stream ended")
            except Exception as e:
                raise SourceError(f"mjpeg read failed: {e}")
            if not chunk:
                continue
            self._buf.extend(chunk)
            if len(self._buf) > max_buf:
                self._buf.clear()

    def close(self) -> None:
        super().close()
        if self._resp is not None:
            try:
                self._resp.close()
            except Exception:
                pass
        self._resp = None
        self._it = None
