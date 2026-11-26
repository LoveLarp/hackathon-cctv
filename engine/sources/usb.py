"""USB / V4L2 camera by index (url "0", "1" or "/dev/video0")."""
from __future__ import annotations

import cv2
import numpy as np

from engine.sources.base import Source, SourceError


class UsbSource(Source):
    """options: width, height, fps (requested capture mode)."""

    kind = "usb"

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._cap = None

    def _index(self):
        u = str(self.url or "0").strip()
        if u.isdigit():
            return int(u)
        if u.startswith("/dev/video") and u[10:].isdigit():
            return int(u[10:])
        return u

    def open(self) -> None:
        self.close()
        idx = self._index()
        cap = cv2.VideoCapture(idx, cv2.CAP_V4L2) if isinstance(idx, int) else cv2.VideoCapture(idx)
        if not cap.isOpened():
            cap.release()
            raise SourceError(f"cannot open USB camera {idx}")
        for prop, key in ((cv2.CAP_PROP_FRAME_WIDTH, "width"), (cv2.CAP_PROP_FRAME_HEIGHT, "height"),
                          (cv2.CAP_PROP_FPS, "fps")):
            if key in self.options:
                cap.set(prop, float(self.options[key]))
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._cap = cap
        self.is_open = True
        self.last_error = None

    def _grab(self) -> np.ndarray | None:
        ok, img = self._cap.read()
        if not ok:
            raise SourceError("USB read failed")
        return img

    def close(self) -> None:
        super().close()
        if self._cap is not None:
            self._cap.release()
        self._cap = None
