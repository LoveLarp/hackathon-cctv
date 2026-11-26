import os
import time

import numpy as np

from engine import drawing, snapshots
from engine.pipeline import roi_for
from engine.types import Frame, PlateRead, Track, TrackUpdate, VehicleClass, Zone

ZONES = [
    Zone(1, 1, "yellow_1_4", "A", [(10, 10), (200, 10), (200, 60), (10, 60)]),
    Zone(2, 1, "yellow_1_10", "B", [(10, 80), (200, 80), (200, 120), (10, 120)]),
    Zone(3, 1, "yellow_1_17", "C", [(220, 10), (300, 10), (300, 120), (220, 120)]),
    Zone(4, 1, "space", "7", [(10, 150), (90, 150), (90, 230), (10, 230)], {"tag": "disabled"}),
    Zone(5, 1, "gate", "G", [(100, 200), (300, 200)], {"direction": "in", "in_side": "left"}),
]


def _track():
    t = Track(camera_id=1, track_id=3, bbox=(20, 150, 80, 220), cls=VehicleClass.car, conf=0.9,
              first_ts=0, last_ts=10, speed_px_s=0, stationary_since=2.0)
    t.plate = PlateRead("123ABC02", 0.9, True, np.full((12, 40, 3), 200, np.uint8))
    return t


def test_drawing_all_zone_kinds_and_labels():
    img = np.zeros((240, 320, 3), np.uint8)
    out = drawing.draw_overlay(img, ZONES, [_track()], now=70.0, extra={(1, 3): {"text": "1:08/5:00", "state": "counting"}})
    assert out.shape == img.shape and out.any() and not img.any()
    out2 = drawing.draw_overlay(img, [], [_track()], now=70.0)   # "still 1:08" fallback label
    assert out2.any()


def test_snapshot_save_and_prune(tmp_path):
    img = np.full((240, 320, 3), 90, np.uint8)
    upd = TrackUpdate(Frame(1, time.time(), img, 1), [_track()], [])
    res = snapshots.save(upd, _track(), ZONES[3], ZONES, tmp_path, "s1")
    assert set(res) == {"frame", "car", "plate"} and all(os.path.exists(p) for p in res.values())
    files = snapshots.save_snapshot(img, time.time() - 30 * 86400, 1, "zone_enter", ZONES, _track(), base_dir=tmp_path)
    assert os.path.exists(files.frame_path) and files.rel["frame"].count("/") == 3
    snapshots.save_snapshot(img, time.time(), 1, "zone_exit", ZONES, None, base_dir=tmp_path)
    removed = snapshots.prune(14, base_dir=tmp_path)
    assert removed == 3
    assert not os.path.exists(files.frame_path)


def test_roi_for():
    assert roi_for([], (640, 480)) is None
    small = [Zone(1, 1, "space", "1", [(300, 300), (340, 300), (340, 340), (300, 340)])]
    x1, y1, x2, y2 = roi_for(small, (640, 480), pad_frac=0.05)
    assert x1 < 300 and x2 > 340 and y1 < 300 and y2 > 340
    big = [Zone(1, 1, "space", "1", [(0, 0), (640, 0), (640, 480), (0, 480)])]
    assert roi_for(big, (640, 480)) is None
