"""Parking identity regressions: exit time from the last real sighting, car swaps on one spot,
id churn, manual close, gate hysteresis and gate-out matching, testing-mode clock scale."""
from __future__ import annotations

from mod_fixtures import FakeServices, make_track, make_update
from test_pk_module import GATE_CAM, PARKED, SPACE_CAM, cross, empty, make_module, sessions


def frame(m, ts, *tracks, ended=()):
    m.on_update(make_update(SPACE_CAM, float(ts), list(tracks), ended=list(ended)))


def car(ts, track_id=1, plate="111AAA02", still=0.0, first=0.0, last=None, bbox=PARKED, conf=0.9):
    t = make_track(camera_id=SPACE_CAM, track_id=track_id, ts=ts, bbox=bbox, stationary_since=still,
                   plate=plate, plate_conf=conf, first_ts=first)
    if last is not None:
        t.last_ts = float(last)       # a hidden track reported at its last box
    return t


def test_exit_time_is_the_last_real_sighting_not_the_hidden_track():
    m = make_module(FakeServices())
    for ts in range(0, 100):
        frame(m, ts, car(ts))
    for ts in range(100, 130):                # tracker keeps reporting the vanished car for 30 s
        frame(m, ts, car(ts, last=99))
    empty(m, 130, 145)
    (r,) = sessions(m)
    assert r.exit_ts == 99


def test_another_car_on_the_same_spot_after_a_gap_is_a_new_session():
    m = make_module(FakeServices())
    for ts in range(0, 100):
        frame(m, ts, car(ts))
    for ts in range(100, 105):                # hidden
        frame(m, ts, car(ts, last=99))
    for ts in range(105, 200):                # the same track id now reads a different plate
        frame(m, ts, car(ts, plate="222BBB02"))
    a, b = sessions(m)
    assert (a.plate, a.exit_ts) == ("111AAA02", 99)
    assert (b.plate, b.entry_ts, b.exit_ts) == ("222BBB02", 105, None)


def test_same_car_hidden_keeps_its_session():
    m = make_module(FakeServices())
    for ts in range(0, 60):
        frame(m, ts, car(ts))
    for ts in range(60, 78):
        frame(m, ts, car(ts, last=59))
    for ts in range(78, 140):
        frame(m, ts, car(ts))
    (r,) = sessions(m)
    assert r.exit_ts is None and r.plate == "111AAA02"


def test_new_id_for_the_same_parked_car_continues_the_session():
    m = make_module(FakeServices())
    for ts in range(0, 60):
        frame(m, ts, car(ts))
    for ts in range(60, 140):                 # id churn: new track, still from birth, NA plate
        frame(m, ts, car(ts, track_id=2, plate="NA", still=60.0, first=60.0))
    (r,) = sessions(m)
    assert r.exit_ts is None and m._spaces[(SPACE_CAM, 30)].track_id == 2


def test_car_that_drove_in_after_the_occupant_left_is_a_new_session():
    m = make_module(FakeServices())
    for ts in range(0, 60):
        frame(m, ts, car(ts))
    for ts in range(60, 63):                  # the occupant drives off
        frame(m, ts, car(ts, still=None))
    for ts in range(63, 66):
        frame(m, ts)
    for ts in range(66, 100):                 # car B drove in (born at 50 far away), stands since 66
        frame(m, ts, car(ts, track_id=2, plate="NA", still=66.0, first=50.0))
    a, b = sessions(m)
    assert a.exit_ts == 62 and b.entry_ts == 66 and b.track_id == 2


def test_manual_close_frees_the_space_for_the_next_car():
    m = make_module(FakeServices())
    for ts in range(0, 40):
        frame(m, ts, car(ts))
    (r,) = sessions(m)
    m.services.clock = 1000.0
    m.manual_close(r.id)
    for ts in range(40, 60):                  # the same car still stands there: no new session
        frame(m, ts, car(ts))
    assert len(sessions(m)) == 1
    frame(m, 60)
    for ts in range(61, 90):                  # the next car gets one
        frame(m, ts, car(ts, track_id=5, plate="333CCC02", still=61.0, first=61.0))
    assert len(sessions(m)) == 2


def test_car_waiting_on_the_gate_line_counts_once():
    services = FakeServices()
    m = make_module(services)
    for i in range(30):                       # anchor jitters ±3 px around y=500
        ts = 10.0 + i
        y = 500 + (3 if i % 2 else -3)
        m.on_update(make_update(GATE_CAM, ts, [make_track(camera_id=GATE_CAM, track_id=7, ts=ts,
                                                          bbox=(450, y - 80, 550, y))]))
    assert services.types().count("gate_cross") == 0
    cross(m, 100.0, inbound=True)
    assert services.types().count("gate_cross") == 1


def test_gate_out_closes_the_exact_plate_not_a_fleet_neighbour():
    services = FakeServices()
    m = make_module(services)
    for ts in range(0, 30):
        frame(m, ts, car(ts, plate="123ABC02"),
              make_track(camera_id=SPACE_CAM, track_id=2, ts=ts, bbox=(450, 50, 650, 250),
                         stationary_since=5.0, plate="124ABC02", first_ts=5.0))
    cross(m, 50.0, inbound=False, plate="123ABC02", track_id=9)
    by_plate = {r.plate: r for r in sessions(m)}
    assert by_plate["123ABC02"].closed_by == "gate" and by_plate["124ABC02"].exit_ts is None


def test_testing_mode_scales_physical_tolerances():
    services = FakeServices()
    services.clock_scale = 30.0               # a test job at 30× speed-up
    m = make_module(services)
    for ts in range(0, 200, 5):               # car parked: needs occupy_s × 30 = 300 scaled s
        frame(m, ts, car(ts))
    assert sessions(m) == []
    for ts in range(200, 400, 5):
        frame(m, ts, car(ts))
    assert len(sessions(m)) == 1

