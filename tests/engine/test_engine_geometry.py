import numpy as np
import pytest

from engine import geometry as g

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]
# concave "L"
ELL = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]


def test_point_in_polygon_basic():
    assert g.point_in_polygon((5, 5), SQUARE)
    assert not g.point_in_polygon((15, 5), SQUARE)
    assert g.point_in_polygon((10, 5), SQUARE)  # on edge counts as inside
    assert g.point_in_polygon((2, 8), ELL)
    assert not g.point_in_polygon((8, 8), ELL)  # in the notch
    assert not g.point_in_polygon((1, 1), [(0, 0), (1, 1)])


def test_area_and_overlap():
    assert g.polygon_area(SQUARE) == 100
    assert g.polygon_area(ELL) == pytest.approx(10 * 4 + 4 * 6)
    assert g.box_polygon_overlap((0, 0, 10, 10), SQUARE) == pytest.approx(1.0)
    assert g.box_polygon_overlap((5, 0, 15, 10), SQUARE) == pytest.approx(0.5)
    assert g.box_polygon_overlap((20, 20, 30, 30), SQUARE) == 0.0
    # concave subject polygon clipped by the box
    assert g.box_polygon_overlap((4, 4, 10, 10), ELL) == pytest.approx(0.0, abs=1e-9)
    assert g.box_polygon_overlap((0, 0, 10, 10), ELL) == pytest.approx(0.64)
    assert g.polygon_box_coverage((0, 0, 5, 10), SQUARE) == pytest.approx(0.5)


def test_side_and_crossing():
    a, b = (0, 0), (10, 0)          # gate pointing right (east)
    assert g.side_of_line((5, -5), a, b) > 0    # above on screen = left of a→b
    assert g.side_of_line((5, 5), a, b) < 0
    assert g.crossing_direction((5, 5), (5, -5), a, b) == "to_left"
    assert g.crossing_direction((5, -5), (5, 5), a, b) == "to_right"
    assert g.crossing_direction((5, 5), (6, 6), a, b) is None
    assert g.crossing_direction((15, 5), (15, -5), a, b) is None  # passes beside the segment
    assert g.gate_crossing((5, 5), (5, -5), [a, b], in_side="left") == "in"
    assert g.gate_crossing((5, 5), (5, -5), [a, b], in_side="right") == "out"
    assert g.segments_intersect((0, 0), (10, 10), (0, 10), (10, 0))
    assert not g.segments_intersect((0, 0), (1, 1), (5, 5), (6, 7))


def test_bbox_union():
    assert g.bbox_union([SQUARE, [(20, 20), (30, 25)]]) == (0, 0, 30, 25)
    assert g.bbox_union([SQUARE], pad=5, clamp=(12, 12)) == (0, 0, 12, 12)
    assert g.bbox_union([]) is None


def test_homography_roundtrip():
    src = [(0, 0), (100, 0), (100, 100), (0, 100)]
    dst = [(10, 20), (210, 30), (200, 220), (5, 200)]
    h = g.homography_from_points(src, dst)
    out = g.apply_homography(h, src)
    assert np.allclose(out, dst, atol=1e-6)
    moved = g.realign_polygons([SQUARE], src, dst)[0]
    assert len(moved) == 4
    # pure translation
    h2 = g.homography_from_points(src, [(x + 7, y - 3) for x, y in src])
    assert np.allclose(g.apply_homography(h2, [(50, 50)]), [(57, 47)])
    with pytest.raises(ValueError):
        g.homography_from_points(src[:3], dst[:3])


def test_iou():
    assert g.bbox_iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1)
    assert g.bbox_iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50 / 150)
