import threading
from collections import Counter

import numpy as np

from engine.scheduler import MotionGate, Scheduler
from engine.types import Frame


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeCams:
    """Every camera always has a fresh frame; camera 'static' ones never change their pixels."""

    def __init__(self, ids, static=()):
        self.seq = {i: 0 for i in ids}
        self.static = set(static)
        self.rng = np.random.default_rng(0)
        self.base = np.zeros((72, 128, 3), np.uint8)

    def tick(self):
        for i in self.seq:
            self.seq[i] += 1

    def get(self, cam_id):
        if cam_id not in self.seq:
            return None
        img = self.base if cam_id in self.static else self.rng.integers(0, 255, (72, 128, 3), dtype=np.uint8)
        return Frame(camera_id=cam_id, ts=0.0, image=img, seq=self.seq[cam_id])


def drive(sched, cams, clock, seconds, step=0.01, workers=1):
    served = Counter()
    for _ in range(int(seconds / step)):
        clock.t += step
        cams.tick()
        for _w in range(workers):
            job = sched.acquire(timeout=0)
            if job is None:
                break
            served[job[0]] += 1
            sched.release(job[0])
    return served


def test_round_robin_is_fair_when_saturated():
    clock = FakeClock()
    cams = FakeCams([1, 2, 3, 4])
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: 0.0, motion_gate=False)
    for c in cams.seq:
        s.set_camera(c, fps_cap=1000)  # cap far above capacity → pure round robin
    served = drive(s, cams, clock, 4.0)
    counts = list(served.values())
    assert len(counts) == 4
    assert max(counts) - min(counts) <= 1


def test_fps_cap_respected():
    clock = FakeClock()
    cams = FakeCams([1, 2])
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: 0.0, motion_gate=False)
    s.set_camera(1, fps_cap=5)
    s.set_camera(2, fps_cap=10)
    served = drive(s, cams, clock, 10.0)
    assert 45 <= served[1] <= 52
    assert 92 <= served[2] <= 102


def test_motion_gate_drops_idle_camera_to_idle_fps():
    clock = FakeClock()
    cams = FakeCams([1, 2], static=[2])
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: 0.0, idle_fps=1.0)
    s.set_camera(1, fps_cap=8)
    s.set_camera(2, fps_cap=8)
    served = drive(s, cams, clock, 20.0)
    assert served[1] >= 150
    assert served[2] <= 20 + 3 * 8 + 2   # ~1 fps after the initial hold window
    # a moving track keeps the camera at full rate even without pixel motion
    s.report_tracks(2, True)
    served2 = drive(s, cams, clock, 5.0)
    assert served2[2] >= 35


def test_cpu_budget_slows_everyone():
    clock = FakeClock()
    cams = FakeCams([1, 2])
    load = {"v": 99.0}
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: load["v"], cpu_budget_pct=50, motion_gate=False)
    s.set_camera(1, fps_cap=10)
    s.set_camera(2, fps_cap=10)
    drive(s, cams, clock, 15.0)
    assert s.factor > 2
    served = drive(s, cams, clock, 5.0)
    assert served[1] < 30 and abs(served[1] - served[2]) <= 2
    load["v"] = 10.0
    drive(s, cams, clock, 30.0)
    assert s.factor < 1.5


def test_camera_never_given_to_two_workers():
    clock = FakeClock()
    cams = FakeCams([1])
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: 0.0, motion_gate=False)
    s.set_camera(1, fps_cap=1000)
    cams.tick()
    clock.t += 1
    assert s.acquire(timeout=0) is not None
    cams.tick()
    clock.t += 1
    assert s.acquire(timeout=0) is None   # still busy
    s.release(1)
    assert s.acquire(timeout=0) is not None


def test_same_frame_not_processed_twice():
    clock = FakeClock()
    cams = FakeCams([1])
    s = Scheduler(cams.get, clock=clock, cpu_sampler=lambda: 0.0, motion_gate=False)
    s.set_camera(1, fps_cap=1000)
    cams.tick()
    clock.t += 1
    s.acquire(timeout=0)
    s.release(1)
    clock.t += 1
    assert s.acquire(timeout=0) is None


def test_motion_gate_unit():
    g = MotionGate(hold_s=1.0)
    a = np.zeros((100, 100, 3), np.uint8)
    g.update(a, 0.0)
    assert not g.update(a, 2.0)
    b = a.copy()
    b[40:60, 40:60] = 255
    assert g.update(b, 2.1)


def test_blocking_acquire_wakes_on_release():
    cams = FakeCams([1])
    s = Scheduler(cams.get, cpu_sampler=lambda: 0.0, motion_gate=False)
    s.set_camera(1, fps_cap=1000)
    cams.tick()
    assert s.acquire(timeout=0.5) is not None
    cams.tick()
    got = []
    th = threading.Thread(target=lambda: got.append(s.acquire(timeout=2.0)))
    th.start()
    s.release(1)
    th.join(3)
    assert got and got[0] is not None
