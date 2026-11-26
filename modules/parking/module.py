"""Smart Parking: space occupancy, sessions, optional gate lines, tariff.

Space occupancy (per camera, per `space` zone)
- A track belongs to the space where the lower half of its box overlaps most, if that share
  is ≥ the threshold (default 0.35).
- free → occupied once such a track has been stationary for ≥ occupy_s (default 10 s). The
  session's entry time is the moment the car stopped (Track.stationary_since).
- occupied → free once no track has belonged to the space for ≥ free_s (default 10 s). The exit
  time is the last frame the car was seen in the space.

Gate lines (zone kind `gate`, two points, params direction in|out|both and in_side left|right,
the side of p1→p2 as drawn on screen that faces into the lot)
- inbound: a pre-session keyed by plate / global_id; a space session that opens within
  GATE_MERGE_S on any camera and matches it (same global_id, or plates within Levenshtein 1)
  takes the gate time and photo as its entry.
- outbound: closes the matching open session, or extends one that a space already closed in
  the last GATE_MERGE_S.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from fastapi import APIRouter
from sqlmodel import Session, select

from engine.types import NA_PLATE, Event, Track, TrackUpdate, Zone
from modules.common.geometry import bottom_half_overlap, segments_intersect, side_of_line
from modules.common.plates import fuzzy_equal, is_known
from modules.common.runtime import Settings, get_engine

from . import tariff as tariff_engine
from .models import PKConfig, PKSession

GATE_MERGE_S = 600.0
RECENT_CLOSED_S = 900.0


@dataclass
class _Space:
    camera_id: int
    zone_id: int
    occupied: bool = False
    session_id: int | None = None
    track_id: int | None = None
    last_present_ts: float | None = None


@dataclass
class _Pre:
    plate: str
    global_id: str | None
    ts: float
    camera_id: int
    gate_zone_id: int
    snapshot_id: int | None
    plate_conf: float


class ParkingModule:
    name = "parking"
    zone_kinds = ("space", "gate")

    def __init__(self) -> None:
        self.services = None
        self.engine = None
        self.settings: Settings | None = None
        self._lock = threading.RLock()
        self._spaces: dict[tuple[int, int], _Space] = {}
        self._pre: list[_Pre] = []
        self._gate_prev: dict[tuple[int, int, int], tuple[float, float]] = {}
        self._last_update: dict[int, TrackUpdate] = {}
        self._cameras_seen: set[int] = set()
        self._tariff: dict = dict(tariff_engine.DEFAULT_TARIFF)
        self._cat_cache: dict[str, tuple[float, str | None]] = {}
        self._router: APIRouter | None = None

    # ------------------------------------------------------------------ protocol
    def start(self, services) -> None:
        self.services = services
        self.settings = Settings(services)
        self.engine = get_engine(services, [PKSession, PKConfig])
        with Session(self.engine) as s:
            row = s.get(PKConfig, "tariff")
            if row:
                try:
                    self._tariff = tariff_engine.validate(json.loads(row.value))
                except (ValueError, KeyError):
                    pass
            for sess in s.exec(select(PKSession).where(PKSession.exit_ts == None)).all():  # noqa: E711
                if sess.space_zone_id is not None:
                    self._spaces[(sess.camera_id, sess.space_zone_id)] = _Space(
                        sess.camera_id, sess.space_zone_id, True, sess.id, sess.track_id, None)

    def router(self) -> APIRouter:
        if self._router is None:
            from .router import build_router
            self._router = build_router(self)
        return self._router

    def on_tick(self, now: float) -> None:
        with self._lock:
            self._pre = [p for p in self._pre if now - p.ts <= GATE_MERGE_S]

    def live_state(self, camera_id: int | None) -> dict:
        if self.services is None:
            return {"items": [], "sessions": []}
        now = self.services.now()
        with self._lock, Session(self.engine) as s:
            q = select(PKSession).where(
                (PKSession.exit_ts == None) | (PKSession.exit_ts >= now - RECENT_CLOSED_S))  # noqa: E711
            if camera_id is not None:
                q = q.where(PKSession.camera_id == camera_id)
            rows = s.exec(q.order_by(PKSession.entry_ts.desc())).all()
            items = [self.dto(r, now) for r in rows]
        return {"items": items, "sessions": [i for i in items if i["exit_ts"] is None]}

    # ------------------------------------------------------------------ helpers
    @property
    def tariff(self) -> dict:
        return self._tariff

    def set_tariff(self, t: dict) -> dict:
        t = tariff_engine.validate(t)
        with self._lock, Session(self.engine) as s:
            row = s.get(PKConfig, "tariff") or PKConfig(key="tariff", value="")
            row.value = json.dumps(t, ensure_ascii=False)
            s.add(row)
            s.commit()
            self._tariff = t
        return t

    def setting(self, key: str, default=None):
        return self.settings.get(key, default) if self.settings else default

    def category(self, plate: str) -> str | None:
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

    def dto(self, r: PKSession, now: float) -> dict:
        closed = r.exit_ts is not None
        end = r.exit_ts if closed else now
        amt = r.amount_kzt if closed else tariff_engine.amount(self._tariff, r.entry_ts, end, r.category)
        return {
            "id": r.id, "plate": r.plate, "plate_conf": round(r.plate_conf, 3), "cls": r.vehicle_cls,
            "body": r.body, "colour": r.colour, "space_zone_id": r.space_zone_id,
            "space_label": r.space_label, "camera_id": r.camera_id, "entry_ts": r.entry_ts,
            "exit_ts": r.exit_ts, "duration_s": round(max(0.0, end - r.entry_ts), 1),
            "state": tariff_engine.state(self._tariff, r.entry_ts, end, closed),
            "category": r.category, "amount_kzt": amt, "entry_snapshot_id": r.entry_snapshot_id,
            "exit_snapshot_id": r.exit_snapshot_id, "global_id": r.global_id,
        }

    def _emit(self, type_: str, camera_id: int, ts: float, zone_id: int | None, track: Track | None,
              plate: str, data: dict | None = None, snaps: list[int | None] | None = None) -> None:
        try:
            self.services.emit(Event(
                type=type_, camera_id=camera_id, ts=ts, module="parking", zone_id=zone_id,
                track_id=track.track_id if track else None, plate=plate or NA_PLATE,
                attrs=track.attrs if track else None, data=data or {},
                snapshot_ids=[x for x in (snaps or []) if x],
            ))
        except Exception:
            pass

    def _snap(self, update: TrackUpdate | None, track: Track | None, zone: Zone | None, reason: str) -> int | None:
        if update is None:
            return None
        try:
            return self.services.snapshot(update, track, zone, reason)
        except Exception:
            return None

    def _check_blacklist(self, camera_id: int, ts: float, zone_id: int | None, track: Track | None,
                         plate: str, category: str | None, extra: dict) -> None:
        if category == "blacklist":
            self._emit("plate_blacklisted", camera_id, ts, zone_id, track, plate, extra)

    def close_session(self, s: Session, r: PKSession, exit_ts: float, by: str, snap: int | None) -> None:
        r.exit_ts = max(exit_ts, r.entry_ts)
        r.closed_by = by
        if snap:
            r.exit_snapshot_id = snap
        r.amount_kzt = tariff_engine.amount(self._tariff, r.entry_ts, r.exit_ts, r.category)
        s.add(r)

    # ------------------------------------------------------------------ frames
    def on_update(self, update: TrackUpdate) -> None:
        if self.services is None:
            return
        cam = update.frame.camera_id
        ts = update.frame.ts
        try:
            zones = self.services.zones(cam)
        except Exception:
            zones = []
        spaces = [z for z in zones if z.kind == "space"]
        gates = [z for z in zones if z.kind == "gate" and len(z.polygon) >= 2]
        with self._lock:
            self._cameras_seen.add(cam)
            if spaces or gates:
                self._last_update[cam] = update
            if spaces:
                self._spaces_step(update, spaces, ts)
            if gates:
                self._gates_step(update, gates, ts)

    def _spaces_step(self, update: TrackUpdate, spaces: list[Zone], ts: float) -> None:
        cam = update.frame.camera_id
        thr_default = float(self.setting("pk.overlap_threshold", 0.35))
        occupy_s = float(self.setting("pk.occupy_s", 10))
        free_s = float(self.setting("pk.free_s", 10))
        # each track belongs to at most one space: the one its box bottom overlaps most
        members: dict[int, list[Track]] = {z.id: [] for z in spaces}
        for t in update.tracks:
            best, best_ov = None, 0.0
            for z in spaces:
                ov = bottom_half_overlap(t.bbox, z.polygon)
                thr = float((z.params or {}).get("overlap", thr_default))
                if ov >= thr and ov > best_ov:
                    best, best_ov = z, ov
            if best is not None:
                members[best.id].append(t)

        for z in spaces:
            key = (cam, z.id)
            sp = self._spaces.get(key)
            if sp is None:
                sp = self._spaces[key] = _Space(cam, z.id)
            here = members[z.id]
            if not sp.occupied:
                ready = [t for t in here if t.stationary_since is not None and ts - t.stationary_since >= occupy_s]
                if ready:
                    t = min(ready, key=lambda x: x.stationary_since)
                    self._occupy(update, z, sp, t, ts)
                continue
            if sp.last_present_ts is None:
                sp.last_present_ts = ts
            if here:
                sp.last_present_ts = ts
                occupant = next((t for t in here if t.track_id == sp.track_id), None)
                if occupant is None:   # tracker re-assigned an id while the car stood still
                    still = [t for t in here if t.stationary_since is not None]
                    if still:
                        occupant = still[0]
                        sp.track_id = occupant.track_id
                if occupant is not None and sp.session_id is not None:
                    self._refresh_plate(sp.session_id, occupant, ts)
            elif ts - sp.last_present_ts >= free_s:
                self._free(update, z, sp, ts)

    def _occupy(self, update: TrackUpdate, z: Zone, sp: _Space, t: Track, ts: float) -> None:
        cam = update.frame.camera_id
        plate = t.plate.text if t.plate and t.plate.text else NA_PLATE
        conf = float(t.plate.conf) if t.plate and is_known(plate) else 0.0
        snap = self._snap(update, t, z, "space_occupied")
        entry = t.stationary_since if t.stationary_since is not None else ts
        attrs = t.attrs
        r = PKSession(
            plate=plate, plate_conf=conf, vehicle_cls=t.cls.value, body=attrs.body.value if attrs else "unknown",
            colour=attrs.colour.value if attrs else "unknown", space_zone_id=z.id, space_label=z.label,
            camera_id=cam, track_id=t.track_id, entry_ts=entry, entry_snapshot_id=snap,
            space_snapshot_id=snap, global_id=t.global_id,
        )
        pre = self._take_pre(plate, t.global_id, entry)
        if pre is not None:
            self._attach_pre(r, pre)
        r.category = self.category(r.plate)
        with Session(self.engine) as s:
            s.add(r)
            s.commit()
            s.refresh(r)
            sid = r.id
            plate, cat = r.plate, r.category
        sp.occupied, sp.session_id, sp.track_id, sp.last_present_ts = True, sid, t.track_id, ts
        self._emit("space_occupied", cam, ts, z.id, t, plate, {"space_label": z.label, "session_id": sid}, [snap])
        self._emit("session_open", cam, ts, z.id, t, plate,
                   {"session_id": sid, "space_label": z.label, "category": cat,
                    "via_gate": pre is not None}, [snap])
        self._check_blacklist(cam, ts, z.id, t, plate, cat, {"session_id": sid, "space_label": z.label})

    def _attach_pre(self, r: PKSession, pre: _Pre) -> None:
        r.entry_ts = min(r.entry_ts, pre.ts)
        r.gate_in_ts = pre.ts
        if pre.snapshot_id:
            r.entry_snapshot_id = pre.snapshot_id
        if not is_known(r.plate) and is_known(pre.plate):
            r.plate, r.plate_conf = pre.plate, pre.plate_conf
        if r.global_id is None:
            r.global_id = pre.global_id

    def _take_pre(self, plate: str, global_id: str | None, at: float) -> _Pre | None:
        best = None
        for p in self._pre:
            if not (0 <= at - p.ts <= GATE_MERGE_S):
                continue
            if (global_id and p.global_id == global_id) or fuzzy_equal(plate, p.plate):
                if best is None or p.ts > best.ts:
                    best = p
        if best is not None:
            self._pre.remove(best)
        return best

    def _refresh_plate(self, sid: int, t: Track, ts: float) -> None:
        plate = t.plate.text if t.plate and t.plate.text else NA_PLATE
        with Session(self.engine) as s:
            r = s.get(PKSession, sid)
            if r is None or r.exit_ts is not None:
                return
            changed = False
            if r.global_id is None and t.global_id:
                r.global_id, changed = t.global_id, True
            if is_known(plate) and not r.plate_manual and plate != r.plate and (
                    not is_known(r.plate) or float(t.plate.conf) > r.plate_conf):
                r.plate, r.plate_conf, changed = plate, float(t.plate.conf), True
                r.category = self.category(plate)
                if r.gate_in_ts is None:
                    pre = self._take_pre(plate, r.global_id, r.entry_ts)
                    if pre is not None:
                        self._attach_pre(r, pre)
                self._check_blacklist(r.camera_id, ts, r.space_zone_id, t, r.plate, r.category,
                                      {"session_id": r.id, "space_label": r.space_label})
            if changed:
                s.add(r)
                s.commit()

    def _free(self, update: TrackUpdate, z: Zone, sp: _Space, ts: float) -> None:
        cam = update.frame.camera_id
        exit_ts = sp.last_present_ts or ts
        snap = self._snap(update, None, z, "space_freed")
        sid = sp.session_id
        plate, amount = NA_PLATE, 0
        closed_now = False
        if sid is not None:
            with Session(self.engine) as s:
                r = s.get(PKSession, sid)
                if r is not None:
                    plate = r.plate
                    if r.exit_ts is None:
                        self.close_session(s, r, exit_ts, "space", snap)
                        s.commit()
                        closed_now = True
                    amount = r.amount_kzt
        sp.occupied, sp.session_id, sp.track_id, sp.last_present_ts = False, None, None, None
        self._emit("space_freed", cam, ts, z.id, None, plate, {"space_label": z.label, "session_id": sid}, [snap])
        if closed_now:
            self._emit("session_close", cam, ts, z.id, None, plate,
                       {"session_id": sid, "amount_kzt": amount, "closed_by": "space"}, [snap])

    # ------------------------------------------------------------------ gates
    def _gates_step(self, update: TrackUpdate, gates: list[Zone], ts: float) -> None:
        cam = update.frame.camera_id
        for g in gates:
            a, b = tuple(g.polygon[0]), tuple(g.polygon[1])
            params = g.params or {}
            direction = params.get("direction", "both")
            in_right = params.get("in_side", "right") == "right"
            for t in update.tracks:
                key = (cam, g.id, t.track_id)
                cur = t.anchor
                prev = self._gate_prev.get(key)
                self._gate_prev[key] = cur
                if prev is None or not segments_intersect(prev, cur, a, b):
                    continue
                now_right = side_of_line(cur, a, b) > 0
                inbound = now_right == in_right
                if direction == "in" and not inbound or direction == "out" and inbound:
                    continue
                self._gate_cross(update, g, t, ts, inbound)
        for t in update.ended:
            for g in gates:
                self._gate_prev.pop((cam, g.id, t.track_id), None)
        if len(self._gate_prev) > 5000:   # tracks that vanished without an `ended` entry
            live = {(cam, g.id, t.track_id) for g in gates for t in update.tracks}
            self._gate_prev = {k: v for k, v in self._gate_prev.items() if k[0] != cam or k in live}

    def _gate_cross(self, update: TrackUpdate, g: Zone, t: Track, ts: float, inbound: bool) -> None:
        cam = update.frame.camera_id
        plate = t.plate.text if t.plate and t.plate.text else NA_PLATE
        snap = self._snap(update, t, g, "gate_in" if inbound else "gate_out")
        data: dict = {"direction": "in" if inbound else "out", "gate_label": g.label}
        if inbound:
            if is_known(plate) or t.global_id:
                self._pre.append(_Pre(plate, t.global_id, ts, cam, g.id, snap,
                                      float(t.plate.conf) if t.plate and is_known(plate) else 0.0))
            self._emit("gate_cross", cam, ts, g.id, t, plate, data, [snap])
            self._check_blacklist(cam, ts, g.id, t, plate, self.category(plate), {"gate_label": g.label})
            return
        sid, amount = self._gate_out(plate, t.global_id, ts, snap)
        if sid is not None:
            data["session_id"] = sid
        self._emit("gate_cross", cam, ts, g.id, t, plate, data, [snap])
        if sid is not None:
            self._emit("session_close", cam, ts, g.id, t, plate,
                       {"session_id": sid, "amount_kzt": amount, "closed_by": "gate"}, [snap])

    def _gate_out(self, plate: str, global_id: str | None, ts: float, snap: int | None):
        def match(r: PKSession) -> bool:
            return bool(global_id and r.global_id == global_id) or fuzzy_equal(plate, r.plate)

        with Session(self.engine) as s:
            open_rows = [r for r in s.exec(select(PKSession).where(PKSession.exit_ts == None)).all()  # noqa: E711
                         if match(r) and r.entry_ts <= ts]
            if open_rows:
                r = max(open_rows, key=lambda x: x.entry_ts)
                self.close_session(s, r, ts, "gate", snap)
                s.commit()
                return r.id, r.amount_kzt
            recent = [r for r in s.exec(select(PKSession).where(
                PKSession.exit_ts >= ts - GATE_MERGE_S, PKSession.exit_ts <= ts,
                PKSession.closed_by == "space")).all() if match(r)]
            if recent:
                r = max(recent, key=lambda x: x.exit_ts)
                self.close_session(s, r, ts, "gate", snap)
                s.commit()
                return r.id, r.amount_kzt
        return None, 0

    # ------------------------------------------------------------------ manual actions
    def manual_close(self, sid: int) -> PKSession | None:
        now = self.services.now()
        with self._lock, Session(self.engine) as s:
            r = s.get(PKSession, sid)
            if r is None:
                return None
            if r.exit_ts is None:
                upd = self._last_update.get(r.camera_id)
                zone = None
                if upd is not None and r.space_zone_id is not None:
                    try:
                        zone = next((z for z in self.services.zones(r.camera_id) if z.id == r.space_zone_id), None)
                    except Exception:
                        zone = None
                snap = self._snap(upd, None, zone, "manual") if upd is not None else None
                self.close_session(s, r, now, "manual", snap)
                s.commit()
                s.refresh(r)
                for sp in self._spaces.values():
                    if sp.session_id == sid:
                        sp.session_id = None
                self._emit("session_close", r.camera_id, now, r.space_zone_id, None, r.plate,
                           {"session_id": sid, "amount_kzt": r.amount_kzt, "closed_by": "manual"}, [snap])
            s.expunge(r)
            return r

    def camera_ids(self) -> list[int]:
        fn = getattr(self.services, "camera_ids", None)
        if fn is not None:
            try:
                return sorted(fn("parking"))
            except Exception:
                pass
        with self._lock:
            return sorted(self._cameras_seen | {k[0] for k in self._spaces})
