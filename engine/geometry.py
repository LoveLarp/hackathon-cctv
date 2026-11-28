"""Pure geometry helpers used by the engine and the modules. Coordinates are native-frame pixels."""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

from engine.types import Point, Polygon

BBox = tuple[float, float, float, float]


def point_in_polygon(pt: Point, poly: Sequence[Point]) -> bool:
    """Even-odd ray cast. Points exactly on an edge count as inside."""
    n = len(poly)
    if n < 3:
        return False
    x, y = pt
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        # on-edge check (collinear and within the segment's extent)
        if _on_segment((xi, yi), (xj, yj), (x, y)):
            return True
        if (yi > y) != (yj > y):
            x_cross = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def _on_segment(a: Point, b: Point, p: Point, eps: float = 1e-9) -> bool:
    cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    if abs(cross) > eps * max(1.0, abs(b[0] - a[0]) + abs(b[1] - a[1])):
        return False
    return (min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
            and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps)


def polygon_area(poly: Sequence[Point]) -> float:
    """Absolute shoelace area."""
    if len(poly) < 3:
        return 0.0
    s = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _clip_polygon(subject: list[Point], clip: list[Point]) -> list[Point]:
    """Sutherland-Hodgman: clip `subject` by convex `clip` (any winding)."""
    if len(clip) < 3 or len(subject) < 3:
        return []
    # make clip counter-clockwise
    signed = sum(clip[i][0] * clip[(i + 1) % len(clip)][1] - clip[(i + 1) % len(clip)][0] * clip[i][1]
                 for i in range(len(clip)))
    if signed < 0:
        clip = clip[::-1]

    def inside(p: Point, a: Point, b: Point) -> bool:
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0

    def intersect(p: Point, q: Point, a: Point, b: Point) -> Point:
        x1, y1 = p; x2, y2 = q; x3, y3 = a; x4, y4 = b
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if den == 0:
            return q
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))

    out = list(subject)
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        inp = out
        out = []
        if not inp:
            break
        s = inp[-1]
        for e in inp:
            if inside(e, a, b):
                if not inside(s, a, b):
                    out.append(intersect(s, e, a, b))
                out.append(e)
            elif inside(s, a, b):
                out.append(intersect(s, e, a, b))
            s = e
    return out


def bbox_polygon(b: BBox) -> list[Point]:
    x1, y1, x2, y2 = b
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def box_polygon_overlap(b: BBox, poly: Sequence[Point]) -> float:
    """Fraction of the box area that lies inside the polygon (0..1).

    The box is convex, so the polygon (possibly concave) is clipped by the box exactly.
    """
    x1, y1, x2, y2 = b
    area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if area <= 0 or len(poly) < 3:
        return 0.0
    inter = _clip_polygon(list(poly), bbox_polygon(b))
    return min(1.0, polygon_area(inter) / area)


def polygon_box_coverage(b: BBox, poly: Sequence[Point]) -> float:
    """Fraction of the polygon area covered by the box (0..1). Useful for small parking spaces."""
    pa = polygon_area(poly)
    if pa <= 0:
        return 0.0
    inter = _clip_polygon(list(poly), bbox_polygon(b))
    return min(1.0, polygon_area(inter) / pa)


def side_of_line(p: Point, a: Point, b: Point) -> float:
    """>0 if p is left of a→b (in image coords, y down, 'left' as seen walking from a to b), <0 right, 0 on."""
    # image y axis points down, so flip the sign of the usual cross product to keep "left" intuitive
    return -((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]))


def segments_intersect(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)

    o1, o2 = orient(p1, p2, q1), orient(p1, p2, q2)
    o3, o4 = orient(q1, q2, p1), orient(q1, q2, p2)
    if o1 != o2 and o3 != o4:
        return True
    return ((o1 == 0 and _on_segment(p1, p2, q1)) or (o2 == 0 and _on_segment(p1, p2, q2))
            or (o3 == 0 and _on_segment(q1, q2, p1)) or (o4 == 0 and _on_segment(q1, q2, p2)))


def crossing_direction(prev: Point, cur: Point, a: Point, b: Point) -> str | None:
    """If the move prev→cur crosses the gate segment a-b, return the side it moved to.

    Returns "to_left" or "to_right" (side relative to a→b as defined by `side_of_line`), or None.
    A point that merely touches the line is not a crossing; a strict sign change is required.
    """
    s0, s1 = side_of_line(prev, a, b), side_of_line(cur, a, b)
    if s0 == 0 or s1 == 0 or (s0 > 0) == (s1 > 0):
        return None
    if not segments_intersect(prev, cur, a, b):
        return None
    return "to_left" if s1 > 0 else "to_right"


def gate_crossing(prev: Point, cur: Point, gate: Sequence[Point], in_side: str = "left") -> str | None:
    """Map a crossing of a 2-point gate to "in" / "out" using the zone's `in_side` param."""
    if len(gate) != 2:
        return None
    d = crossing_direction(prev, cur, gate[0], gate[1])
    if d is None:
        return None
    entered = (d == "to_left") if in_side == "left" else (d == "to_right")
    return "in" if entered else "out"


def polygon_bbox(poly: Sequence[Point]) -> BBox:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs), min(ys), max(xs), max(ys))


def bbox_union(polys: Iterable[Sequence[Point]], pad: float = 0.0,
               clamp: tuple[int, int] | None = None) -> BBox | None:
    """Union of the bounding boxes of polygons (and 2-point gates). `clamp` = (width, height)."""
    boxes = [polygon_bbox(p) for p in polys if len(p) >= 2]
    if not boxes:
        return None
    x1 = min(b[0] for b in boxes) - pad
    y1 = min(b[1] for b in boxes) - pad
    x2 = max(b[2] for b in boxes) + pad
    y2 = max(b[3] for b in boxes) + pad
    if clamp is not None:
        w, h = clamp
        x1, y1 = max(0.0, x1), max(0.0, y1)
        x2, y2 = min(float(w), x2), min(float(h), y2)
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2)


def bbox_iou(a: BBox, b: BBox) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


# ---------------------------------------------------------------- homography

def homography_from_points(src: Sequence[Point], dst: Sequence[Point]) -> np.ndarray:
    """3x3 homography mapping 4 src points onto 4 dst points (direct linear transform)."""
    if len(src) != 4 or len(dst) != 4:
        raise ValueError("need exactly 4 point pairs")
    rows = []
    for (x, y), (u, v) in zip(src, dst):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    a = np.asarray(rows, dtype=np.float64)
    _, _, vt = np.linalg.svd(a)
    h = vt[-1].reshape(3, 3)
    if abs(h[2, 2]) < 1e-12:
        raise ValueError("degenerate point configuration")
    return h / h[2, 2]


def apply_homography(h: np.ndarray | Sequence[Sequence[float]], pts: Sequence[Point]) -> Polygon:
    m = np.asarray(h, dtype=np.float64)
    out: Polygon = []
    for x, y in pts:
        u, v, w = m @ np.array([x, y, 1.0])
        if abs(w) < 1e-12:
            raise ValueError("point maps to infinity")
        out.append((float(u / w), float(v / w)))
    return out


def realign_polygons(polys: Sequence[Sequence[Point]], src4: Sequence[Point], dst4: Sequence[Point]) -> list[Polygon]:
    """Re-align a camera's zones after it moved: 4 reference points in the old view → the new view."""
    h = homography_from_points(src4, dst4)
    return [apply_homography(h, p) for p in polys]


def scale_polygon(poly: Sequence[Point], sx: float, sy: float) -> Polygon:
    return [(x * sx, y * sy) for x, y in poly]


def in_boundary(pt: Point, polys: Sequence[Sequence[Point]], tol: float = 0.0) -> bool:
    """Is `pt` inside any of the polygons, or within `tol` pixels of one's edge?"""
    for poly in polys:
        if len(poly) < 3:
            continue
        if point_in_polygon(pt, poly):
            return True
        if tol > 0:
            import cv2
            if cv2.pointPolygonTest(np.asarray(poly, dtype=np.float32), (float(pt[0]), float(pt[1])), True) >= -tol:
                return True
    return False
