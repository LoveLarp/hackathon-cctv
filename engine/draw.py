"""Overlay renderer for `stream?overlay=1`, snapshots and the annotated test MP4.

    draw_overlay(image, zones, tracks, track_labels=None, zone_states=None, roi=None, copy=True) -> image

Zones are drawn as their real markings: 1.4 solid yellow, 1.10 dashed yellow, 1.17 yellow zigzag;
spaces as outlined bays (green free / red occupied), gates as a line with an arrow towards the "in" side.
Text uses OpenCV's Latin font, so labels stay ASCII (plates are Latin anyway).
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import cv2
import numpy as np

from engine.types import NA_PLATE, Point, Track, Zone

# BGR
YELLOW = (0, 210, 255)
GREEN = (80, 200, 60)
RED = (60, 60, 230)
ORANGE = (0, 140, 255)
WHITE = (255, 255, 255)
GREY = (170, 170, 170)
DARK = (25, 25, 25)
CYAN = (230, 200, 40)

STATE_COLOURS = {"ok": GREEN, "free": GREEN, "occupied": RED, "counting": YELLOW, "warning": ORANGE,
                 "violation": RED, "billable": RED, "grace": YELLOW, "paused": GREY}


def _scale(img: np.ndarray) -> float:
    return max(0.5, min(img.shape[0], img.shape[1]) / 720.0)


def _pts(poly: Sequence[Point]) -> np.ndarray:
    return np.array([[int(round(x)), int(round(y))] for x, y in poly], np.int32)


def _edges(poly: Sequence[Point], closed: bool = True):
    n = len(poly)
    for i in range(n if closed else n - 1):
        yield poly[i], poly[(i + 1) % n]


def dashed_line(img, a: Point, b: Point, colour, thick: int, dash: float, gap: float) -> None:
    L = math.dist(a, b)
    if L < 1:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    t = 0.0
    while t < L:
        e = min(L, t + dash)
        p = (int(a[0] + ux * t), int(a[1] + uy * t))
        q = (int(a[0] + ux * e), int(a[1] + uy * e))
        cv2.line(img, p, q, colour, thick, cv2.LINE_AA)
        t = e + gap


def zigzag_line(img, a: Point, b: Point, colour, thick: int, step: float, amp: float) -> None:
    L = math.dist(a, b)
    if L < 1:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    nx, ny = -uy, ux
    n = max(2, int(L / step))
    pts = []
    for i in range(n + 1):
        t = L * i / n
        off = 0 if i in (0, n) else (amp if i % 2 else -amp)
        pts.append((int(a[0] + ux * t + nx * off), int(a[1] + uy * t + ny * off)))
    cv2.polylines(img, [np.array(pts, np.int32)], False, colour, thick, cv2.LINE_AA)


def _fill(img, poly, colour, alpha: float) -> None:
    if len(poly) < 3 or alpha <= 0:
        return
    x, y, w, h = cv2.boundingRect(_pts(poly))
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    over = roi.copy()
    cv2.fillPoly(over, [_pts(poly) - np.array([x0, y0])], colour, cv2.LINE_AA)
    cv2.addWeighted(over, alpha, roi, 1 - alpha, 0, dst=roi)


def text(img, s: str, org: tuple[int, int], colour=WHITE, scale: float = 0.5, bg=DARK, thick: int = 1) -> None:
    s = s.encode("ascii", "replace").decode()
    (tw, th), base = cv2.getTextSize(s, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    x, y = org
    H, W = img.shape[:2]
    x = max(0, min(W - tw - 4, x))
    y = max(th + 4, min(H - 2, y))
    if bg is not None:
        cv2.rectangle(img, (x, y - th - 4), (x + tw + 4, y + base), bg, -1)
    cv2.putText(img, s, (x + 2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, scale, colour, thick, cv2.LINE_AA)


def draw_zone(img: np.ndarray, z: Zone, state: str | None = None) -> None:
    k = _scale(img)
    th = max(2, int(round(3 * k)))
    poly = z.polygon
    if z.kind == "gate":
        if len(poly) < 2:
            return
        a, b = poly[0], poly[1]
        cv2.line(img, _pts([a])[0].tolist(), _pts([b])[0].tolist(), CYAN, th, cv2.LINE_AA)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        L = max(1.0, math.dist(a, b))
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        # "left" of a→b in image coordinates (y down) is (uy, -ux)
        lx, ly = uy, -ux
        if z.params.get("in_side", "left") == "right":
            lx, ly = -lx, -ly
        alen = 40 * k
        tip = (int(mid[0] + lx * alen), int(mid[1] + ly * alen))
        cv2.arrowedLine(img, (int(mid[0]), int(mid[1])), tip, CYAN, th, cv2.LINE_AA, tipLength=0.35)
        d = z.params.get("direction", "both")
        text(img, f"{z.label} [{d}]", (int(mid[0]) + 6, int(mid[1]) - 6), CYAN, 0.45 * k)
        return
    if len(poly) < 3:
        return
    if z.kind == "space":
        col = STATE_COLOURS.get(state or "free", GREEN)
        _fill(img, poly, col, 0.18)
        cv2.polylines(img, [_pts(poly)], True, col, th, cv2.LINE_AA)
        cx = int(sum(p[0] for p in poly) / len(poly))
        cy = int(sum(p[1] for p in poly) / len(poly))
        tag = z.params.get("tag", "regular")
        text(img, z.label + ("" if tag == "regular" else f" {tag}"), (cx - 10, cy), WHITE, 0.45 * k)
        return
    if z.kind == "boundary":
        for a, b in _edges(poly):
            dashed_line(img, a, b, WHITE, max(1, th - 1), 10 * k, 8 * k)
        return
    # yellow markings
    col = STATE_COLOURS.get(state, YELLOW) if state else YELLOW
    _fill(img, poly, col, 0.14)
    if z.kind == "yellow_1_4":
        cv2.polylines(img, [_pts(poly)], True, col, th + 1, cv2.LINE_AA)
    elif z.kind == "yellow_1_10":
        for a, b in _edges(poly):
            dashed_line(img, a, b, col, th + 1, 22 * k, 14 * k)
    elif z.kind == "yellow_1_17":
        for a, b in _edges(poly):
            zigzag_line(img, a, b, col, th, 16 * k, 7 * k)
    x1 = int(min(p[0] for p in poly))
    y1 = int(min(p[1] for p in poly))
    short = {"yellow_1_4": "1.4", "yellow_1_10": "1.10", "yellow_1_17": "1.17"}.get(z.kind, z.kind)
    text(img, f"{short} {z.label}".strip(), (x1, y1 - 4), DARK, 0.45 * k, bg=YELLOW)


def describe(t: Track) -> str:
    parts = [t.cls.value]
    if t.attrs is not None:
        if t.attrs.body.value != "unknown":
            parts.append(t.attrs.body.value)
        if t.attrs.colour.value != "unknown":
            parts.append(t.attrs.colour.value)
    return " . ".join(parts)


def draw_track(img: np.ndarray, t: Track, extra: str | None = None, state: str | None = None) -> None:
    k = _scale(img)
    th = max(1, int(round(2 * k)))
    if state:
        col = STATE_COLOURS.get(state, GREEN)
    else:
        col = ORANGE if t.stationary_since is not None else GREEN
    x1, y1, x2, y2 = (int(round(v)) for v in t.bbox)
    cv2.rectangle(img, (x1, y1), (x2, y2), col, th, cv2.LINE_AA)
    plate = t.plate.text if t.plate is not None else NA_PLATE
    head = f"#{t.track_id % 100000} {plate}"
    text(img, head, (x1, y1 - 2), DARK, 0.5 * k, bg=col)
    lines = [describe(t)]
    if extra:
        lines.append(extra)
    for i, s in enumerate(lines):
        text(img, s, (x1, y2 + int((16 + 16 * i) * k)), WHITE, 0.42 * k)


def draw_overlay(image: np.ndarray, zones: Iterable[Zone] = (), tracks: Iterable[Track] = (),
                 track_labels: dict[int, str] | None = None, zone_states: dict[int, str] | None = None,
                 track_states: dict[int, str] | None = None, roi=None, header: str | None = None,
                 copy: bool = True) -> np.ndarray:
    img = image.copy() if copy else image
    zs = zone_states or {}
    for z in zones:
        draw_zone(img, z, zs.get(z.id))
    if roi is not None:
        x1, y1, x2, y2 = (int(v) for v in roi)
        for a, b in _edges([(x1, y1), (x2, y1), (x2, y2), (x1, y2)]):
            dashed_line(img, a, b, GREY, 1, 6, 6)
    tl = track_labels or {}
    ts = track_states or {}
    for t in tracks:
        draw_track(img, t, tl.get(t.track_id), ts.get(t.track_id))
    if header:
        text(img, header, (8, 22), WHITE, 0.55 * _scale(img))
    return img
