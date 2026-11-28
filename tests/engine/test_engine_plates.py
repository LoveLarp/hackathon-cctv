import numpy as np
import pytest

from engine.plates import PlateManager, PlateVoter, clean_plate_text, is_valid_kz, normalize_kz, plate_region
from engine.types import NA_PLATE, PlateRead, Track, VehicleClass


@pytest.mark.parametrize("raw,expected", [
    ("123ABC02", "123ABC02"),
    ("123 ABC 02", "123ABC02"),
    ("123-ab-17", "123AB17"),
    ("777 КАЕ 01", "777KAE01"),          # Cyrillic look-alikes → Latin
    ("123АВС20", "123ABC20"),
    ("I23ABC02", "123ABC02"),             # OCR confusion in a digit position
    ("123A8C02", "123ABC02"),             # 8 → B in a letter position
    ("123ABCO2", "123ABC02"),             # O → 0 in the region
    ("A123BCD", "A123BCD"),               # 1993-2012 format
    ("a 123 bc", "A123BC"),
])
def test_normalize_valid(raw, expected):
    text, valid = normalize_kz(raw)
    assert valid, raw
    assert text == expected


@pytest.mark.parametrize("raw", ["123ABC21", "123ABC00", "1ABC02", "HELLO", "1234567890", "12ABCDE02",
                                 "84-82-FL"])   # Portuguese plate must not be forced into the old KZ format
def test_normalize_invalid(raw):
    _, valid = normalize_kz(raw)
    assert not valid


def test_empty_is_na():
    assert normalize_kz("") == (NA_PLATE, False)
    assert normalize_kz("--  ") == (NA_PLATE, False)


def test_helpers():
    assert clean_plate_text("12а-в") == "12AB"
    assert is_valid_kz("001AAA20")
    assert not is_valid_kz("001AAA21")
    assert plate_region("123ABC17") == "17"
    assert plate_region("A123BCD") is None


def test_voter_weighted_and_na():
    v = PlateVoter()
    assert v.best().text == NA_PLATE
    v.add(PlateRead("HELLO", 0.99, False))
    assert v.best().text == NA_PLATE  # invalid reads never win
    v.add(PlateRead("123ABC02", 0.6, True))
    v.add(PlateRead("123ABC02", 0.7, True))
    v.add(PlateRead("128ABC02", 0.9, True))
    best = v.best()
    assert best.text == "123ABC02" and best.valid_kz
    assert 0 < best.conf <= 1
    assert v.top(2)[0][0] == "123ABC02"
    assert not v.locked()
    for _ in range(4):
        v.add(PlateRead("123ABC02", 0.95, True))
    assert v.locked()


class _FakeReader:
    def __init__(self):
        self.calls = 0

    def read(self, crop):
        self.calls += 1
        return PlateRead("123ABC02", 0.9, True, crop[:5, :10])


def _track(tid, bbox=(0, 0, 120, 100)):
    return Track(camera_id=1, track_id=tid, bbox=bbox, cls=VehicleClass.car, conf=0.9,
                 first_ts=0, last_ts=0, speed_px_s=0, stationary_since=None)


def test_plate_manager_every_k_and_lock():
    r = _FakeReader()
    pm = PlateManager(reader=r, every_k=3)
    img = np.zeros((200, 200, 3), np.uint8)
    for seq in range(9):
        t = _track(1)
        pm.process(img, [t], seq)
        assert t.plate.text in ("123ABC02",)
    assert r.calls == 3  # seq 0, 3, 6 → then locked
    pm.process(img, [_track(2, (0, 0, 20, 20))], 10)  # too small to read
    assert r.calls == 3
    pm.forget([1, 2])
    assert not pm.voters


class _ScriptReader:
    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = []

    def read(self, crop):
        self.calls.append(crop.shape)
        text = self.texts.pop(0) if self.texts else "NA"
        return PlateRead(text, 0.9, text != NA_PLATE)


def test_reverify_restarts_the_vote_and_keeps_the_old_plate_until_a_new_read():
    r = _ScriptReader(["123ABC02"] * 3 + ["NA", "777XYZ02"])
    pm = PlateManager(reader=r, every_k=1)
    img = np.zeros((200, 200, 3), np.uint8)
    for seq in range(3):
        t = _track(1)
        pm.process(img, [t], seq)
    pm.reverify([1])
    t = _track(1)
    pm.process(img, [t], 3)           # the read fails: still shows the old plate
    assert t.plate.text == "123ABC02"
    t = _track(1)
    pm.process(img, [t], 4)
    assert t.plate.text == "777XYZ02"


def test_passing_car_is_read_before_parked_cars_that_keep_failing():
    r = _ScriptReader([])             # every read fails
    pm = PlateManager(reader=r, every_k=1)
    img = np.zeros((400, 400, 3), np.uint8)
    parked = [Track(camera_id=1, track_id=i, bbox=(0, 0, 150, 150), cls=VehicleClass.car, conf=0.9, first_ts=0,
                    last_ts=0, speed_px_s=0, stationary_since=0.0) for i in range(8)]
    for seq in range(40):
        pm.process(img, parked, seq)
    passing = _track(99, (0, 0, 120, 100))
    pm.process(img, parked + [passing], 40)
    assert 99 in pm._last_seq


def test_reads_are_rationed_per_processed_frame_not_per_ingest_seq():
    r = _ScriptReader([])             # an unreadable parked car
    pm = PlateManager(reader=r, every_k=3)
    img = np.zeros((200, 200, 3), np.uint8)
    for i in range(120):              # camera processed at 1 fps while ingesting 100 frames per step
        pm.process(img, [_track(1)], i * 100)
    assert len(r.calls) <= 20


def test_reverify_fallback_is_not_a_confident_read():
    r = _ScriptReader(["123ABC02"] * 3)
    pm = PlateManager(reader=r, every_k=1)
    img = np.zeros((200, 200, 3), np.uint8)
    for seq in range(3):
        pm.process(img, [_track(1)], seq)
    pm.reverify([1])
    t = _track(1)
    pm.process(img, [t], 3)
    assert t.plate.text == "123ABC02" and t.plate.conf <= 0.5
