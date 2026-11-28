"""Cross-camera linking: give tracks on different cameras the same `global_id` when their plates agree.

A plate matches an earlier sighting if it is equal, or within Levenshtein distance 1 (rapidfuzz)
with the same region digits, and the earlier sighting was seen within `window_s`. NA / invalid plates
are never linked. Guards against merging different cars:
- two tracks seen at the same time on the same camera are never the same car;
- a fuzzy match must be close to every plate already linked under that global id (no chains
  100AAA01 ~ 100AAA02 ~ 100AAB02);
- when a track's plate changes to one that no longer matches, it leaves its old global id.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass

from rapidfuzz.distance import Levenshtein

from engine.types import NA_PLATE, Track


@dataclass
class _Sighting:
    global_id: str
    plate: str
    camera_id: int
    track_id: int
    last_ts: float
    first_ts: float = 0.0


def plates_match(a: str, b: str, max_dist: int = 1) -> bool:
    if not a or not b or a == NA_PLATE or b == NA_PLATE:
        return False
    if a == b:
        return True
    if abs(len(a) - len(b)) > max_dist:
        return False
    # the trailing region code (e.g. 02 Almaty) is printed large and read reliably: a difference
    # there is a different car, not a misread
    if len(a) >= 2 and len(b) >= 2 and a[-2:].isdigit() and b[-2:].isdigit() and a[-2:] != b[-2:]:
        return False
    return Levenshtein.distance(a, b, score_cutoff=max_dist) <= max_dist


class Linker:
    """Thread-safe. Call `assign(track)` whenever a track's plate changes or per update."""

    def __init__(self, window_s: float = 3600.0, max_dist: int = 1, min_conf: float = 0.3):
        self.window_s = window_s
        self.max_dist = max_dist
        self.min_conf = min_conf
        self._by_track: dict[tuple[int, int], _Sighting] = {}
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_s
        dead = [k for k, s in self._by_track.items() if s.last_ts < cutoff]
        for k in dead:
            del self._by_track[k]

    def assign(self, track: Track) -> str | None:
        """Set and return track.global_id (None when the plate is not usable)."""
        p = track.plate
        key = (track.camera_id, track.track_id)
        with self._lock:
            mine = self._by_track.get(key)
            if p is None or not p.valid_kz or p.text == NA_PLATE or p.conf < self.min_conf:
                if mine is not None:
                    mine.last_ts = track.last_ts
                    track.global_id = mine.global_id
                    return mine.global_id
                return None
            self._prune(track.last_ts)
            if mine is not None and mine.plate == p.text:
                mine.last_ts = track.last_ts
                track.global_id = mine.global_id
                return mine.global_id
            others = {k: s for k, s in self._by_track.items() if k != key}
            # best match among other sightings: exact first, then most recent fuzzy
            best: _Sighting | None = None
            best_key = None
            for k, s in others.items():
                if track.last_ts - s.last_ts > self.window_s:
                    continue
                if s.camera_id == track.camera_id and s.last_ts >= track.first_ts:
                    continue          # both on this camera at the same time: two different cars
                if s.plate == p.text:
                    rank = (0, -s.last_ts)
                elif plates_match(s.plate, p.text, self.max_dist):
                    rank = (1, -s.last_ts)
                else:
                    continue
                if rank[0] == 1 and not all(plates_match(o.plate, p.text, self.max_dist)
                                            for o in others.values() if o.global_id == s.global_id):
                    continue
                if best_key is None or rank < best_key:
                    best, best_key = s, rank
            if best is not None:
                gid = best.global_id
            elif mine is not None and plates_match(mine.plate, p.text, self.max_dist):
                gid = mine.global_id      # a refined read of the same car
            else:
                gid = uuid.uuid4().hex[:12]
            first = mine.first_ts if mine is not None else track.first_ts
            self._by_track[key] = _Sighting(gid, p.text, track.camera_id, track.track_id, track.last_ts, first)
            track.global_id = gid
            return gid

    def forget_camera(self, camera_id: int) -> None:
        """A camera's pipeline was rebuilt: its track ids restart, so old (camera, track) keys must go."""
        with self._lock:
            for k in [k for k in self._by_track if k[0] == camera_id]:
                del self._by_track[k]

    def sightings(self, global_id: str) -> list[tuple[int, int, str, float]]:
        with self._lock:
            return [(s.camera_id, s.track_id, s.plate, s.last_ts)
                    for s in self._by_track.values() if s.global_id == global_id]

    def reset(self) -> None:
        with self._lock:
            self._by_track.clear()
