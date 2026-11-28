"""Tracker lifecycle regressions: time-based track life, id churn, time gaps, low-confidence spawns,
and frame seq restarts after a camera reconnect."""
import numpy as np

from engine.scheduler import Scheduler
from engine.tracker import CameraTracker
from engine.types import Detection, Frame, VehicleClass

IMG = np.zeros((4, 4, 3), np.uint8)
BOX = (100.0, 100.0, 300.0, 250.0)


def det(b=BOX, conf=0.8):
    return Detection(tuple(map(float, b)), VehicleClass.car, conf)


class Feed:
    def __init__(self, **kw):
        self.tr = CameraTracker(1, **kw)
        self.seq = 0

    def step(self, ts, dets):
        self.seq += 1
        return self.tr.update(Frame(camera_id=1, ts=ts, image=IMG, seq=self.seq), dets)


def test_parked_car_hidden_for_25s_at_idle_fps_keeps_one_id():
    f, ts = Feed(), 0.0
    for _ in range(20):
        a, _ = f.step(ts, [det()]); ts += 1.0
    (car,) = a
    assert car.stationary_since is not None
    for _ in range(25):                       # a bus stands in front of it, 1 processed frame per second
        a, e = f.step(ts, []); ts += 1.0
        assert [t.track_id for t in a] == [car.track_id] and not e
    for _ in range(10):
        a, _ = f.step(ts, [det()]); ts += 1.0
        assert [t.track_id for t in a] == [car.track_id]   # never two tracks for one car


def test_moving_car_that_vanishes_ends_after_lost_s():
    f, ts = Feed(lost_s=4.0), 0.0
    for i in range(10):
        f.step(ts, [det((100 + 30 * i, 100, 300 + 30 * i, 250))]); ts += 0.125
    ended_at = None
    for _ in range(60):
        a, e = f.step(ts, [])
        if e:
            ended_at = ts
            break
        ts += 0.125
    assert ended_at is not None and 4.0 <= ended_at - 1.125 <= 4.5


def test_slow_processing_stretches_track_life():
    f, ts = Feed(lost_s=4.0), 0.0
    for _ in range(6):
        f.step(ts, [det((100, 100, 300, 250))]); ts += 3.0    # CPU budget: one frame every 3 s
    _, e = f.step(ts, []); ts += 3.0
    _, e2 = f.step(ts, [])                                    # 6 s missing > lost_s, < 2.5 × interval
    assert not e and not e2


def test_long_time_gap_does_not_carry_identity_or_parking_time():
    f, ts = Feed(), 1000.0
    for _ in range(20):
        a, _ = f.step(ts, [det()]); ts += 1.0
    old = a[0]
    assert old.stationary_since is not None
    ts += 600                                                 # camera offline for 10 minutes
    a, e = f.step(ts, [det()])
    assert [t.track_id for t in e] == [old.track_id]
    for _ in range(3):
        ts += 1.0
        a, _ = f.step(ts, [det()])
    (new,) = a
    assert new.track_id != old.track_id
    assert new.first_ts > old.last_ts and (new.stationary_since is None or new.stationary_since > old.last_ts)


def test_clock_going_backwards_restarts_tracking():
    f = Feed()
    for i in range(5):
        a, _ = f.step(100.0 + i, [det()])
    a, e = f.step(50.0, [det()])
    assert e and all(t.track_id != e[0].track_id for t in a)


def test_low_confidence_car_gets_a_track():
    f, ts = Feed(), 0.0
    a = []
    for _ in range(5):
        a, _ = f.step(ts, [det(conf=0.4)]); ts += 0.2
    assert len(a) == 1


def test_scheduler_resumes_after_source_seq_restarts():
    state = {"seq": 0}
    clock = [0.0]

    def get(cid):
        return Frame(camera_id=cid, ts=clock[0], image=np.zeros((90, 160, 3), np.uint8),
                     seq=state["seq"]) if state["seq"] else None

    s = Scheduler(get, motion_gate=False, clock=lambda: clock[0], cpu_sampler=lambda: 0.0)
    s.set_camera(1, fps_cap=8)

    def run(n):
        done = 0
        for _ in range(n):
            state["seq"] += 1
            clock[0] += 0.04
            if s.acquire(timeout=0):
                s.release(1)
                done += 1
        return done

    assert run(25 * 60) > 400
    state["seq"] = 0                          # reconnect: a new Source counts from 1 again
    assert run(25 * 10) > 60


def test_camera_frames_get_monotonic_seq_across_sources():
    from types import SimpleNamespace

    from engine.camera_manager import _Camera

    cam = _Camera(SimpleNamespace(_cams={}), {"id": 1, "source_type": "file", "url": "x.mp4"})
    first = Frame(camera_id=1, ts=0.0, image=IMG, seq=500)
    cam._store(first)
    rebuilt = Frame(camera_id=1, ts=1.0, image=IMG, seq=1)   # first frame of a rebuilt source
    cam._store(rebuilt)
    assert cam.frame is rebuilt and rebuilt.seq > first.seq


def test_passing_car_does_not_steal_a_parked_cars_track():
    f, ts = Feed(), 0.0
    for _ in range(20):
        a, _ = f.step(ts, [det()]); ts += 0.5
    (car,) = a
    assert car.stationary_since is not None
    # a car drives past in front of the parked one (IoU with it ~0.2 when it appears) while the parked
    # car's own detection is missing for a few frames
    for i in range(8):
        x = -30 + i * 40
        a, _ = f.step(ts, [det((x, 100, x + 200, 250))]); ts += 0.5
    for _ in range(10):
        a, _ = f.step(ts, [det()]); ts += 0.5
    on_a = [t for t in a if t.track_id == car.track_id]
    assert len(on_a) == 1 and on_a[0].bbox == BOX
    assert len(a) == 1                                          # no duplicate track on the parked car


def test_adopt_never_takes_a_track_that_gets_its_own_detection_this_frame():
    f = Feed()
    tr = f.tr
    a, _ = f.step(0.0, [det()])
    a, _ = f.step(0.2, [det()])
    (car,) = a
    st = tr._states[car.track_id]
    st.missed = 2                     # it was hidden; this frame both it and a newcomer show up

    class Out:
        tracker_id = [999, car.track_id - tr._id_base]
        xyxy = [BOX, BOX]
        class_id = [0, 0]
        confidence = [0.9, 0.9]

    tr._bt.update = lambda sd: Out()
    a, _ = f.step(0.4, [])
    assert tr._alias[999] != car.track_id
    assert any(t.track_id == car.track_id and t.last_ts == 0.4 for t in a)


def _park(f, ts, n=20, dt=1.0, box=BOX):
    for _ in range(n):
        a, e = f.step(ts, [det(box)]); ts += dt
    return a, ts


def test_one_frame_dip_of_a_parked_car_keeps_its_id_and_leaves_no_duplicate():
    for dt in (1.0, 0.5, 0.2):
        f = Feed()
        (car,), ts = _park(f, 0.0, n=int(10 / dt), dt=dt)
        ended = []
        a, e = f.step(ts, [det((103, 235, 180, 250))]); ts += dt     # IoU with the parked box ~0.1
        ended += e
        for _ in range(int(20 / dt)):
            a, e = f.step(ts, [det()]); ts += dt
            ended += e
            assert [t.track_id for t in a] == [car.track_id], dt     # one track, same id, every frame
        assert ended == []                                           # the split id left no trace


def test_car_that_drives_off_at_idle_fps_does_not_leave_a_stationary_ghost():
    f = Feed()
    (car,), ts = _park(f, 0.0)
    assert car.stationary_since is not None
    x, ended = 100.0, []
    for _ in range(6):                                               # 150 px per 1 s frame: IoU ~0.14
        x += 150
        a, e = f.step(ts, [det((x, 100, x + 200, 250))]); ts += 1.0
        ended += e
    assert car.track_id in [t.track_id for t in ended]
    assert all(t.track_id != car.track_id for t in a)                # no ghost left at the parking spot
    assert all(t.stationary_since is None for t in a)


def test_neighbour_pulling_in_beside_a_hidden_parked_car_does_not_take_its_id():
    for shift in (40, 80):
        f = Feed()
        (car,), ts = _park(f, 0.0)
        for k in range(4):                                           # A hidden; B drives in from the right
            x = 600 - (600 - (100 + shift)) * (k + 1) / 4
            f.step(ts, [det((x, 100, x + 200, 250))]); ts += 1.0
        b_box = (100 + shift, 100, 300 + shift, 250)
        for _ in range(6):
            a, _e = f.step(ts, [det(b_box)]); ts += 1.0
        assert car.track_id not in [t.track_id for t in a if t.last_ts == ts - 1.0]
        for _ in range(5):                                           # A visible again, next to B
            a, _e = f.step(ts, [det(BOX), det(b_box)]); ts += 1.0
        by_box = {t.bbox: t for t in a if t.last_ts == ts - 1.0}
        assert by_box[BOX].track_id == car.track_id
        assert by_box[tuple(map(float, b_box))].track_id != car.track_id
        assert len(a) == 2


def test_scene_guard_flags_a_turned_camera_and_freezes_tracks():
    import cv2

    from engine.pipeline import CameraPipeline, PipelineOptions
    from engine.scene import SceneGuard

    rng = np.random.default_rng(1)
    a = cv2.GaussianBlur(rng.integers(0, 255, (360, 640, 3), dtype=np.uint8), (0, 0), 6)
    b = cv2.GaussianBlur(rng.integers(0, 255, (360, 640, 3), dtype=np.uint8), (0, 0), 6)
    g = SceneGuard()
    assert not any(g.update(a, t) for t in range(5))
    assert [g.update(b, 5 + t) for t in range(3)][-1] is True
    assert g.update(a, 9) is False

    class Det:
        def detect(self, img, size=640, offset=(0, 0), clip=None):
            return [det()]

    p = CameraPipeline(1, Det(), options=PipelineOptions(attributes=False, roi=False))
    for t in range(4):
        up = p.process(Frame(camera_id=1, ts=float(t), image=a, seq=t + 1), [])
    ids = [x.track_id for x in up.tracks]
    for t in range(4, 10):
        up = p.process(Frame(camera_id=1, ts=float(t), image=b, seq=t + 1), [])
    assert p.scene.moved and [x.track_id for x in up.tracks] == ids and up.ended == []


def test_attributes_follow_a_different_car_under_the_same_track_id():
    from engine.attributes import AttributeManager
    from engine.types import Colour, Track

    am = AttributeManager(use_clip=False)
    def frame(bgr):
        img = np.zeros((300, 300, 3), np.uint8)
        img[60:240, 60:240] = bgr
        return img
    tr = Track(camera_id=1, track_id=7, bbox=(60.0, 60.0, 240.0, 240.0), cls=VehicleClass.car, conf=0.9,
               first_ts=0, last_ts=0, speed_px_s=0, stationary_since=0.0)
    for _ in range(10):
        am.process(frame((240, 240, 240)), [tr])
    first = tr.attrs.colour
    for _ in range(60):
        am.process(frame((30, 30, 220)), [tr])
    assert first != Colour.red and tr.attrs.colour == Colour.red
