"""Video file as a live camera: paced at the file's fps, optionally looping."""
from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from engine.sources.base import Source, SourceError


class FileSource(Source):
    """options: loop (default True), realtime (default True: pace at the file fps), start_s."""

    kind = "file"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._cap = None
        self.file_fps = 25.0
        self._t0 = 0.0
        self._n = 0
        self.video_t = 0.0

    def open(self) -> None:
        self.close()
        path = self.url[7:] if self.url.startswith("file://") else self.url
        if not Path(path).exists():
            raise SourceError(f"file not found: {path}")
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            cap.release()
            raise SourceError(f"cannot open video {path}")
        fps = cap.get(cv2.CAP_PROP_FPS)
        self.file_fps = fps if fps and 1 <= fps <= 120 else 25.0
        if self.options.get("start_s"):
            cap.set(cv2.CAP_PROP_POS_MSEC, float(self.options["start_s"]) * 1000)
        self._cap = cap
        self._t0 = time.time()
        self._n = 0
        self.is_open = True
        self.last_error = None

    def _grab(self) -> np.ndarray | None:
        # decode-only the frames the consumer could never use (max_fps = camera fps cap)
        max_fps = float(self.options.get("max_fps") or 0)
        skip = max(1, int(round(self.file_fps / max_fps))) if max_fps > 0 else 1
        for _ in range(skip - 1):
            if not self._cap.grab():
                break
            self._n += 1
        ok, img = self._cap.read()
        if not ok:
            if not self.options.get("loop", True):
                raise SourceError("end of file")
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, img = self._cap.read()
            if not ok:
                raise SourceError("video unreadable")
        self.video_t = self._cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if self.options.get("realtime", True):
            self._n += 1
            due = self._t0 + self._n / self.file_fps
            delay = due - time.time()
            if delay > 0:
                time.sleep(delay)
            elif delay < -1.0:  # fell far behind (slow machine): resync instead of racing
                self._t0 = time.time() - self._n / self.file_fps
        return img

    def close(self) -> None:
        super().close()
        if self._cap is not None:
            self._cap.release()
        self._cap = None
