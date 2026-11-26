"""Rule matching and per-rule hysteresis for threshold alerts."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Rule:
    id: int
    event_type: str
    channel_ids: list[int]
    camera_ids: list[int] | None = None
    module: str | None = None
    params: dict = field(default_factory=dict)
    enabled: bool = True


def matches(rule: Rule, event: dict) -> bool:
    """`event` is the flattened Event JSON (type, camera_id, module, data, ...)."""
    if not rule.enabled or rule.event_type != event.get("type"):
        return False
    if rule.camera_ids and event.get("camera_id") not in rule.camera_ids:
        return False
    if rule.module and event.get("module") not in (rule.module, "core"):
        return False
    th = rule.params.get("threshold_pct")
    if th is not None:
        pct = (event.get("data") or {}).get("occupancy_pct")
        if pct is not None and float(pct) < float(th):
            return False
    return True


class ThresholdLatch:
    """Fires once when a value rises to the threshold, re-arms after it drops `gap` below it."""

    def __init__(self, gap: float = 5.0):
        self.gap = gap
        self._fired: set[tuple] = set()

    def update(self, key: tuple, value: float, threshold: float) -> bool:
        if value >= threshold:
            if key in self._fired:
                return False
            self._fired.add(key)
            return True
        if value < threshold - self.gap:
            self._fired.discard(key)
        return False
