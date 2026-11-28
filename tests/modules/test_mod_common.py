"""Shared helpers and protocol conformance."""
from __future__ import annotations

import pytest

from modules.base import Module
from modules.common.geometry import bottom_half_overlap, point_in_polygon, segments_intersect
from modules.common import appearance as ap
from modules.common.runtime import Settings, fmt_dt, fmt_duration, fmt_kzt
from modules.parking import create_module as parking


@pytest.mark.parametrize("factory,name,kinds", [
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


def test_appearance_only_disproves_identity():
    white_sedan = ("car", "sedan", "white")
    assert not ap.differs(white_sedan, ("car", "sedan", "white"))
    assert not ap.differs(white_sedan, ("car", "sedan", "silver"))       # lighting: same family
    assert not ap.differs(white_sedan, ("truck", "sedan", "white"))      # car/truck flicker is noise
    assert not ap.differs(white_sedan, ("car", "unknown", "unknown"))    # unknown never differs
    assert not ap.differs(white_sedan, None) and not ap.differs(None, None)
    assert ap.differs(white_sedan, ("car", "sedan", "red"))
    assert ap.differs(white_sedan, ("car", "pickup", "white"))
    assert ap.differs(white_sedan, ("bus", "unknown", "white"))
    assert not ap.differs(("car", "suv", "black"), ("car", "crossover", "grey"))


def test_formatting_in_almaty():
    assert fmt_dt(1_764_150_000) == "26.11.2025 14:40:00"
    assert fmt_duration(301) == "5:01" and fmt_duration(3725) == "1:02:05"
    assert fmt_kzt(21625) == "21 625 ₸"


def test_settings_dotted_and_nested():
    class S:
        def setting(self, key, default=None):
            return {"pk": {"free_s": 45}, "mrp_kzt": 4325}.get(key, default)

    st = Settings(S())
    assert st.get("pk.free_s", 60) == 45
    assert st.get("pk.occupy_s", 10) == 10
    assert st.get("mrp_kzt") == 4325
