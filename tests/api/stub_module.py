"""A minimal Module used to exercise the platform's Services and module wiring."""
from __future__ import annotations

import cv2
import numpy as np
from fastapi import APIRouter

from engine.types import Event, TrackUpdate


class StubModule:
    zone_kinds = ("space",)

    def __init__(self, name: str = "parking"):
        self.name = name
        self.svc = None
        self.inside: set[tuple[int, int, int]] = set()
        self.ticks = 0
        self.updates = 0
        self.sessions: dict[int, list[dict]] = {}

    def start(self, services) -> None:
        self.svc = services

    def on_update(self, update: TrackUpdate) -> None:
        self.updates += 1
        cid = update.frame.camera_id
        items = []
        for t in update.tracks:
            for z in self.svc.zones(cid):
                if len(z.polygon) < 3:
                    continue
                poly = np.array(z.polygon, np.float32).reshape(-1, 1, 2)
                if cv2.pointPolygonTest(poly, t.anchor, False) < 0:
                    continue
                key = (cid, t.track_id, z.id)
                if key not in self.inside:
                    self.inside.add(key)
                    sid = self.svc.snapshot(update, t, z, "zone_enter")
                    self.svc.emit(Event(type="zone_enter", camera_id=cid, ts=update.frame.ts, module=self.name,
                                        zone_id=z.id, track_id=t.track_id,
                                        attrs=t.attrs,
                                        snapshot_ids=[sid]))
                items.append({"zone_id": z.id, "track_id": t.track_id, "camera_id": cid,
                              "duration_s": 3, "state": "grace"})
        self.sessions[cid] = items

    def on_tick(self, now: float) -> None:
        self.ticks += 1

    def router(self) -> APIRouter:
        r = APIRouter()

        @r.get("/ping")
        def ping():
            return {"ok": True, "ticks": self.ticks, "mrp": self.svc.setting("mrp_kzt")}

        @r.post("/poke")
        def poke():
            return {"ok": True}

        return r

    def live_state(self, camera_id: int | None) -> dict:
        if camera_id is None:
            return {"sessions": [it for items in self.sessions.values() for it in items]}
        return {"sessions": self.sessions.get(camera_id, [])}
