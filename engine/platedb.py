"""Kazakhstan plate normalisation and the plate-database import pipeline.

Pure functions plus a small in-memory index; the API layer owns persistence.

Formats handled:
  * 2012 standard, private:  123ABC02  (3 digits, 3 letters, region 01-20)
  * 2012 standard, legal:    123AB02   (3 digits, 2 letters, region)
  * 1993 standard:           A123BCD / A123BC (region letter, 3 digits, 2-3 letters)
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass, field
from typing import Iterable

NA = "NA"

# Cyrillic letters that look like Latin ones on a plate (Russian + Kazakh extras).
_LOOKALIKE = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "Ё": "E", "К": "K", "Қ": "K", "М": "M", "Н": "H", "Ң": "H",
    "О": "O", "Ө": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "Һ": "H", "У": "Y", "Ү": "Y",
    "Ұ": "Y", "І": "I", "З": "3",
})

MODERN_RE = re.compile(r"^(\d{3})([A-Z]{2,3})(0[1-9]|1\d|20)$")
OLD_RE = re.compile(r"^([A-Z])(\d{3})([A-Z]{2,3})$")

# OCR confusions, used only to repair a position that must be a digit or a letter.
_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6", "T": "7"}
_TO_LETTER = {v: k for k, v in {"O": "0", "I": "1", "Z": "2", "S": "5", "B": "8", "G": "6", "T": "7"}.items()}

CATEGORIES = ("taxi", "route", "municipal", "emergency", "subscriber", "resident", "disabled", "staff", "blacklist")
YL_EXEMPT = ("taxi", "route", "municipal", "emergency")
FIELDS = ("plate", "owner", "category", "valid_from", "valid_to", "note")


def clean(raw: str | None) -> str:
    """Upper-case, Cyrillic look-alikes to Latin, separators removed. No validation."""
    if raw is None:
        return ""
    s = str(raw).strip().upper().translate(_LOOKALIKE)
    return re.sub(r"[^0-9A-Z]", "", s)


def _repair(s: str, shape: str) -> str | None:
    """Force `s` into a shape like 'DDDLLLDD' using OCR confusion tables; None if impossible."""
    if len(s) != len(shape):
        return None
    out = []
    for ch, want in zip(s, shape):
        if want == "D":
            if ch.isdigit():
                out.append(ch)
            elif ch in _TO_DIGIT:
                out.append(_TO_DIGIT[ch])
            else:
                return None
        else:
            if ch.isalpha():
                out.append(ch)
            elif ch in _TO_LETTER:
                out.append(_TO_LETTER[ch])
            else:
                return None
    return "".join(out)


_SHAPES = ("DDDLLLDD", "DDDLLDD", "LDDDLLL", "LDDDLL")


def is_valid(plate: str) -> bool:
    return bool(MODERN_RE.match(plate) or OLD_RE.match(plate))


def plate_format(plate: str) -> str | None:
    if MODERN_RE.match(plate):
        return "modern"
    if OLD_RE.match(plate):
        return "old"
    return None


def normalize(raw: str | None, repair: bool = True) -> str:
    """Best canonical form of a plate. Returns the cleaned text even when it is not valid,
    and NA for empty input or an explicit NA."""
    s = clean(raw)
    if not s or s == NA:
        return NA
    if is_valid(s) or not repair:
        return s
    for shape in _SHAPES:
        fixed = _repair(s, shape)
        if fixed and is_valid(fixed):
            return fixed
    return s


def region(plate: str) -> str | None:
    m = MODERN_RE.match(plate)
    return m.group(3) if m else None


# ------------------------------------------------------------------ table parsing

def decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def parse_csv(data: bytes) -> list[list[str]]:
    text = decode_bytes(data)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (",", ";", "\t")}
        delim = max(counts, key=counts.get)
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=delim)]
    return [r for r in rows if any(c for c in r)]


def parse_xlsx(data: bytes) -> list[list[str]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        rows = [[_cell(v) for v in r] for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    rows = [r for r in rows if any(c for c in r)]
    width = max((len(r) for r in rows), default=0)
    # trailing empty columns from formatting
    while width and all((len(r) < width or not r[width - 1]) for r in rows):
        width -= 1
    return [(r + [""] * width)[:width] for r in rows]


def parse_table(data: bytes, filename: str = "") -> list[list[str]]:
    """Rows of strings, header first. XLSX is detected by name or zip magic."""
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        return parse_xlsx(data)
    return parse_csv(data)


# Header words per field, in English, Russian and Kazakh (lower-case substrings).
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "plate": ("plate", "number", "reg", "licen", "гос", "номер", "грз", "нөмір", "авто"),
    "owner": ("owner", "name", "driver", "фио", "владел", "собствен", "имя", "иесі", "аты", "жүргізуші"),
    "category": ("categ", "type", "group", "катег", "тип", "группа", "санат", "түрі"),
    "valid_from": ("from", "start", "since", "begin", "с ", "начал", "действует с", "бастап", "баста", "басы"),
    "valid_to": ("to", "until", "till", "end", "expir", "по ", "оконч", "до", "дейін", "соңы", "аяқ"),
    "note": ("note", "comment", "remark", "прим", "коммент", "ескерт", "түсінік"),
}


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    """field -> column name (or None), each column used at most once."""
    used: set[str] = set()
    out: dict[str, str | None] = {}
    norm = [(c, " " + c.lower().strip() + " ") for c in columns]
    # Date fields go first: "valid to" would otherwise lose to "to" inside other words.
    order = ("valid_from", "valid_to", "plate", "category", "owner", "note")
    for f in order:
        hit = None
        for col, low in norm:
            if col in used or not col:
                continue
            if f in ("valid_from", "valid_to"):
                dateish = any(w in low for w in ("valid", "date", "дата", "срок", "күн", "мерзім", "действ"))
                if not dateish and not any(w in low for w in ("from", "until", "бастап", "дейін")):
                    continue
            if any(w in low for w in _SYNONYMS[f]):
                hit = col
                break
        if hit:
            used.add(hit)
        out[f] = hit
    if out["plate"] is None:
        # A column whose sample values look like plates is a strong hint; caller may refine.
        pass
    return {f: out[f] for f in FIELDS}


_CATEGORY_WORDS: dict[str, tuple[str, ...]] = {
    "taxi": ("taxi", "такси"),
    "route": ("route", "bus", "маршрут", "автобус", "маршрутка"),
    "municipal": ("municipal", "city", "муницип", "коммун", "акимат", "әкімдік", "коммунал"),
    "emergency": ("emergency", "ambulance", "police", "fire", "скорая", "полиц", "пожар", "экстрен", "жедел", "өрт"),
    "subscriber": ("subscri", "abon", "абонент", "абон"),
    "resident": ("resident", "житель", "резидент", "тұрғын"),
    "disabled": ("disab", "инвалид", "мүгедек", "лов", "ерекше"),
    "staff": ("staff", "employee", "сотрудник", "персонал", "қызметкер"),
    "blacklist": ("black", "черн", "стоп", "қара", "розыск", "іздеу"),
}


def parse_category(raw: str | None, default: str = "subscriber") -> str | None:
    """Category key, `default` for blank, None for something unrecognised."""
    s = (raw or "").strip().lower()
    if not s:
        return default
    if s in CATEGORIES:
        return s
    for key, words in _CATEGORY_WORDS.items():
        if any(w in s for w in words):
            return key
    return None


_DATE_FORMATS = ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S")


def parse_date(raw: str | None) -> str | None:
    """ISO date string, None for blank. Raises ValueError for anything unparseable."""
    s = (raw or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4,5}(\.0)?", s):  # Excel serial day number
        n = int(float(s))
        if 20000 < n < 80000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=n)).isoformat()
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(s)


@dataclass
class ImportResult:
    entries: list[dict] = field(default_factory=list)        # one per unique plate, file order
    errors: list[dict] = field(default_factory=list)          # {row, message}
    merged: int = 0                                           # duplicate rows folded into an earlier one


def prepare_import(rows: list[list[str]], mapping: dict[str, str | None]) -> ImportResult:
    """Validate and normalise rows (header first). Rows are numbered as in the file, header = 1."""
    res = ImportResult()
    if not rows:
        return res
    header = rows[0]
    idx: dict[str, int] = {}
    for f in FIELDS:
        col = mapping.get(f)
        if col is None or col == "":
            continue
        if isinstance(col, int) or (isinstance(col, str) and col.isdigit() and col not in header):
            idx[f] = int(col)
        elif col in header:
            idx[f] = header.index(col)
    if "plate" not in idx:
        res.errors.append({"row": 1, "message": "no column is mapped to the plate"})
        return res

    by_plate: dict[str, dict] = {}
    for n, r in enumerate(rows[1:], start=2):
        def get(f: str) -> str:
            i = idx.get(f)
            return r[i].strip() if i is not None and i < len(r) and r[i] is not None else ""

        raw_plate = get("plate")
        if not raw_plate:
            res.errors.append({"row": n, "message": "plate is empty"})
            continue
        plate = normalize(raw_plate)
        if not is_valid(plate):
            res.errors.append({"row": n, "message": f'"{raw_plate}" is not a Kazakhstan plate'})
            continue
        cat = parse_category(get("category"))
        if cat is None:
            res.errors.append({"row": n, "message": f'unknown category "{get("category")}"'})
            continue
        try:
            vf = parse_date(get("valid_from"))
            vt = parse_date(get("valid_to"))
        except ValueError as e:
            res.errors.append({"row": n, "message": f'bad date "{e}" (use DD.MM.YYYY)'})
            continue
        if vf and vt and vt < vf:
            res.errors.append({"row": n, "message": "valid_to is before valid_from"})
            continue
        entry = {"plate": plate, "owner": get("owner"), "category": cat, "valid_from": vf, "valid_to": vt,
                 "note": get("note"), "row": n}
        prev = by_plate.get(plate)
        if prev is None:
            by_plate[plate] = entry
            res.entries.append(entry)
        else:
            res.merged += 1
            for k in ("owner", "valid_from", "valid_to", "note"):
                if entry[k]:
                    prev[k] = entry[k]
            if get("category"):
                prev["category"] = cat
    return res


# ------------------------------------------------------------------ lookup

@dataclass(slots=True)
class PlateRecord:
    plate: str
    category: str
    valid_from: str | None = None
    valid_to: str | None = None
    owner: str = ""


class PlateIndex:
    """Exact-plate lookup honouring validity dates. Rebuilt by the API after each change."""

    def __init__(self, records: Iterable[PlateRecord] = ()):
        self._by_plate: dict[str, list[PlateRecord]] = {}
        self.replace(records)

    def replace(self, records: Iterable[PlateRecord]) -> None:
        m: dict[str, list[PlateRecord]] = {}
        for r in records:
            m.setdefault(normalize(r.plate), []).append(r)
        self._by_plate = m

    def lookup(self, plate: str, on: dt.date | None = None) -> PlateRecord | None:
        p = normalize(plate)
        if p == NA:
            return None
        day = (on or dt.date.today()).isoformat()
        for r in self._by_plate.get(p, ()):
            if r.valid_from and day < r.valid_from:
                continue
            if r.valid_to and day > r.valid_to:
                continue
            return r
        return None

    def category(self, plate: str, on: dt.date | None = None) -> str | None:
        r = self.lookup(plate, on)
        return r.category if r else None

    def __len__(self) -> int:
        return sum(len(v) for v in self._by_plate.values())
