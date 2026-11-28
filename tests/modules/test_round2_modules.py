"""Round-2 regressions: parking swap / manual close / removed zones."""
from __future__ import annotations

from types import SimpleNamespace

from sqlmodel import Session, select

from engine.types import Colour, Zone
from mod_fixtures import FakeServices, make_track, make_update, square
from modules.parking import create_module as pk_create
from modules.parking.models import PKSession

T0 = 1_764_150_000.0
BOX = (100, 100, 300, 250)


# ---------------------------------------------------------------- parking
def pk_module():
    s = FakeServices()
    s.zones_by_cam[3] = [Zone(id=30, camera_id=3, kind="space", label="A-01", polygon=square(0, 0, 300, 300), params={}),
                         Zone(id=31, camera_id=3, kind="space", label="A-02", polygon=square(400, 0, 700, 300), params={})]
    m = pk_create()
    m.start(s)
    return s, m


def pk_rows(m):
    with Session(m.engine) as ss:
        return list(ss.exec(select(PKSession).order_by(PKSession.id)).all())


PBOX = (50, 50, 250, 250)


def pk_run(m, frames, look_at):
    """Car 1 stands still; it is hidden (reported at its last box) for frames 20-24; `look_at(i)`
    gives the colour it shows at frame i."""
    last = T0
    for i in range(frames):
        ts = T0 + i
        if 20 <= i < 25:
            tr = make_track(3, 1, PBOX, ts=last, stationary_since=T0, first_ts=T0)
        else:
            last = ts
            tr = make_track(3, 1, PBOX, ts=ts, stationary_since=T0, colour=look_at(i), first_ts=T0)
        m.on_update(make_update(3, ts, [tr]))


def test_single_odd_frame_after_a_gap_does_not_split():
    for at in (25, 26, 1800):
        s, m = pk_module()
        pk_run(m, 2000 if at == 1800 else 60, lambda i, at=at: Colour.red if i == at else Colour.white)
        assert len(pk_rows(m)) == 1


def test_late_flip_long_after_the_gap_does_not_split():
    s, m = pk_module()
    pk_run(m, 200, lambda i: Colour.red if i >= 100 else Colour.white)
    assert len(pk_rows(m)) == 1


def test_real_swap_right_after_the_gap_still_splits():
    s, m = pk_module()
    pk_run(m, 60, lambda i: Colour.red if i >= 25 else Colour.white)
    rows = pk_rows(m)
    assert [r.colour for r in rows] == ["white", "red"] and rows[0].exit_ts == T0 + 19


def test_manual_close_ignores_reid_successor_born_still():
    s, m = pk_module()
    for i in range(30):
        m.on_update(make_update(3, T0 + i, [make_track(3, 1, PBOX, ts=T0 + i, stationary_since=T0, first_ts=T0)]))
    s.clock = T0 + 30
    m.manual_close(pk_rows(m)[0].id)
    for i in range(30, 35):
        m.on_update(make_update(3, T0 + i, [make_track(3, 1, PBOX, ts=T0 + i, stationary_since=T0, first_ts=T0)]))
    for i in range(35, 80):
        m.on_update(make_update(3, T0 + i, [make_track(3, 7, PBOX, ts=T0 + i, stationary_since=T0 + 35,
                                                       first_ts=T0 + 35)]))
    assert len(pk_rows(m)) == 1


def _open_session(m, n=30):
    for i in range(n):
        m.on_update(make_update(3, T0 + i, [make_track(3, 1, PBOX, ts=T0 + i, stationary_since=T0)]))


def test_session_closes_when_space_zone_is_deleted_on_next_update():
    s, m = pk_module()
    _open_session(m)
    s.zones_by_cam[3] = s.zones_by_cam[3][1:]
    m.on_update(make_update(3, T0 + 31, []))
    (r,) = pk_rows(m)
    assert r.closed_by == "zone_removed" and r.exit_ts == T0 + 29 and m.live_state(3)["sessions"] == []
    assert "session_close" in s.types("parking")


def test_zones_changed_hook_and_camera_removed_hook_close_sessions():
    s, m = pk_module()
    _open_session(m)
    s.zones_by_cam[3] = s.zones_by_cam[3][1:]
    s.clock = T0 + 100
    m.zones_changed(3, s.zones_by_cam[3])
    assert pk_rows(m)[0].closed_by == "zone_removed"
    s, m = pk_module()
    _open_session(m)
    m.camera_removed(3)
    assert pk_rows(m)[0].closed_by == "zone_removed"


def test_tick_closes_session_of_camera_that_stopped_sending():
    s, m = pk_module()
    _open_session(m)
    s.zones_by_cam[3] = s.zones_by_cam[3][1:]
    m.on_tick(T0 + 100)
    assert pk_rows(m)[0].exit_ts is None          # grace: one missing look is not enough
    m.on_tick(T0 + 110)
    assert pk_rows(m)[0].closed_by == "zone_removed"


def test_tick_keeps_session_while_zone_exists():
    s, m = pk_module()
    _open_session(m)
    for k in range(10):
        m.on_tick(T0 + 100 + k * 10)
    assert pk_rows(m)[0].exit_ts is None
