"""Shared helpers and protocol conformance."""
from __future__ import annotations

import pytest

from modules.base import Module
from modules.common.geometry import bottom_half_overlap, point_in_polygon, segments_intersect
from modules.common.plates import fuzzy_equal, is_valid, normalize
from modules.common.runtime import Settings, fmt_dt, fmt_duration, fmt_kzt
from modules.parking import create_module as parking
from modules.yellow_line import create_module as yellow_line


@pytest.mark.parametrize("factory,name,kinds", [
    (yellow_line, "yellow_line", {"yellow_1_4", "yellow_1_10", "yellow_1_17"}),
    (parking, "parking", {"space", "gate"}),
])
def test_modules_follow_protocol(factory, name, kinds):
    m = factory()
    assert isinstance(m, Module)
    assert m.name == name and set(m.zone_kinds) == kinds


def test_point_in_concave_polygon():
    poly = [(0, 0), (10, 0), (10, 10), (5, 4), (0, 10)]     # notch at the top centre
    assert point_in_polygon((2, 2), poly)
    assert not point_in_polygon((5, 8), poly)
    assert not point_in_polygon((11, 5), poly)


def test_bottom_half_overlap():
    sq = [(0, 0), (100, 0), (100, 100), (0, 100)]
    assert bottom_half_overlap((0, 0, 100, 100), sq) == pytest.approx(1.0)
    assert bottom_half_overlap((50, 0, 150, 100), sq) == pytest.approx(0.5)
    assert bottom_half_overlap((0, 80, 100, 180), sq) == 0.0     # bottom half (130..180) outside
    assert bottom_half_overlap((200, 0, 300, 100), sq) == 0.0


def test_segments_intersect():
    assert segments_intersect((5, 0), (5, 10), (0, 5), (10, 5))
    assert not segments_intersect((15, 0), (15, 10), (0, 5), (10, 5))


def test_plates():
    assert normalize(" 123 авс-02 ") == "123ABC02"
    assert normalize("") == "NA" and normalize(None) == "NA"
    assert is_valid("123ABC02") and is_valid("123AB02") and is_valid("A123BCD")
    assert not is_valid("123ABC21") and not is_valid("NA")
    assert fuzzy_equal("123ABC02", "123A8C02") and not fuzzy_equal("123ABC02", "123A8D02")
    assert not fuzzy_equal("NA", "NA")


def test_formatting_in_almaty():
    assert fmt_dt(1_764_150_000) == "26.11.2025 14:40:00"
    assert fmt_duration(301) == "5:01" and fmt_duration(3725) == "1:02:05"
    assert fmt_kzt(21625) == "21 625 ₸"


def test_settings_dotted_and_nested():
    class S:
        def setting(self, key, default=None):
            return {"yl": {"grace_1_4": 45}, "mrp_kzt": 4325}.get(key, default)

    st = Settings(S())
    assert st.get("yl.grace_1_4", 60) == 45
    assert st.get("yl.limit_1_10", 300) == 300
    assert st.get("mrp_kzt") == 4325
