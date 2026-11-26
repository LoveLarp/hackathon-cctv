"""Yellow Line Guard: timers per (camera, zone, track) on yellow markings 1.4 / 1.10 / 1.17.

Lifecycle of one record: idle → in_zone → counting ⇄ paused → violation → ended.
- in_zone: the track's anchor is inside the polygon but the car is moving.
- counting: the car is stationary (Track.stationary_since); elapsed time grows.
- paused: the zone is congested, so elapsed time is frozen.
- violation: elapsed passed the limit; a pending violation row exists.
- ended: the car moved for more than JITTER_S, or it left the zone / its track ended and no
  new track took its place within yl.reid_window_s (default 30 s). A new track that becomes
  stationary where the old box stood (IoU ≥ 0.5, or anchor within half a box height) continues
  the old record: same start time, same violation, plate kept if the new read is NA. A short wobble (moving or stepping out of the polygon for ≤ JITTER_S) keeps
  the record and its timer as they were.

Events: zone_enter and stationary when a car first stops in the zone (cars driving through
stay silent), violation_candidate at the limit, zone_exit when such a record ends.
Snapshots: violation_start when counting starts, violation at the limit, zone_exit when a
violation ends.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from fastapi import APIRouter
from sqlmodel import Session, select

from engine.types import NA_PLATE, Event, Track, TrackUpdate, Zone
from modules.common.geometry import point_in_polygon
from modules.common.plates import is_known
from modules.common.runtime import Settings, get_engine

from . import rules
from .models import YLViolation


@dataclass
class _Rec:
    camera_id: int
    zone_id: int
    track_id: int
    zone_kind: str
    entered_ts: float
    last_ts: float
    last_in_ts: float
    state: str = "in_zone"
    count_start: float | None = None
    elapsed: float = 0.0
    moving_since: float | None = None
    limit_s: float = 0.0
    violation_id: int | None = None
    start_snapshot: int | None = None
    plate: str = NA_PLATE
    exempt: bool = False
    announced: bool = False
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    orphaned_ts: float | None = None


class YellowLineModule:
    name = "yellow_line"
    zone_kinds = rules.YELLOW_KINDS

    def __init__(self) -> None:
        self.services = None
        self.engine = None
        self.settings: Settings | None = None
        self._lock = threading.RLock()
        self._recs: dict[tuple[int, int, int], _Rec] = {}
        # counting/violation records whose track vanished; a new track at the same box within
        # yl.reid_window_s takes them over (tracker id churn), otherwise they end
        self._orphans: list[_Rec] = []
        self._cat_cache: dict[str, tuple[float, str | None]] = {}
        self._router: APIRouter | None = None

    # ------------------------------------------------------------------ protocol
    def start(self, services) -> None:
        self.services = services
        self.settings = Settings(services)
        self.engine = get_engine(services, [YLViolation])

    def router(self) -> APIRouter:
        if self._router is None:
            from .router import build_router
            self._router = build_router(self)
        return self._router

    def on_tick(self, now: float) -> None:
        return None

    def live_state(self, camera_id: int | None) -> dict:
        with self._lock:
            items = [
                {"camera_id": r.camera_id, "zone_id": r.zone_id, "track_id": r.track_id, "plate": r.plate,
                 "elapsed_s": round(r.elapsed, 1), "limit_s": r.limit_s, "state": r.state}
                for r in self._recs.values()
                if r.state in ("counting", "paused", "violation") and not r.exempt
                and (camera_id is None or r.camera_id == camera_id)
            ]
        out = {"items": items, "timers": items}
        if camera_id is not None:
            out["camera_id"] = camera_id
        return out

    # ------------------------------------------------------------------ helpers
    def setting(self, key: str, default=None):
        return self.settings.get(key, default) if self.settings else default

    def _category(self, plate: str) -> str | None:
        if not is_known(plate):
            return None
        hit = self._cat_cache.get(plate)
        mono = time.monotonic()
        if hit and mono - hit[0] < 30:
            return hit[1]
        try:
            cat = self.services.plate_category(plate)
        except Exception:
            cat = None
        self._cat_cache[plate] = (mono, cat)
        return cat

    def _emit(self, type_: str, update: TrackUpdate, zone: Zone, track: Track | None, rec: _Rec,
              data: dict | None = None, snaps: list[int] | None = None) -> None:
        try:
            self.services.emit(Event(
                type=type_, camera_id=update.frame.camera_id, ts=update.frame.ts, module="yellow_line",
                zone_id=zone.id, track_id=rec.track_id, plate=rec.plate,
                attrs=track.attrs if track else None, data=data or {}, snapshot_ids=snaps or [],
            ))
        except Exception:
            pass

    def _snap(self, update: TrackUpdate, track: Track | None, zone: Zone, reason: str) -> int | None:
        try:
            return self.services.snapshot(update, track, zone, reason)
        except Exception:
            return None

    def is_repeat(self, s: Session, plate: str, at_ts: float, exclude_id: int | None = None) -> bool:
        if not is_known(plate):
            return False
        q = select(YLViolation.id).where(
            YLViolation.plate == plate, YLViolation.status == "confirmed",
            YLViolation.flagged_ts >= at_ts - rules.REPEAT_WINDOW_S, YLViolation.flagged_ts <= at_ts,
        )
        if exclude_id is not None:
            q = q.where(YLViolation.id != exclude_id)
        return s.exec(q.limit(1)).first() is not None

    def apply_fine(self, s: Session, v: YLViolation) -> None:
        v.repeat = self.is_repeat(s, v.plate, v.flagged_ts, v.id)
        v.fine_mrp, v.fine_kzt = rules.fine_for(v.repeat, int(self.setting("mrp_kzt", 4325)))

    # ------------------------------------------------------------------ frames
    def on_update(self, update: TrackUpdate) -> None:
        if self.services is None:
            return
        cam = update.frame.camera_id
        ts = update.frame.ts
        try:
            zones = [z for z in self.services.zones(cam) if z.kind in rules.YELLOW_KINDS]
        except Exception:
            zones = []
        pct = float(self.setting("yl.congestion_pct", 60))
        window = float(self.setting("yl.reid_window_s", rules.REID_WINDOW_S))
        with self._lock:
            live = {t.track_id: t for t in update.tracks}
            by_zone = {z.id: z for z in zones}
            plan = []
            seen: set[tuple[int, int, int]] = set()
            for zone in zones:
                members = [t for t in update.tracks if point_in_polygon(t.anchor, zone.polygon)]
                n_still = sum(1 for t in members if t.stationary_since is not None)
                congested = rules.is_congested(len(members), n_still, pct)
                plan.append((zone, members, congested, rules.limit_for(zone, self.setting)))
                seen.update((cam, zone.id, t.track_id) for t in members)
            # records whose track is gone or out of the zone: orphan the timed ones first, so a
            # replacement track in this very frame can already take them over
            ended_ids = {t.track_id for t in update.ended}
            for key in [k for k in self._recs if k[0] == cam and k not in seen]:
                rec = self._recs[key]
                zone = by_zone.get(rec.zone_id)
                gone = rec.track_id in ended_ids or zone is None
                if gone or ts - rec.last_in_ts > rules.JITTER_S:
                    if zone is not None and rec.count_start is not None and window > 0:
                        del self._recs[key]
                        rec.orphaned_ts = rec.last_in_ts
                        self._orphans.append(rec)
                        continue
                    track = live.get(rec.track_id) or next(
                        (t for t in update.ended if t.track_id == rec.track_id), None)
                    self._finish(update, zone, track, rec, rec.last_in_ts)
            for zone, members, congested, limit in plan:
                for t in members:
                    self._step(update, zone, t, (cam, zone.id, t.track_id), ts, congested, limit, window)
            for rec in [o for o in self._orphans if o.camera_id == cam]:
                zone = by_zone.get(rec.zone_id)
                if zone is None or ts - rec.orphaned_ts > window:
                    self._orphans.remove(rec)
                    self._finish(update, zone, None, rec, rec.last_in_ts)

    def _adopt(self, rec: _Rec, t: Track, ts: float, window: float, congested: bool) -> bool:
        """Continue an orphaned record of the same (camera, zone) if `t` sits where it stood."""
        best, best_score = None, -1.0
        for o in self._orphans:
            if (o.camera_id, o.zone_id) != (rec.camera_id, rec.zone_id) or ts - o.orphaned_ts > window:
                continue
            ok, score = rules.same_spot(o.bbox, t.bbox)
            if ok and score > best_score:
                best, best_score = o, score
        if best is None:
            return False
        self._orphans.remove(best)
        gap = max(0.0, ts - best.last_ts)
        new_plate = rec.plate
        for f in ("entered_ts", "count_start", "elapsed", "violation_id", "start_snapshot", "announced",
                  "state", "exempt"):
            setattr(rec, f, getattr(best, f))
        if not congested:
            rec.elapsed += gap
        rec.moving_since = None
        rec.plate = new_plate if is_known(new_plate) else best.plate
        if rec.violation_id is not None and rec.plate != best.plate:
            self._update_violation_plate(rec, t)
        return True

    def _step(self, update: TrackUpdate, zone: Zone, t: Track, key, ts: float,
              congested: bool, limit: float, window: float = rules.REID_WINDOW_S) -> None:
        rec = self._recs.get(key)
        plate = t.plate.text if t.plate and t.plate.text else NA_PLATE
        if rec is None:
            rec = _Rec(camera_id=key[0], zone_id=zone.id, track_id=t.track_id, zone_kind=zone.kind,
                       entered_ts=ts, last_ts=ts, last_in_ts=ts, plate=plate)
            self._recs[key] = rec
        dt = max(0.0, ts - rec.last_ts)
        rec.last_ts = ts
        rec.last_in_ts = ts
        rec.limit_s = limit
        rec.bbox = tuple(t.bbox)
        if rec.count_start is None and t.stationary_since is not None and self._orphans:
            if self._adopt(rec, t, ts, window, congested):
                dt = 0.0
        if plate != rec.plate and (rec.plate == NA_PLATE or is_known(plate)):
            rec.plate = plate
            if rec.violation_id is not None:
                self._update_violation_plate(rec, t)

        if rec.violation_id is None:
            rec.exempt = rules.is_exempt(zone.kind, t.cls, self._category(rec.plate))
            if rec.exempt:
                rec.state, rec.count_start, rec.elapsed, rec.moving_since = "in_zone", None, 0.0, None
                return

        if t.stationary_since is not None:
            rec.moving_since = None
            if rec.count_start is None:
                rec.count_start = t.stationary_since
                rec.elapsed = 0.0 if congested else max(0.0, ts - t.stationary_since)
                rec.state = "counting"
                rec.start_snapshot = self._snap(update, t, zone, "violation_start")
                if not rec.announced:   # passing traffic stays silent; a car that stops is announced
                    rec.announced = True
                    self._emit("zone_enter", update, zone, t, rec, {"zone_kind": zone.kind})
                self._emit("stationary", update, zone, t, rec, {"zone_kind": zone.kind, "limit_s": limit},
                           [rec.start_snapshot] if rec.start_snapshot else [])
            elif not congested:
                rec.elapsed += dt
            if rec.violation_id is None:
                rec.state = "paused" if congested else "counting"
                if rec.elapsed > limit:
                    self._flag(update, zone, t, rec, ts)
            return

        # moving
        if rec.count_start is None:
            rec.state = "in_zone"
            return
        if rec.moving_since is None:
            rec.moving_since = ts
        if ts - rec.moving_since <= rules.JITTER_S:
            if not congested:
                rec.elapsed += dt
            return
        end_at = rec.moving_since
        if rec.violation_id is not None:
            self._close_violation(update, zone, t, rec, end_at)
        rec.state, rec.count_start, rec.elapsed, rec.moving_since = "in_zone", None, 0.0, None
        rec.violation_id, rec.start_snapshot = None, None

    def _flag(self, update: TrackUpdate, zone: Zone, t: Track, rec: _Rec, ts: float) -> None:
        snap = self._snap(update, t, zone, "violation")
        snaps = [s for s in (rec.start_snapshot, snap) if s]
        attrs = t.attrs
        with Session(self.engine) as s:
            v = YLViolation(
                camera_id=rec.camera_id, zone_id=zone.id, zone_kind=zone.kind, zone_label=zone.label,
                track_id=t.track_id, plate=rec.plate,
                plate_conf=float(t.plate.conf) if t.plate and is_known(rec.plate) else 0.0,
                vehicle_cls=t.cls.value, body=attrs.body.value if attrs else "unknown",
                colour=attrs.colour.value if attrs else "unknown",
                started_ts=rec.count_start if rec.count_start is not None else ts - rec.elapsed,
                flagged_ts=ts, limit_s=rec.limit_s, snapshot_ids_json=json.dumps(snaps),
            )
            v.duration_s = ts - v.started_ts
            self.apply_fine(s, v)
            s.add(v)
            s.commit()
            s.refresh(v)
            rec.violation_id = v.id
            dto = v.dto()
        rec.state = "violation"
        self._emit("violation_candidate", update, zone, t, rec, {
            "violation_id": dto["id"], "zone_kind": zone.kind, "zone_label": zone.label,
            "limit_s": rec.limit_s, "elapsed_s": round(rec.elapsed, 1), "repeat": dto["repeat"],
            "fine_mrp": dto["fine_mrp"], "fine_kzt": dto["fine_kzt"],
        }, snaps)

    def _update_violation_plate(self, rec: _Rec, t: Track) -> None:
        with Session(self.engine) as s:
            v = s.get(YLViolation, rec.violation_id)
            if v is None or v.plate_manual:
                return
            v.plate = rec.plate
            v.plate_conf = float(t.plate.conf) if t.plate else 0.0
            self.apply_fine(s, v)
            s.add(v)
            s.commit()

    def _close_violation(self, update: TrackUpdate, zone: Zone | None, t: Track | None, rec: _Rec,
                         end_at: float) -> None:
        snap = self._snap(update, t, zone, "zone_exit") if zone is not None else None
        with Session(self.engine) as s:
            v = s.get(YLViolation, rec.violation_id)
            if v is not None and v.ended_ts is None:
                v.ended_ts = end_at
                v.duration_s = max(0.0, end_at - v.started_ts)
                v.end_snapshot_id = snap
                s.add(v)
                s.commit()

    def _finish(self, update: TrackUpdate, zone: Zone | None, t: Track | None, rec: _Rec, end_at: float) -> None:
        if rec.violation_id is not None:
            self._close_violation(update, zone, t, rec, end_at)
        if zone is not None and rec.announced:
            self._emit("zone_exit", update, zone, t, rec, {"zone_kind": rec.zone_kind,
                                                            "dwell_s": round(end_at - rec.entered_ts, 1)})
        key = (rec.camera_id, rec.zone_id, rec.track_id)
        if self._recs.get(key) is rec:
            del self._recs[key]
