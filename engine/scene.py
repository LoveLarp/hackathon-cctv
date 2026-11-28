"""Scene-change guard: notices when a camera's view moves (a PTZ camera turning, a knocked camera)
so drawn zones no longer match the picture.

A small blurred grey thumbnail of the frame is compared with a reference by normalised
correlation. Below `moved_corr` for `confirm` checks in a row the view counts as moved; it counts
as back once the correlation with the reference climbs above `back_corr` again. While the view is
steady the reference slowly follows it, so daylight changes and shadows don't trip the guard.
"""
from __future__ import annotations

import cv2
import numpy as np

THUMB = (64, 36)


def _thumb(img: np.ndarray) -> np.ndarray:
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    t = cv2.resize(g, THUMB, interpolation=cv2.INTER_AREA).astype(np.float32)
    t = cv2.GaussianBlur(t, (3, 3), 0)
    t -= t.mean()
    n = float(np.linalg.norm(t))
    return t / n if n > 1e-6 else t


class SceneGuard:
    def __init__(self, moved_corr: float = 0.55, back_corr: float = 0.75, confirm: int = 3,
                 follow: float = 0.05, check_every_s: float = 1.0):
        self.moved_corr = moved_corr
        self.back_corr = back_corr
        self.confirm = confirm
        self.follow = follow
        self.check_every_s = check_every_s
        self.ref: np.ndarray | None = None
        self.moved = False
        self.corr = 1.0
        self._low = 0
        self._last_check: float | None = None

    def reset(self) -> None:
        self.ref, self.moved, self.corr, self._low, self._last_check = None, False, 1.0, 0, None

    def update(self, img: np.ndarray, t: float) -> bool:
        """Feed a frame (media time `t`); returns True while the view is considered moved."""
        if self._last_check is not None and t - self._last_check < self.check_every_s and t >= self._last_check:
            return self.moved
        self._last_check = t
        cur = _thumb(img)
        if self.ref is None:
            self.ref = cur
            return False
        self.corr = float((cur * self.ref).sum())
        if not self.moved:
            if self.corr < self.moved_corr:
                self._low += 1
                if self._low >= self.confirm:
                    self.moved = True
            else:
                self._low = 0
                if self.corr > self.back_corr:      # steady: let the reference follow the light
                    r = (1 - self.follow) * self.ref + self.follow * cur
                    n = float(np.linalg.norm(r))
                    self.ref = r / n if n > 1e-6 else r
        elif self.corr > self.back_corr:
            self.moved, self._low = False, 0
        return self.moved
