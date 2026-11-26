"""Server-side translations from api/i18n/{kk,ru,en}.json (same enum keys as the console)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LANGS = ("kk", "ru", "en")
_DIR = Path(__file__).parent / "i18n"


@lru_cache(maxsize=None)
def _table(lang: str) -> dict:
    p = _DIR / f"{lang}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def lang_or_default(lang: str | None, default: str = "kk") -> str:
    return lang if lang in LANGS else (default if default in LANGS else "kk")


def t(lang: str, key: str, default: str | None = None) -> str:
    node = _table(lang_or_default(lang))
    for part in key.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            if lang != "en":
                return t("en", key, default)
            return default if default is not None else key
    return node if isinstance(node, str) else (default if default is not None else key)


def translator(lang: str):
    return lambda key, default=None: t(lang, key, default)
