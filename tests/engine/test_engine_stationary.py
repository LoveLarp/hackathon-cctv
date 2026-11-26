import numpy as np

from engine.tracker import MotionParams, MotionState


def _run(ms: MotionState, boxes, fps=10.0, t0=0.0, jitter=0.0, seed=0, scale=1.0):
    rng = np.random.default_rng(seed)
    out = []
    for i, b in enumerate(boxes):
        t = t0 + i / fps
        j = rng.normal(0, jitter, 4) if jitter else np.zeros(4)
        ms.update(t, t * scale, tuple(np.array(b, float) + j))
        out.append((t, ms.speed, ms.stationary_since))
    return out


def moving(n, start_x=0.0, v=40.0, fps=10.0, h=100.0):
    return [(start_x + v * i / fps, 100, start_x + v * i / fps + 150, 100 + h) for i in range(n)]


def still(n, x=0.0, h=100.0):
    return [(x, 100, x + 150, 100 + h)] * n


def test_moving_car_is_not_stationary():
    ms = MotionState()
    res = _run(ms, moving(50))
    assert all(r[2] is None for r in res)
    assert res[-1][1] > 30


def test_stops_then_stationary_after_enter_delay():
    ms = MotionState()
    boxes = moving(20) + still(40, x=40.0 * 19 / 10)
    res = _run(ms, boxes, jitter=1.5)
    stat = [r for r in res if r[2] is not None]
    assert stat, "never became stationary"
    first_flag_t = stat[0][0]
    since = stat[0][2]
    assert since <= first_flag_t - ms.p.enter_s + 1e-6   # since = when it fell still, not when flagged
    assert 1.9 <= since <= 3.5


def test_hysteresis_ignores_jitter_and_short_nudges():
    ms = MotionState()
    _run(ms, still(30), jitter=2.0)
    since = ms.stationary_since
    assert since is not None
    # a 0.3 s nudge of 20 px does not end the stationary state
    nudge = [(x * 2.0, 100, x * 2.0 + 150, 200) for x in range(1, 4)]
    _run(ms, nudge + still(10, x=6.0), t0=3.0, jitter=2.0)
    assert ms.stationary_since == since


def test_leaving_clears_stationary():
    ms = MotionState()
    _run(ms, still(30))
    assert ms.stationary_since is not None
    _run(ms, moving(25, start_x=0, v=80), t0=3.0)
    assert ms.stationary_since is None


def test_distance_invariance():
    """Same apparent motion in box heights/s → same normalised speed, near or far."""
    near, far = MotionState(), MotionState()
    _run(near, [(i * 10.0, 0, i * 10.0 + 200, 200) for i in range(30)])          # 1 box-h/s at h=200 (fps 10)
    _run(far, [(i * 2.5, 0, i * 2.5 + 50, 50) for i in range(30)])               # 1 box-h/s at h=50
    assert abs(near.speed - far.speed) < 2
    assert abs(near.speed - 50.0) < 5  # 10 px/frame * 10 fps / 200 px * 100


def test_scaled_clock_uses_media_time_for_motion():
    ms = MotionState(MotionParams())
    _run(ms, still(30), scale=60.0)
    # stationary_since is reported on the scaled clock
    assert ms.stationary_since is not None and ms.stationary_since == 0.0
