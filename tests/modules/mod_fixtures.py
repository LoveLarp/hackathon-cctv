"""Fake platform services and helpers to drive modules with synthetic tracks."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np

from engine.types import (BodyType, Colour, Frame, PlateRead, Track, TrackUpdate, VehicleAttrs,
                          VehicleClass, Zone)

DEFAULT_SETTINGS = {
    "mrp_kzt": 4325,
    "yl": {"grace_1_4": 60, "limit_1_10": 300, "grace_1_17": 30, "congestion_pct": 60},
}


def _jpeg() -> bytes:
    from PIL import Image  # reportlab depends on pillow
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), (120, 140, 160)).save(buf, format="JPEG")
    return buf.getvalue()


@dataclass
class FakeServices:
    zones_by_cam: dict[int, list[Zone]] = field(default_factory=dict)
    categories: dict[str, str] = field(default_factory=dict)
    settings: dict = field(default_factory=lambda: {k: (dict(v) if isinstance(v, dict) else v)
                                                    for k, v in DEFAULT_SETTINGS.items()})
    clock: float = 1_764_150_000.0
    events: list = field(default_factory=list)
    snapshots: list = field(default_factory=list)
    with_images: bool = True

    def emit(self, event) -> None:
        self.events.append(event)

    def snapshot(self, update, track, zone, reason) -> int:
        self.snapshots.append((update.frame.ts, track.track_id if track else None,
                               zone.id if zone else None, reason))
        return len(self.snapshots)

    def plate_category(self, plate):
        return self.categories.get(plate)

    def setting(self, key, default=None):
        return self.settings.get(key, default)

    def zones(self, camera_id):
        return self.zones_by_cam.get(camera_id, [])

    def now(self) -> float:
        return self.clock

    def snapshot_image(self, snapshot_id, kind):
        return _jpeg() if self.with_images else None

    # test helpers
    def types(self, module=None) -> list[str]:
        return [e.type for e in self.events if module is None or e.module == module]

    def reasons(self) -> list[str]:
        return [s[3] for s in self.snapshots]


IMG = np.zeros((2, 2, 3), dtype=np.uint8)


def make_track(camera_id=1, track_id=1, bbox=(100, 100, 200, 200), cls=VehicleClass.car,
               ts=0.0, stationary_since=None, plate="123ABC02", plate_conf=0.9, global_id=None,
               body=BodyType.sedan, colour=Colour.white, first_ts=None) -> Track:
    pr = PlateRead(text=plate, conf=plate_conf if plate != "NA" else 0.0, valid_kz=plate != "NA") if plate else None
    return Track(camera_id=camera_id, track_id=track_id, bbox=tuple(map(float, bbox)), cls=cls, conf=0.9,
                 first_ts=ts if first_ts is None else first_ts, last_ts=ts, speed_px_s=0.0 if stationary_since is not None else 40.0,
                 stationary_since=stationary_since, plate=pr, attrs=VehicleAttrs(cls=cls, body=body, colour=colour),
                 global_id=global_id)


_seq = [0]


def make_update(camera_id, ts, tracks, ended=()) -> TrackUpdate:
    _seq[0] += 1
    return TrackUpdate(frame=Frame(camera_id=camera_id, ts=ts, image=IMG, seq=_seq[0]),
                       tracks=list(tracks), ended=list(ended))


def square(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
