"""Fair multi-camera scheduler with a motion gate and a global CPU budget.

Workers call `acquire()` to get the next (camera_id, Frame) to process and `release()` when done.
Rules:
  * a camera is never processed by two workers at once (tracker state is sequential)
  * only frames newer than the last processed one are handed out
  * each camera runs at most at its fps cap; an idle camera (no motion, nothing moving) drops to
    `idle_fps`; among the cameras that are due, the one served longest ago goes first (round robin)
  * when process CPU exceeds the budget, every interval is stretched by a common factor
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from engine.types import Frame

FrameGetter = Callable[[int], "Frame | None"]


class MotionGate:
    """Cheap motion test on a tiny grey thumbnail of (an ROI of) the frame."""

    def __init__(self, width: int = 96, pixel_thresh: int = 18, area_frac: float = 0.004, hold_s: float = 3.0):
        self.width = width
        self.pixel_thresh = pixel_thresh
        self.area_frac = area_frac
        self.hold_s = hold_s
        self._prev: np.ndarray | None = None
        self.last_motion = 0.0
        self.level = 0.0

    def update(self, image: np.ndarray, now: float, roi: tuple[float, float, float, float] | None = None) -> bool:
        img = image
        if roi is not None:
            x1, y1, x2, y2 = (int(v) for v in roi)
            if x2 > x1 + 8 and y2 > y1 + 8:
                img = image[y1:y2, x1:x2]
        h, w = img.shape[:2]
        tw = self.width
        th = max(8, int(round(h * tw / max(1, w))))
        small = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
        grey = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        moving = True
        if self._prev is not None and self._prev.shape == grey.shape:
            diff = cv2.absdiff(grey, self._prev)
            self.level = float((diff > self.pixel_thresh).mean())
            moving = self.level >= self.area_frac
        self._prev = grey
        if moving:
            self.last_motion = now
        return self.active(now)

    def active(self, now: float) -> bool:
        return now - self.last_motion <= self.hold_s


@dataclass
class _CamSched:
    cam_id: int
    fps_cap: float = 8.0
    roi: tuple | None = None
    last_seq: int = -1
    last_served: float = 0.0
    slot: float = 0.0
    busy: bool = False
    gate: MotionGate = field(default_factory=MotionGate)
    tracks_moving: bool = False
    checked_seq: int = -1
    processed: int = 0
    fps_ema: float = 0.0
    last_done: float = 0.0
    dropped: int = 0


class Scheduler:
    def __init__(self, get_frame: FrameGetter, idle_fps: float = 1.0, cpu_budget_pct: float = 80.0,
                 motion_gate: bool = True, clock: Callable[[], float] = time.time,
                 cpu_sampler: Callable[[], float] | None = None):
        self.get_frame = get_frame
        self.idle_fps = idle_fps
        self.cpu_budget_pct = cpu_budget_pct
        self.motion_gate = motion_gate
        self.clock = clock
        self.factor = 1.0                     # global slow-down from the CPU budget
        self.cpu_pct = 0.0
        self._cams: dict[int, _CamSched] = {}
        self._cv = threading.Condition()
        self._rr = 0
        self._cpu_sampler = cpu_sampler or _default_cpu_sampler()
        self._last_cpu_check = 0.0
        self._closed = False

    # ------------------------------------------------------------ registry
    def set_camera(self, cam_id: int, fps_cap: float = 8.0, roi: tuple | None = None) -> None:
        with self._cv:
            c = self._cams.get(cam_id)
            if c is None:
                c = self._cams[cam_id] = _CamSched(cam_id)
            c.fps_cap = max(0.2, float(fps_cap or 8.0))
            c.roi = roi
            self._cv.notify_all()

    def set_roi(self, cam_id: int, roi: tuple | None) -> None:
        c = self._cams.get(cam_id)
        if c is not None:
            c.roi = roi

    def remove_camera(self, cam_id: int) -> None:
        with self._cv:
            self._cams.pop(cam_id, None)

    def report_tracks(self, cam_id: int, any_moving: bool) -> None:
        c = self._cams.get(cam_id)
        if c is not None:
            c.tracks_moving = any_moving

    def close(self) -> None:
        with self._cv:
            self._closed = True
            self._cv.notify_all()

    # ------------------------------------------------------------ core
    def _interval(self, c: _CamSched, now: float) -> float:
        fps = c.fps_cap
        if self.motion_gate and not c.tracks_moving and not c.gate.active(now):
            fps = min(fps, self.idle_fps)
        return self.factor / fps

    def _update_budget(self, now: float) -> None:
        if now - self._last_cpu_check < 1.0:
            return
        self._last_cpu_check = now
        try:
            self.cpu_pct = float(self._cpu_sampler())
        except Exception:
            return
        if self.cpu_pct > self.cpu_budget_pct:
            self.factor = min(20.0, self.factor * 1.15)
        elif self.cpu_pct < self.cpu_budget_pct * 0.85:
            self.factor = max(1.0, self.factor / 1.1)

    def _pick(self, now: float) -> tuple[_CamSched, Frame] | tuple[None, float]:
        """Best due camera with a new frame, else (None, seconds until something may be due)."""
        best, best_key, soonest = None, None, 0.5
        for c in self._cams.values():
            if c.busy:
                continue
            f = self.get_frame(c.cam_id)
            if f is not None and f.seq < c.last_seq:
                # seq went backwards: the camera's source was rebuilt and counts from 1 again
                c.last_seq = 0
                c.checked_seq = 0
            if f is None or f.seq <= c.last_seq:
                continue
            if f.seq != c.checked_seq and self.motion_gate:
                c.checked_seq = f.seq
                c.gate.update(f.image, now, c.roi)
            interval = self._interval(c, now)
            due = c.slot + interval
            if due > now:
                soonest = min(soonest, due - now)
                continue
            # earliest deadline first == round robin among due cameras; stable tie-break on id
            key = (due, c.last_served, c.cam_id)
            if best_key is None or key < best_key:
                best, best_key = (c, f, due, interval), key
        if best is None:
            return None, soonest
        c, f, due, interval = best
        # keep a steady cadence without bursting to catch up after a long gap
        c.slot = due if now - due < interval else now
        return c, f

    def acquire(self, timeout: float = 1.0) -> tuple[int, Frame] | None:
        deadline = time.monotonic() + timeout
        with self._cv:
            while not self._closed:
                now = self.clock()
                self._update_budget(now)
                c, f = self._pick(now)
                if c is not None:
                    c.busy = True
                    c.dropped += max(0, f.seq - c.last_seq - 1) if c.last_seq >= 0 else 0
                    c.last_seq = f.seq
                    c.last_served = now
                    return c.cam_id, f
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self._cv.wait(min(left, max(0.005, f)))
        return None

    def release(self, cam_id: int) -> None:
        with self._cv:
            c = self._cams.get(cam_id)
            if c is not None:
                c.busy = False
                now = self.clock()
                if c.last_done:
                    dt = now - c.last_done
                    if dt > 0:
                        c.fps_ema = 1 / dt if c.fps_ema == 0 else c.fps_ema * 0.8 + (1 / dt) * 0.2
                c.last_done = now
                c.processed += 1
            self._cv.notify_all()

    # ------------------------------------------------------------ stats
    def stats(self) -> dict:
        now = self.clock()
        with self._cv:
            return {"factor": round(self.factor, 2), "cpu_pct": round(self.cpu_pct, 1),
                    "cameras": {cid: {"processed": c.processed, "fps": round(c.fps_ema if now - c.last_done < 5 else 0.0, 2),
                                      "motion": c.gate.active(now), "moving_tracks": c.tracks_moving,
                                      "skipped_frames": c.dropped}
                                for cid, c in self._cams.items()}}


def _default_cpu_sampler() -> Callable[[], float]:
    """This process's CPU as a % of the whole machine (100 = every core busy)."""
    try:
        import os

        import psutil

        proc = psutil.Process()
        ncpu = os.cpu_count() or 1
        proc.cpu_percent(None)
        return lambda: proc.cpu_percent(None) / ncpu
    except Exception:  # pragma: no cover
        return lambda: 0.0
