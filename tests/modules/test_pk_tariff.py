"""Tariff engine: pure function tests at every boundary."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from modules.parking import tariff as T

ALM = ZoneInfo("Asia/Almaty")


def at(d, h, m=0, s=0, month=11, year=2026):
    return datetime(year, month, d, h, m, s, tzinfo=ALM).timestamp()


def tf(**over):
    return {**T.DEFAULT_TARIFF, **over}


# ---------------------------------------------------------------- grace

@pytest.mark.parametrize("charge_from", ["arrival", "after_grace"])
def test_14_59_is_free(charge_from):
    assert T.amount(tf(charge_from=charge_from), at(26, 10), at(26, 10, 14, 59)) == 0


def test_15_01_billed_from_arrival():
    # 16 started minutes × 200/60 = 53.33 → 54
    assert T.amount(tf(charge_from="arrival"), at(26, 10), at(26, 10, 15, 1)) == 54


def test_15_01_billed_after_grace():
    # only the minute after 10:15 is billed: 200/60 = 3.33 → 4
    assert T.amount(tf(charge_from="after_grace"), at(26, 10), at(26, 10, 15, 1)) == 4


def test_exactly_grace_is_billable():
    assert T.amount(tf(), at(26, 10), at(26, 10, 15)) == 50
    assert T.amount(tf(charge_from="after_grace"), at(26, 10), at(26, 10, 15)) == 0


def test_state_grace_then_billable():
    t = tf()
    assert T.state(t, at(26, 10), at(26, 10, 14, 59), closed=False) == "grace"
    assert T.state(t, at(26, 10), at(26, 10, 15, 1), closed=False) == "billable"
    assert T.state(t, at(26, 10), at(26, 10, 5), closed=True) == "closed"


def test_zero_grace():
    assert T.amount(tf(grace_min=0), at(26, 10), at(26, 10, 0, 1)) == 4


# ---------------------------------------------------------------- units

def test_hour_is_pro_rata_per_minute():
    assert T.amount(tf(unit="hour"), at(26, 10), at(26, 11, 1)) == 204     # 61 × 200/60 = 203.33
    assert T.amount(tf(unit="hour"), at(26, 10), at(26, 11)) == 200
    assert T.amount(tf(unit="hour"), at(26, 10), at(26, 11, 0, 1)) == 204  # a started minute counts


def test_started_hour_rounds_up():
    assert T.amount(tf(unit="started_hour"), at(26, 10), at(26, 11, 1)) == 400
    assert T.amount(tf(unit="started_hour"), at(26, 10), at(26, 11)) == 200
    assert T.amount(tf(unit="started_hour"), at(26, 10), at(26, 10, 20)) == 200


# ---------------------------------------------------------------- day / night

def test_crossing_22_00_day_to_night():
    # 21:30–22:30: 30 min day (100) + 30 min night (50)
    assert T.amount(tf(), at(26, 21, 30), at(26, 22, 30)) == 150


def test_started_hour_uses_rate_at_hour_start():
    # hours start 21:30 (day 200) and 22:30 (night 100)
    assert T.amount(tf(unit="started_hour"), at(26, 21, 30), at(26, 22, 31)) == 300


def test_crossing_midnight_stays_night():
    # 23:00–01:00 all night: 2 × 100, split over two calendar days
    assert T.amount(tf(), at(26, 23), at(27, 1)) == 200
    per_day = T.daily_charges(tf(), at(26, 23), at(27, 1))
    assert {k: int(v) for k, v in per_day.items()} == {"2026-11-26": 100, "2026-11-27": 100}


def test_crossing_07_00_night_to_day():
    assert T.amount(tf(), at(27, 6, 30), at(27, 7, 30)) == 150


def test_night_boundaries_inclusive_exclusive():
    t = tf()
    assert T.is_night(at(26, 22), t) is True
    assert T.is_night(at(26, 21, 59, 59), t) is False
    assert T.is_night(at(27, 0), t) is True
    assert T.is_night(at(27, 6, 59), t) is True
    assert T.is_night(at(27, 7), t) is False


def test_night_window_inside_one_day():
    t = tf(night_from="01:00", night_to="05:00")
    assert T.is_night(at(26, 3), t) and not T.is_night(at(26, 23), t)
    assert T.amount(t, at(26, 0), at(26, 2)) == 300       # 00–01 day 200 + 01–02 night 100


def test_almaty_not_utc():
    # 22:00 Almaty = 17:00 UTC; an interval 17:00–18:00 UTC is fully night in Almaty
    utc = ZoneInfo("UTC")
    a = datetime(2026, 11, 26, 17, tzinfo=utc).timestamp()
    assert T.amount(tf(), a, a + 3600) == 100


# ---------------------------------------------------------------- daily cap

def test_daily_cap_over_two_days():
    # day 1 08:00–24:00 = 2800 + 200 → cap 2000; day 2 00:00–20:00 = 700 + 2600 → cap 2000
    assert T.amount(tf(), at(26, 8), at(27, 20)) == 4000
    assert T.amount(tf(daily_cap=0), at(26, 8), at(27, 20)) == 3000 + 3300


def test_cap_is_per_calendar_day_not_per_24h():
    # day 1 21–24 = 200 + 200 = 400; day 2 00–09 = 700 + 400 = 1100; cap 1000 binds only day 2
    assert T.amount(tf(daily_cap=1000), at(26, 21), at(27, 9)) == 1400


# ---------------------------------------------------------------- categories

def test_subscriber_free_resident_half():
    t = tf()
    assert T.amount(t, at(26, 10), at(26, 12), "subscriber") == 0
    assert T.amount(t, at(26, 10), at(26, 12), "resident") == 200
    assert T.amount(t, at(26, 10), at(26, 12), "taxi") == 400        # not in rules → full price
    assert T.amount(t, at(26, 10), at(26, 12), None) == 400
    assert T.amount(t, at(26, 10), at(26, 11, 1), "resident") == 102  # 203.33 × 0.5 = 101.67 → 102


def test_multiplier_applies_after_cap():
    assert T.amount(tf(), at(26, 8), at(27, 20), "resident") == 2000


# ---------------------------------------------------------------- validation

def test_validate():
    assert T.validate({"day_rate": 300})["day_rate"] == 300
    for bad in ({"unit": "day"}, {"charge_from": "x"}, {"night_from": "25:00"}, {"day_rate": -1},
                {"category_rules": {"resident": -0.5}}):
        with pytest.raises(ValueError):
            T.validate(bad)


def test_long_stay_is_fast():
    # 30 days at minute resolution must not iterate minute by minute
    import time
    t0 = time.perf_counter()
    assert T.amount(tf(), at(1, 0), at(30, 23, 59)) > 0
    assert time.perf_counter() - t0 < 0.5
