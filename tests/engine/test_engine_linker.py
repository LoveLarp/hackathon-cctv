from engine.linker import Linker, plates_match
from engine.types import NA_PLATE, PlateRead, Track, VehicleClass


def tr(cam, tid, plate, ts, valid=True, conf=0.9):
    t = Track(camera_id=cam, track_id=tid, bbox=(0, 0, 10, 10), cls=VehicleClass.car, conf=0.9,
              first_ts=ts, last_ts=ts, speed_px_s=0, stationary_since=None)
    t.plate = PlateRead(plate, conf, valid)
    return t


def test_plates_match():
    assert plates_match("123ABC02", "123ABC02")
    assert plates_match("123ABC02", "123ABG02")
    assert plates_match("123ABC02", "123AB02")
    assert not plates_match("123ABC02", "124ABG02")
    assert not plates_match(NA_PLATE, NA_PLATE)


def test_exact_and_fuzzy_link_across_cameras():
    lk = Linker(window_s=600)
    a = tr(1, 5, "123ABC02", 100)
    gid = lk.assign(a)
    assert gid and a.global_id == gid
    b = tr(2, 9, "123ABC02", 160)
    assert lk.assign(b) == gid
    c = tr(3, 1, "123ABG02", 200)    # one wrong character
    assert lk.assign(c) == gid
    d = tr(3, 2, "777XYZ01", 210)
    assert lk.assign(d) != gid
    assert len(lk.sightings(gid)) == 3


def test_na_and_invalid_never_link():
    lk = Linker()
    assert lk.assign(tr(1, 1, NA_PLATE, 0, valid=False)) is None
    assert lk.assign(tr(2, 1, NA_PLATE, 1, valid=False)) is None
    assert lk.assign(tr(1, 2, "HELLO", 2, valid=False)) is None
    t = tr(1, 3, "123ABC02", 3)
    t.plate = None
    assert lk.assign(t) is None


def test_window_expiry():
    lk = Linker(window_s=60)
    g1 = lk.assign(tr(1, 1, "123ABC02", 0))
    g2 = lk.assign(tr(2, 1, "123ABC02", 500))
    assert g1 != g2


def test_track_keeps_id_when_plate_later_lost():
    lk = Linker()
    t = tr(1, 1, "123ABC02", 0)
    g = lk.assign(t)
    t.plate = PlateRead(NA_PLATE, 0, False)
    t.last_ts = 5
    assert lk.assign(t) == g


def test_two_cars_on_one_camera_at_once_never_share_an_id():
    lk = Linker()
    a, b = tr(1, 1, "123ABC02", 10.0), tr(1, 2, "123ABD02", 10.0)
    assert lk.assign(a) != lk.assign(b)


def test_region_digits_must_agree_for_a_fuzzy_link():
    lk = Linker()
    assert lk.assign(tr(1, 1, "123ABC02", 10.0)) != lk.assign(tr(2, 1, "123ABC07", 20.0))


def test_no_fuzzy_chains():
    lk = Linker()
    g1 = lk.assign(tr(1, 1, "100AAA02", 10.0))
    g2 = lk.assign(tr(2, 1, "100AAB02", 20.0))     # distance 1: same car
    g3 = lk.assign(tr(3, 1, "100ABB02", 30.0))     # 1 from the second, 2 from the first
    assert g1 == g2 and g3 != g1


def test_plate_correction_leaves_a_wrong_link():
    lk = Linker()
    ga = lk.assign(tr(1, 1, "123ABC02", 10.0))
    t = tr(2, 5, "123ABD02", 20.0)                # misread links it to car A
    assert lk.assign(t) == ga
    t.plate = PlateRead("777XYZ02", 0.95, True)    # the vote converges on the true plate
    assert lk.assign(t) != ga


def test_forget_camera_drops_recycled_keys():
    lk = Linker()
    g_old = lk.assign(tr(1, 0, "123ABC02", 10.0))
    lk.forget_camera(1)
    assert lk.assign(tr(1, 0, "999ZZZ01", 20.0)) != g_old
