"""Per-camera tracking: ByteTrack (Roboflow `trackers`, the successor of supervision's ByteTrack)
plus our own motion state per track (smoothed speed, stationarity with hysteresis).

Speed convention: `Track.speed_px_s` is the smoothed centroid speed expressed in pixels per
second *for a box 100 px tall* (px/s * 100 / box_height). It is distance-invariant, so one
"stationary" threshold works for near and far cars. 1 box-height per second == 100.
"""
from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from engine.types import Detection, Frame, Track, VehicleClass

log = logging.getLogger(__name__)

REF_BOX_H = 100.0
_CLASSES = [VehicleClass.car, VehicleClass.truck, VehicleClass.bus, VehicleClass.motorcycle]
_CLS_INDEX = {c: i for i, c in enumerate(_CLASSES)}


@dataclass
class MotionParams:
    window_s: float = 1.0          # displacement window for the raw speed (cancels box jitter)
    tau_s: float = 0.6             # EMA time constant for the smoothed speed
    still_speed: float = 8.0       # normalised speed below which the car counts as still
    move_speed: float = 25.0       # normalised speed above which a still car counts as moving again
    enter_s: float = 1.5           # must stay below still_speed this long to become stationary
    exit_s: float = 0.8            # must stay above move_speed this long to stop being stationary
    drift_frac: float = 0.6        # or: drifted this many box heights from where it stopped


@dataclass
class MotionState:
    """Pure stationarity state machine, driven by (media_t, bbox). Testable without a detector.

    `t` is media time (seconds of real motion); `ts` is the reported clock (may be scaled).
    """
    p: MotionParams = field(default_factory=MotionParams)
    speed: float = 0.0
    stationary_since: float | None = None
    _hist: deque = field(default_factory=lambda: deque(maxlen=64))
    _last_t: float | None = None
    _below_since: tuple[float, float] | None = None   # (media_t, ts) when speed first fell below still_speed
    _above_since: float | None = None
    _stop_anchor: tuple[float, float, float] | None = None  # cx, cy, h where it stopped

    def update(self, t: float, ts: float, bbox: tuple[float, float, float, float]) -> None:
        x1, y1, x2, y2 = bbox
        cx, cy, h = (x1 + x2) / 2, (y1 + y2) / 2, max(1.0, y2 - y1)
        self._hist.append((t, cx, cy, h))
        while len(self._hist) > 2 and t - self._hist[1][0] >= self.p.window_s:
            self._hist.popleft()
        t0, x0, y0, h0 = self._hist[0]
        dt = t - t0
        if dt > 1e-6:
            hm = (h + h0) / 2
            raw = math.hypot(cx - x0, cy - y0) / dt * REF_BOX_H / hm
            step = t - self._last_t if self._last_t is not None else dt
            a = 1.0 - math.exp(-max(step, 1e-3) / self.p.tau_s)
            self.speed = self.speed + a * (raw - self.speed) if self._last_t is not None else raw
        self._last_t = t

        if self.stationary_since is None:
            if self.speed < self.p.still_speed:
                if self._below_since is None:
                    self._below_since = (t, ts)
                if t - self._below_since[0] >= self.p.enter_s:
                    self.stationary_since = self._below_since[1]
                    self._stop_anchor = (cx, cy, h)
                    self._above_since = None
            else:
                self._below_since = None
        else:
            drift = 0.0
            if self._stop_anchor is not None:
                ax, ay, ah = self._stop_anchor
                drift = math.hypot(cx - ax, cy - ay) / max(ah, 1.0)
            if self.speed > self.p.move_speed:
                if self._above_since is None:
                    self._above_since = t
                moving = t - self._above_since >= self.p.exit_s
            else:
                self._above_since = None
                moving = False
            if moving or drift > self.p.drift_frac:
                self.stationary_since = None
                self._below_since = None
                self._above_since = None
                self._stop_anchor = None


@dataclass
class _TrackState:
    track: Track
    motion: MotionState
    missed: int = 0
    best_crop_score: float = -1.0


class CameraTracker:
    """One per camera. `update(frame, detections)` → (active tracks, ended tracks)."""

    def __init__(self, camera_id: int, lost_frames: int = 30, fps_hint: float = 10.0,
                 motion: MotionParams | None = None, min_conf: float = 0.25):
        self.camera_id = camera_id
        self.lost_frames = lost_frames
        self.motion_params = motion or MotionParams()
        self.min_conf = min_conf
        self.fps_hint = fps_hint
        self._states: dict[int, _TrackState] = {}
        self._bt = None
        self._id_base = 0
        self._reset_bt()

    def _reset_bt(self) -> None:
        from trackers import ByteTrackTracker

        self._bt = ByteTrackTracker(lost_track_buffer=self.lost_frames, frame_rate=self.fps_hint,
                                    track_activation_threshold=0.4, minimum_consecutive_frames=2,
                                    minimum_iou_threshold=0.1, high_conf_det_threshold=0.5)

    def reset(self) -> list[Track]:
        ended = [s.track for s in self._states.values()]
        self._states.clear()
        # ByteTrack restarts its ids at 0; offset them so ids stay unique per camera
        self._id_base += 1_000_000
        self._reset_bt()
        return ended

    def update(self, frame: Frame, dets: list[Detection], clock_scale: float = 1.0) -> tuple[list[Track], list[Track]]:
        import supervision as sv

        media_t = frame.ts / clock_scale if clock_scale > 0 else frame.ts
        dets = [d for d in dets if d.conf >= self.min_conf]
        if dets:
            sd = sv.Detections(xyxy=np.array([d.bbox for d in dets], dtype=np.float32),
                               confidence=np.array([d.conf for d in dets], dtype=np.float32),
                               class_id=np.array([_CLS_INDEX[d.cls] for d in dets], dtype=int))
        else:
            sd = sv.Detections.empty()
        out = self._bt.update(sd)

        seen: set[int] = set()
        active: list[Track] = []
        ids = out.tracker_id if out.tracker_id is not None else []
        for i, tid in enumerate(ids):
            if int(tid) < 0:
                continue
            tid = int(tid) + self._id_base
            bbox = tuple(float(v) for v in out.xyxy[i])
            cls = _CLASSES[int(out.class_id[i])] if out.class_id is not None else VehicleClass.car
            conf = float(out.confidence[i]) if out.confidence is not None else 1.0
            st = self._states.get(tid)
            if st is None:
                tr = Track(camera_id=self.camera_id, track_id=tid, bbox=bbox, cls=cls, conf=conf,
                           first_ts=frame.ts, last_ts=frame.ts, speed_px_s=0.0, stationary_since=None)
                st = _TrackState(tr, MotionState(self.motion_params))
                self._states[tid] = st
            tr = st.track
            tr.bbox, tr.conf, tr.last_ts = bbox, conf, frame.ts
            # class: keep the first confident class, let a much stronger detection override it
            if cls != tr.cls and conf > 0.6:
                tr.cls = cls
            st.motion.update(media_t, frame.ts, bbox)
            tr.speed_px_s = round(st.motion.speed, 2)
            tr.stationary_since = st.motion.stationary_since
            st.missed = 0
            seen.add(tid)
            active.append(tr)

        ended: list[Track] = []
        for tid in list(self._states):
            if tid in seen:
                continue
            st = self._states[tid]
            st.missed += 1
            if st.missed > self.lost_frames:
                ended.append(st.track)
                del self._states[tid]
            else:
                # briefly occluded: keep reporting it at its last box so zone/space state stays stable
                active.append(st.track)
        return active, ended

    def crop_score(self, track_id: int) -> float:
        st = self._states.get(track_id)
        return st.best_crop_score if st else -1.0

    def set_crop_score(self, track_id: int, score: float) -> None:
        st = self._states.get(track_id)
        if st:
            st.best_crop_score = score
