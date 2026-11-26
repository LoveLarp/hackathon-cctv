"""Kazakhstan yellow-marking rules (docs/rules-kz.md) as pure functions."""
from __future__ import annotations

from engine.types import VehicleClass, Zone

YELLOW_KINDS = ("yellow_1_4", "yellow_1_10", "yellow_1_17")

DEFAULT_LIMITS = {"yellow_1_4": 60, "yellow_1_10": 300, "yellow_1_17": 30}
LIMIT_SETTING = {"yellow_1_4": "yl.grace_1_4", "yellow_1_10": "yl.limit_1_10", "yellow_1_17": "yl.grace_1_17"}

EXEMPT_EVERYWHERE = frozenset({"emergency", "municipal"})
EXEMPT_ON_1_17 = frozenset({"taxi", "route"}) | EXEMPT_EVERYWHERE

JITTER_S = 3.0          # moving or leaving the zone for at most this long does not reset a timer
CONGESTION_MIN = 3      # at least this many stationary cars before congestion can pause timers
REPEAT_WINDOW_S = 365 * 86400


def limit_for(zone: Zone, get_setting) -> float:
    """Seconds a car may stand in the zone. A zone's own params.grace_s wins over settings."""
    own = (zone.params or {}).get("grace_s")
    if own is not None:
        try:
            return float(own)
        except (TypeError, ValueError):
            pass
    return float(get_setting(LIMIT_SETTING[zone.kind], DEFAULT_LIMITS[zone.kind]))


def is_exempt(zone_kind: str, cls: VehicleClass | str, plate_category: str | None) -> bool:
    cat = (plate_category or "").lower()
    if cat in EXEMPT_EVERYWHERE:
        return True
    if zone_kind == "yellow_1_17":
        if str(getattr(cls, "value", cls)) == VehicleClass.bus.value:
            return True
        return cat in EXEMPT_ON_1_17
    return False


def is_congested(n_in_zone: int, n_stationary: int, pct: float) -> bool:
    if n_stationary < CONGESTION_MIN or n_in_zone <= 0:
        return False
    return n_stationary * 100.0 >= pct * n_in_zone


def fine_for(repeat: bool, mrp_kzt: int) -> tuple[int, int]:
    mrp = 10 if repeat else 5
    return mrp, mrp * int(mrp_kzt)
