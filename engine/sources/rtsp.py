"""RTSP source: PyAV (FFmpeg) with per-source options; OpenCV fallback."""
from __future__ import annotations

import logging
import time

import numpy as np

from engine.sources.base import Source, SourceError, redact, with_credentials

log = logging.getLogger(__name__)


class RtspSource(Source):
    """options: transport "tcp" (default) | "udp"; timeout_s (default 8); backend "av" | "opencv"."""

    kind = "rtsp"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._container = None
        self._frames = None
        self._cap = None

    def open(self) -> None:
        self.close()
        url = with_credentials(self.url, self.username, self.password)
        transport = str(self.options.get("transport", "tcp")).lower()
        timeout_us = str(int(float(self.options.get("timeout_s", 8)) * 1_000_000))
        backend = self.options.get("backend", "av")
        if backend == "av":
            try:
                import av

                opts = {"rtsp_transport": transport, "timeout": timeout_us, "fflags": "nobuffer",
                        "flags": "low_delay", "max_delay": "500000"}
                self._container = av.open(url, options=opts, timeout=float(self.options.get("timeout_s", 8)))
                vs = self._container.streams.video[0]
                vs.thread_type = "AUTO"
                self._frames = self._container.decode(vs)
                self.is_open = True
                self.last_error = None
                return
            except Exception as e:
                self._container = None
                self.last_error = f"rtsp open failed ({redact(self.url)}): {e}"
                log.info(self.last_error)
        # OpenCV fallback (FFmpeg backend; transport via its env option)
        import os

        import cv2

        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = f"rtsp_transport;{transport}"
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if not cap.isOpened():
            cap.release()
            raise SourceError(self.last_error or f"cannot open {redact(self.url)}")
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._cap = cap
        self.is_open = True
        self.last_error = None

    def _grab(self) -> np.ndarray | None:
        if self._frames is not None:
            try:
                f = next(self._frames)
            except StopIteration:
                raise SourceError("rtsp stream ended")
            except Exception as e:
                raise SourceError(f"rtsp read failed: {e}")
            return f.to_ndarray(format="bgr24")
        if self._cap is not None:
            ok, img = self._cap.read()
            if not ok:
                raise SourceError("rtsp read failed")
            return img
        raise SourceError("not open")

    def close(self) -> None:
        super().close()
        if self._container is not None:
            try:
                self._container.close()
            except Exception:
                pass
        self._container = None
        self._frames = None
        if self._cap is not None:
            self._cap.release()
        self._cap = None
