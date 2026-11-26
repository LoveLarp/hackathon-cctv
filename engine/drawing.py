"""Platform-facing overlay entry point (the renderer itself lives in engine/draw.py).

    draw_overlay(image, zones, tracks, now, extra=None) -> new image

`extra` is the platform's per-track label map: {(camera_id, track_id): {"text": "1:05/5:00", "state": "counting"}}
(plain track_id keys are accepted too). Tracks without an extra label that are stationary get a
"still m:ss" label computed from `now`.
"""
from __future__ import annotations

import numpy as np

from engine.draw import draw_overlay as _draw
from engine.types import Track, Zone


def _labels(tracks: list[Track], now: float, extra: dict | None) -> tuple[dict, dict]:
    labels: dict[int, str] = {}
    states: dict[int, str] = {}
    extra = extra or {}
    for t in tracks:
        e = extra.get((t.camera_id, t.track_id), extra.get(t.track_id))
        if isinstance(e, dict):
            if e.get("text"):
                labels[t.track_id] = str(e["text"])
            if e.get("state"):
                states[t.track_id] = str(e["state"])
        elif isinstance(e, str):
            labels[t.track_id] = e
        elif t.stationary_since is not None and now:
            s = max(0, int(now - t.stationary_since))
            labels[t.track_id] = f"still {s // 60}:{s % 60:02d}"
    return labels, states


def draw_overlay(image: np.ndarray, zones: list[Zone], tracks: list[Track], now: float,
                 extra: dict | None = None, zone_states: dict | None = None) -> np.ndarray:
    labels, states = _labels(list(tracks), now, extra)
    return _draw(image, zones, tracks, track_labels=labels, track_states=states, zone_states=zone_states)
