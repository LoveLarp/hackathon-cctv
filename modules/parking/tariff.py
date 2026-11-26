"""Parking tariff engine: pure functions, no I/O.

Billing model
- total = end − entry. If total < grace, the stay is free.
- Billing starts at entry (charge_from="arrival") or at entry + grace ("after_grace").
- unit="hour": every started minute costs rate/60 (pro-rata), the rate being the one in force
  when that minute starts. unit="started_hour": every started hour costs the full rate in force
  when that hour starts.
- Each charge belongs to the Almaty calendar day in which its minute/hour starts; daily_cap
  (0 = none) limits each day's sum.
- The category multiplier (subscriber 0 = free, resident 0.5, …) applies last, and the result
  is rounded up to whole tenge.
"""
from __future__ import annotations

import math
from datetime import datetime, time as dtime, timedelta
from fractions import Fraction
from zoneinfo import ZoneInfo

DEFAULT_TARIFF: dict = {
    "grace_min": 15, "charge_from": "arrival", "unit": "hour",
    "day_rate": 200, "night_rate": 100, "night_from": "22:00", "night_to": "07:00",
    "daily_cap": 2000,
    "category_rules": {"subscriber": 0, "resident": 0.5, "disabled": 0, "staff": 0},
    "tz": "Asia/Almaty",
}


def _hm(s: str) -> int:
    h, _, m = str(s).partition(":")
    return int(h) * 60 + int(m or 0)


def is_night(ts: float, tariff: dict) -> bool:
    tz = ZoneInfo(tariff.get("tz") or "Asia/Almaty")
    lt = datetime.fromtimestamp(ts, tz)
    m = lt.hour * 60 + lt.minute + lt.second / 60
    a, b = _hm(tariff["night_from"]), _hm(tariff["night_to"])
    if a == b:
        return False
    if a < b:
        return a <= m < b
    return m >= a or m < b          # window crosses midnight, e.g. 22:00 → 07:00


def multiplier(tariff: dict, category: str | None) -> Fraction:
    rules = tariff.get("category_rules") or {}
    if category and category in rules:
        return Fraction(str(rules[category]))
    return Fraction(1)


def _boundaries(start: float, end: float, tariff: dict) -> list[float]:
    """Every local midnight, night_from and night_to between start and end (exclusive)."""
    tz = ZoneInfo(tariff.get("tz") or "Asia/Almaty")
    d = datetime.fromtimestamp(start, tz).date() - timedelta(days=1)
    last = datetime.fromtimestamp(end, tz).date() + timedelta(days=1)
    marks = {0, _hm(tariff["night_from"]), _hm(tariff["night_to"])}
    out: list[float] = []
    while d <= last:
        for m in marks:
            ts = datetime.combine(d, dtime(m // 60, m % 60), tz).timestamp()
            if start < ts < end:
                out.append(ts)
        d += timedelta(days=1)
    return sorted(set(out))


def _steps_starting_in(origin: float, step: int, a: float, b: float) -> int:
    """How many steps origin + k*step (k ≥ 0) start inside [a, b)."""
    lo = max(0, math.ceil((a - origin) / step - 1e-9))
    hi = max(0, math.ceil((b - origin) / step - 1e-9))
    return max(0, hi - lo)


def daily_charges(tariff: dict, start: float, end: float) -> dict[str, Fraction]:
    """Uncapped, undiscounted charge per local calendar day for billing [start, end)."""
    if end <= start:
        return {}
    tz = ZoneInfo(tariff.get("tz") or "Asia/Almaty")
    step = 3600 if tariff.get("unit") == "started_hour" else 60
    # The last step may run past `end`; extend the window so its start is covered by a segment.
    n_steps = math.ceil((end - start) / step - 1e-9)
    stop = start + n_steps * step
    cuts = [start, *_boundaries(start, stop, tariff), stop]
    per_day: dict[str, Fraction] = {}
    for a, b in zip(cuts, cuts[1:]):
        n = _steps_starting_in(start, step, a, b)
        if n == 0:
            continue
        # Rate and day are those at the first step starting in [a, b); constant across the segment.
        first = start + math.ceil((a - start) / step - 1e-9) * step
        rate = Fraction(str(tariff["night_rate"] if is_night(first, tariff) else tariff["day_rate"]))
        day = datetime.fromtimestamp(first, tz).date().isoformat()
        per_day[day] = per_day.get(day, Fraction(0)) + rate * n * Fraction(step, 3600)
    return per_day


def amount(tariff: dict, entry_ts: float, end_ts: float, category: str | None = None) -> int:
    total = end_ts - entry_ts
    if total < tariff["grace_min"] * 60:
        return 0
    mult = multiplier(tariff, category)
    if mult == 0:
        return 0
    start = entry_ts if tariff.get("charge_from", "arrival") == "arrival" else entry_ts + tariff["grace_min"] * 60
    cap = Fraction(str(tariff.get("daily_cap") or 0))
    s = Fraction(0)
    for v in daily_charges(tariff, start, end_ts).values():
        s += min(v, cap) if cap > 0 else v
    return math.ceil(s * mult)


def state(tariff: dict, entry_ts: float, now_ts: float, closed: bool) -> str:
    if closed:
        return "closed"
    return "grace" if now_ts - entry_ts < tariff["grace_min"] * 60 else "billable"


def validate(t: dict) -> dict:
    """Merge with defaults and check values; raises ValueError."""
    out = {**DEFAULT_TARIFF, **{k: v for k, v in t.items() if v is not None}}
    if out["charge_from"] not in ("arrival", "after_grace"):
        raise ValueError("charge_from must be arrival or after_grace")
    if out["unit"] not in ("hour", "started_hour"):
        raise ValueError("unit must be hour or started_hour")
    for k in ("grace_min", "day_rate", "night_rate", "daily_cap"):
        if float(out[k]) < 0:
            raise ValueError(f"{k} must be ≥ 0")
    for k in ("night_from", "night_to"):
        h, _, m = str(out[k]).partition(":")
        if not (h.isdigit() and m.isdigit() and 0 <= int(h) < 24 and 0 <= int(m) < 60):
            raise ValueError(f"{k} must be HH:MM")
    ZoneInfo(out["tz"])
    rules = {}
    for k, v in (out.get("category_rules") or {}).items():
        if float(v) < 0:
            raise ValueError("category multipliers must be ≥ 0")
        rules[str(k)] = v
    out["category_rules"] = rules
    return out
