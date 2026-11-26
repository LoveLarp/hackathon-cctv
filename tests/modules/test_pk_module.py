"""Parking module: occupancy hysteresis, sessions, gates and cross-camera merge."""
from __future__ import annotations

import pytest
from sqlmodel import Session, select

from engine.types import Zone
from mod_fixtures import FakeServices, make_track, make_update, square
from modules.parking import create_module
from modules.parking.models import PKSession

SPACE_CAM, GATE_CAM = 3, 4
PARKED = (50, 50, 250, 250)            # bottom half (50..250 × 150..250) fully inside space 0..300
T0 = 1_764_150_000.0


def make_module(services: FakeServices, gate_params=None):
    services.zones_by_cam[SPACE_CAM] = [
        Zone(id=30, camera_id=SPACE_CAM, kind="space", label="A-01", polygon=square(0, 0, 300, 300),
             params={"tag": "regular"}),
        Zone(id=31, camera_id=SPACE_CAM, kind="space", label="A-02", polygon=square(400, 0, 700, 300),
             params={"tag": "disabled"}),
    ]
    services.zones_by_cam[GATE_CAM] = [
        Zone(id=40, camera_id=GATE_CAM, kind="gate", label="Entry", polygon=[(0, 500), (1000, 500)],
             params=gate_params or {"direction": "both", "in_side": "right"}),
    ]
    m = create_module()
    m.start(services)
    return m


def park(m, t_from, t_to, step=1, still_since=None, cam=SPACE_CAM, **kw):
    kw.setdefault("bbox", PARKED)
    for ts in range(int(t_from), int(t_to), step):
        ts = float(ts)
        m.on_update(make_update(cam, ts, [make_track(camera_id=cam, ts=ts,
                                                     stationary_since=t_from if still_since is None else still_since,
                                                     **kw)]))


def empty(m, t_from, t_to, cam=SPACE_CAM):
    for ts in range(int(t_from), int(t_to)):
        m.on_update(make_update(cam, float(ts), []))


def sessions(m) -> list[PKSession]:
    with Session(m.engine) as s:
        return list(s.exec(select(PKSession).order_by(PKSession.id)).all())


def cross(m, ts, inbound=True, plate="123ABC02", global_id=None, track_id=7, plate_conf=0.9):
    """Two frames of a car on the gate camera crossing the line y=500."""
    y_a, y_b = (400, 600) if inbound else (600, 400)
    for i, y in enumerate((y_a, y_b)):
        m.on_update(make_update(GATE_CAM, ts + i, [make_track(
            camera_id=GATE_CAM, track_id=track_id, ts=ts + i, bbox=(450, y - 80, 550, y),
            plate=plate, global_id=global_id, plate_conf=plate_conf)]))


# ---------------------------------------------------------------- occupancy hysteresis

def test_space_needs_ten_seconds_still(services):
    m = make_module(services)
    park(m, 0, 10)                                 # stationary 0..9 s
    assert sessions(m) == []
    park(m, 10, 11, still_since=0)                 # 10 s
    [s] = sessions(m)
    assert s.space_zone_id == 30 and s.entry_ts == 0 and s.exit_ts is None
    assert s.plate == "123ABC02" and s.vehicle_cls == "car" and s.colour == "white"
    assert services.types("parking")[:2] == ["space_occupied", "session_open"]
    assert services.reasons() == ["space_occupied"]
    assert s.entry_snapshot_id == 1


def test_space_free_needs_ten_seconds_absent(services):
    m = make_module(services)
    park(m, 0, 30)
    empty(m, 30, 39)                               # absent 30..38: last seen 29, 9 s
    assert sessions(m)[0].exit_ts is None
    park(m, 39, 60, still_since=0)                 # back: same session continues
    assert len(sessions(m)) == 1
    empty(m, 60, 70)                               # at 69: 10 s since 59
    [s] = sessions(m)
    assert s.exit_ts == 59 and s.closed_by == "space" and s.exit_snapshot_id is not None
    assert "space_freed" in services.types() and "session_close" in services.types()
    assert services.reasons()[-1] == "space_freed"


def test_moving_car_does_not_occupy(services):
    m = make_module(services)
    for ts in range(0, 60):
        m.on_update(make_update(SPACE_CAM, ts, [make_track(camera_id=SPACE_CAM, ts=ts, bbox=PARKED,
                                                           stationary_since=None)]))
    assert sessions(m) == []


@pytest.mark.parametrize("x_shift,occupied", [(-190, False), (-170, True)])
def test_overlap_threshold(services, x_shift, occupied):
    # box 200 wide; shifted left, (250 + shift) px of it stay inside: 60 px = 30 %, 80 px = 40 %
    m = make_module(services)
    bbox = (50 + x_shift, 50, 250 + x_shift, 250)
    park(m, 0, 12, bbox=bbox)
    assert bool(sessions(m)) is occupied


def test_track_id_switch_keeps_session(services):
    m = make_module(services)
    park(m, 0, 20, track_id=1)
    park(m, 20, 40, track_id=2, still_since=19)
    [s] = sessions(m)
    assert s.exit_ts is None
    assert m._spaces[(SPACE_CAM, 30)].track_id == 2


def test_two_spaces_one_car_each(services):
    m = make_module(services)
    for ts in range(0, 12):
        m.on_update(make_update(SPACE_CAM, ts, [
            make_track(camera_id=SPACE_CAM, track_id=1, ts=ts, bbox=PARKED, stationary_since=0.0),
            make_track(camera_id=SPACE_CAM, track_id=2, ts=ts, bbox=(450, 50, 650, 250), stationary_since=0.0,
                       plate="456DEF02"),
        ]))
    assert sorted(s.space_zone_id for s in sessions(m)) == [30, 31]


# ---------------------------------------------------------------- plates and categories

def test_plate_improves_later(services):
    services.categories["321XYZ05"] = "resident"
    m = make_module(services)
    park(m, 0, 15, plate="NA")
    assert sessions(m)[0].plate == "NA" and sessions(m)[0].category is None
    park(m, 15, 20, still_since=0, plate="321XYZ05", plate_conf=0.7)
    s = sessions(m)[0]
    assert s.plate == "321XYZ05" and s.category == "resident" and s.plate_conf == pytest.approx(0.7)


def test_category_from_plate_db(services):
    services.categories["123ABC02"] = "subscriber"
    m = make_module(services)
    park(m, 0, 12)
    assert sessions(m)[0].category == "subscriber"


def test_blacklisted_plate_alert(services):
    services.categories["666BAD02"] = "blacklist"
    m = make_module(services)
    park(m, 0, 12, plate="666BAD02")
    ev = [e for e in services.events if e.type == "plate_blacklisted"]
    assert len(ev) == 1 and ev[0].plate == "666BAD02" and ev[0].module == "parking"


# ---------------------------------------------------------------- gates and cross-camera merge

def test_gate_space_merge_by_global_id(services):
    m = make_module(services)
    cross(m, T0, plate="123ABC02", global_id="g-1")
    assert services.reasons() == ["gate_in"]
    # the space camera cannot read the plate, but the linker gave the same global id
    park(m, T0 + 120, T0 + 135, plate="NA", global_id="g-1")
    [s] = sessions(m)
    assert s.entry_ts == T0 + 1 and s.gate_in_ts == T0 + 1   # second frame is the crossing
    assert s.plate == "123ABC02" and s.global_id == "g-1"
    assert s.entry_snapshot_id == 1 and s.space_snapshot_id == 2
    open_ev = [e for e in services.events if e.type == "session_open"][0]
    assert open_ev.data["via_gate"] is True


def test_gate_space_merge_by_fuzzy_plate(services):
    m = make_module(services)
    cross(m, T0, plate="123ABC02")
    park(m, T0 + 60, T0 + 75, plate="123A8C02")           # one OCR error
    [s] = sessions(m)
    assert s.gate_in_ts == T0 + 1 and s.entry_ts == T0 + 1


def test_no_merge_when_plates_differ_by_two(services):
    m = make_module(services)
    cross(m, T0, plate="123ABC02")
    park(m, T0 + 60, T0 + 75, plate="123A8D02")
    [s] = sessions(m)
    assert s.gate_in_ts is None and s.entry_ts == T0 + 60


def test_no_merge_after_ten_minutes(services):
    m = make_module(services)
    cross(m, T0, plate="123ABC02")
    park(m, T0 + 700, T0 + 715, plate="123ABC02")
    assert sessions(m)[0].gate_in_ts is None


def test_gate_out_closes_open_session(services):
    m = make_module(services)
    park(m, T0, T0 + 20, plate="123ABC02")
    cross(m, T0 + 3600, inbound=False, plate="123ABC02")
    [s] = sessions(m)
    assert s.exit_ts == T0 + 3601 and s.closed_by == "gate" and s.amount_kzt == 204
    assert services.reasons()[-1] == "gate_out"
    gate_ev = [e for e in services.events if e.type == "gate_cross"][-1]
    assert gate_ev.data["direction"] == "out" and gate_ev.data["session_id"] == s.id


def test_gate_out_extends_session_closed_by_space(services):
    m = make_module(services)
    park(m, T0, T0 + 1800, step=5, plate="123ABC02")
    empty(m, T0 + 1800, T0 + 1815)
    assert sessions(m)[0].closed_by == "space"
    cross(m, T0 + 1900, inbound=False, plate="123ABC02")
    s = sessions(m)[0]
    assert s.closed_by == "gate" and s.exit_ts == T0 + 1901


def test_gate_direction_filter(services):
    m = make_module(services, gate_params={"direction": "in", "in_side": "right"})
    park(m, T0, T0 + 20, plate="123ABC02")
    cross(m, T0 + 100, inbound=False, plate="123ABC02")
    assert sessions(m)[0].exit_ts is None
    assert "gate_cross" not in services.types()


def test_gate_in_side_left(services):
    m = make_module(services, gate_params={"direction": "both", "in_side": "left"})
    cross(m, T0, inbound=False, plate="123ABC02")          # moving up = towards the left side
    ev = [e for e in services.events if e.type == "gate_cross"][0]
    assert ev.data["direction"] == "in"


def test_presessions_expire_on_tick(services):
    m = make_module(services)
    cross(m, T0, plate="123ABC02")
    assert len(m._pre) == 1
    m.on_tick(T0 + 601 + 1)
    assert m._pre == []


# ---------------------------------------------------------------- live state and restart

def test_live_state_and_running_amount(services):
    m = make_module(services)
    park(m, T0, T0 + 20)
    services.clock = T0 + 15 * 60 + 1
    st = m.live_state(None)
    [item] = st["sessions"]
    assert item["state"] == "billable" and item["amount_kzt"] == 54
    services.clock = T0 + 60
    assert m.live_state(SPACE_CAM)["items"][0]["state"] == "grace"
    assert m.live_state(99)["items"] == []


def test_recently_closed_sessions_stay_in_items(services):
    m = make_module(services)
    park(m, T0, T0 + 20)
    empty(m, T0 + 20, T0 + 31)
    services.clock = T0 + 100
    st = m.live_state(None)
    assert len(st["items"]) == 1 and st["items"][0]["state"] == "closed" and st["sessions"] == []
    services.clock = T0 + 2000
    assert m.live_state(None)["items"] == []


def test_restart_restores_occupied_spaces(services):
    m = make_module(services)
    park(m, T0, T0 + 20)
    m2 = create_module()
    services.settings["_db_engine"] = m.engine
    m2.start(services)
    assert m2._spaces[(SPACE_CAM, 30)].occupied
    empty(m2, T0 + 100, T0 + 111)
    assert sessions(m2)[0].exit_ts is not None
