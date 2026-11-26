"""Kazakhstan plate helpers: normalisation, format check, fuzzy matching."""
from __future__ import annotations

import re

from rapidfuzz.distance import Levenshtein

from engine.types import NA_PLATE

# Cyrillic letters that look like Latin ones on a plate.
_CYR = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "Х": "X", "У": "Y",
})
_MODERN = re.compile(r"^\d{3}[A-Z]{2,3}(0[1-9]|1\d|20)$")   # 123ABC02 / 123AB02
_OLD = re.compile(r"^[A-Z]\d{3}[A-Z]{2,3}$")                 # A123BCD


def normalize(raw: str | None) -> str:
    if not raw:
        return NA_PLATE
    s = re.sub(r"[\s\-_.]", "", raw.strip().upper()).translate(_CYR)
    return s or NA_PLATE


def is_valid(plate: str) -> bool:
    return bool(_MODERN.match(plate) or _OLD.match(plate))


def is_known(plate: str | None) -> bool:
    return bool(plate) and plate != NA_PLATE


def fuzzy_equal(a: str | None, b: str | None, max_dist: int = 1) -> bool:
    if not is_known(a) or not is_known(b):
        return False
    return Levenshtein.distance(a, b, score_cutoff=max_dist) <= max_dist
