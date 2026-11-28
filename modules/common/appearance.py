"""Plate-free identity hints: do two sightings look like the same vehicle?

`VehicleAttrs` (engine/attributes.py) gives class, body type and colour once per track. Colour and
body are noisy (light, glare, a zero-shot classifier), so they are used only to *disprove* identity:
two sightings differ when both are known and fall in different groups. Unknown never differs.
"""
from __future__ import annotations

from engine.types import BodyType, Colour, VehicleAttrs

Sig = tuple[str, str, str]      # (cls, body, colour) as plain strings

# colours that can be mistaken for each other under lighting / reflections
_COLOUR_FAMILIES = (
    frozenset({"white", "silver", "grey", "beige"}),
    frozenset({"black", "grey", "brown"}),
    frozenset({"red", "orange", "brown"}),
    frozenset({"yellow", "orange", "beige"}),
    frozenset({"blue"}),
    frozenset({"green"}),
)
_BODY_GROUPS = (
    frozenset({"sedan", "hatchback"}),
    frozenset({"suv", "crossover"}),
    frozenset({"minivan", "van"}),
    frozenset({"pickup"}),
)
CATEGORIES = ("taxi", "route", "municipal", "emergency", "subscriber", "resident", "disabled", "staff")


def _v(x) -> str:
    return str(getattr(x, "value", x))


def signature(attrs: VehicleAttrs | None, cls=None) -> Sig | None:
    if attrs is None:
        return None
    return (_v(cls if cls is not None else attrs.cls), _v(attrs.body), _v(attrs.colour))


def colours_differ(a: str, b: str) -> bool:
    if a == b or "unknown" in (a, b):
        return False
    return not any(a in f and b in f for f in _COLOUR_FAMILIES)


def bodies_differ(a: str, b: str) -> bool:
    if a == b or "unknown" in (a, b):
        return False
    return not any(a in g and b in g for g in _BODY_GROUPS)


def differs(a: Sig | None, b: Sig | None) -> bool:
    """True only when both signatures are known and clearly describe different vehicles."""
    if a is None or b is None:
        return False
    if a[0] != b[0] and ({a[0], b[0]} & {"bus", "motorcycle"}):   # car/truck flicker is detector noise
        return True
    return colours_differ(a[2], b[2]) or bodies_differ(a[1], b[1])


def is_known(sig: Sig | None) -> bool:
    return sig is not None and (sig[1] != "unknown" or sig[2] != "unknown")


def signature_of(cls: str, body: str, colour: str) -> Sig | None:
    """Signature from stored strings (a session row); None when nothing is known."""
    sig = (cls or "car", body or "unknown", colour or "unknown")
    return sig if is_known(sig) else None
