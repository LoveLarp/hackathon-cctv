"""Plate reading (fast-alpr, ONNX), Kazakhstan plate normalisation and per-track voting.

Public:
    normalize_kz(raw) -> (text, valid)          pure, no models
    is_valid_kz(text) -> bool
    PlateVoter                                  weighted vote over one track's reads
    PlateReader                                 lazy fast-alpr wrapper; read(car_crop) -> PlateRead | None
    PlateManager                                per-camera: decides when to read each track, keeps votes
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field

import numpy as np

from engine import paths
from engine.types import NA_PLATE, PlateRead, Track, VehicleClass

log = logging.getLogger(__name__)

# ------------------------------------------------------------------ normalisation

# Cyrillic letters that look like Latin ones (both cases), plus Kazakh-specific shapes.
_CYR_TO_LAT = {
    "А": "A", "В": "B", "Е": "E", "Ё": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P",
    "С": "C", "Т": "T", "Х": "X", "У": "Y", "Ү": "Y", "Ұ": "Y", "І": "I", "Қ": "K", "Ң": "H",
    "Ө": "O", "З": "3", "Ч": "4", "Б": "6",
}
_CYR_TO_LAT.update({k.lower(): v for k, v in list(_CYR_TO_LAT.items())})

# OCR confusions, applied only where the format demands the other class.
_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "U": "0", "I": "1", "L": "1", "J": "1", "T": "7",
             "Z": "2", "S": "5", "B": "8", "G": "6", "A": "4"}
_TO_LETTER = {"0": "O", "1": "I", "2": "Z", "3": "E", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}

# D = digit, L = letter, R = region digits (01..20, the last two characters)
_FORMATS: list[tuple[str, str]] = [
    ("current", "DDDLLLRR"),   # 123ABC02 (private, since 2012)
    ("current", "DDDLLRR"),    # 123AB02  (legal entities, since 2012)
    ("old", "LDDDLLL"),        # A123BCD  (1993-2012, first letter = region)
    ("old", "LDDDLL"),         # A123BC   (1993-2012 legal entities)
]
CURRENT_RE = re.compile(r"^\d{3}[A-Z]{2,3}(0[1-9]|1\d|20)$")
OLD_RE = re.compile(r"^[A-Z]\d{3}[A-Z]{2,3}$")
KZ_REGIONS = {f"{i:02d}" for i in range(1, 21)}
MAX_FIXES = 2


def clean_plate_text(raw: str) -> str:
    """Upper-case, Cyrillic look-alikes → Latin, keep only A-Z0-9."""
    out = []
    for ch in raw or "":
        ch = _CYR_TO_LAT.get(ch, ch).upper()
        if ("A" <= ch <= "Z") or ("0" <= ch <= "9"):
            out.append(ch)
    return "".join(out)


def is_valid_kz(text: str) -> bool:
    return bool(CURRENT_RE.match(text) or OLD_RE.match(text))


def _coerce(s: str, pattern: str) -> tuple[str, int] | None:
    """Force s into the D/L pattern using the confusion maps. Returns (text, n_changes) or None."""
    if len(s) != len(pattern):
        return None
    out, changes = [], 0
    for ch, cls in zip(s, pattern):
        if cls in "DR":
            if ch.isdigit():
                out.append(ch)
            elif ch in _TO_DIGIT:
                out.append(_TO_DIGIT[ch]); changes += 1
            else:
                return None
        else:
            if ch.isalpha():
                out.append(ch)
            elif ch in _TO_LETTER:
                out.append(_TO_LETTER[ch]); changes += 1
            else:
                return None
    text = "".join(out)
    if "R" in pattern and text[-2:] not in KZ_REGIONS:
        return None
    return text, changes


def normalize_kz(raw: str) -> tuple[str, bool]:
    """Normalise an OCR string to a KZ plate.

    Returns (text, valid). If no KZ format fits, returns the cleaned text with valid=False
    (or NA_PLATE when nothing usable is left).
    """
    s = clean_plate_text(raw)
    if not s:
        return NA_PLATE, False
    if is_valid_kz(s):
        return s, True
    candidates: list[tuple[int, int, str]] = []
    for prio, (_, pat) in enumerate(_FORMATS):
        r = _coerce(s, pat)
        # more than two forced characters means the read is a different string, not a misread;
        # the old formats are short and look like many foreign plates, so they must match as read
        limit = MAX_FIXES if _FORMATS[prio][0] == "current" else 0
        if r is not None and r[1] <= limit:
            candidates.append((r[1], prio, r[0]))
    if candidates:
        candidates.sort()
        return candidates[0][2], True
    return s, False


def plate_region(text: str) -> str | None:
    """Region code '01'..'20' for current-format plates."""
    return text[-2:] if CURRENT_RE.match(text) else None


# ------------------------------------------------------------------ voting

@dataclass
class _Candidate:
    score: float = 0.0
    count: int = 0
    best_conf: float = 0.0
    best_crop: np.ndarray | None = None


@dataclass
class PlateVoter:
    """Weighted vote over the reads of one track. Only valid KZ reads can win."""
    max_reads: int = 12
    reads: list[PlateRead] = field(default_factory=list)
    _cands: dict[str, _Candidate] = field(default_factory=dict)
    _total: float = 0.0

    def add(self, read: PlateRead, weight: float = 1.0) -> None:
        self.reads.append(PlateRead(read.text, read.conf, read.valid_kz, None))
        if len(self.reads) > self.max_reads:
            self.reads.pop(0)
        if not read.valid_kz or read.text == NA_PLATE:
            return
        w = max(0.0, read.conf) * weight
        c = self._cands.setdefault(read.text, _Candidate())
        c.score += w
        c.count += 1
        self._total += w
        if read.conf >= c.best_conf:
            c.best_conf = read.conf
            if read.crop is not None:
                c.best_crop = read.crop

    def best(self) -> PlateRead:
        if not self._cands:
            return PlateRead(NA_PLATE, 0.0, False, None)
        text, c = max(self._cands.items(), key=lambda kv: (kv[1].score, kv[1].count))
        support = c.score / self._total if self._total > 0 else 0.0
        conf = round(min(1.0, (c.score / c.count) * (0.5 + 0.5 * support)), 3)
        return PlateRead(text, conf, True, c.best_crop)

    def locked(self, min_count: int = 3, min_conf: float = 0.8) -> bool:
        """True when one text has enough agreeing confident reads that reading more is wasted CPU."""
        if not self._cands:
            return False
        text, c = max(self._cands.items(), key=lambda kv: kv[1].score)
        return c.count >= min_count and c.score / c.count >= min_conf and c.score / self._total > 0.7

    def top(self, n: int = 3) -> list[tuple[str, float, int]]:
        items = sorted(self._cands.items(), key=lambda kv: -kv[1].score)[:n]
        return [(t, round(c.score, 3), c.count) for t, c in items]


# ------------------------------------------------------------------ fast-alpr wrapper

def _point_fast_alpr_caches() -> None:
    """Make open-image-models and fast-plate-ocr download/cache into MODELS_DIR/alpr."""
    try:
        from open_image_models.detection.core import hub as det_hub
        from fast_plate_ocr.inference import hub as ocr_hub

        det_hub.MODEL_CACHE_DIR = paths.ALPR_DIR
        ocr_hub.MODEL_CACHE_DIR = paths.ALPR_DIR
    except Exception:  # pragma: no cover
        pass


class PlateReader:
    """Shared fast-alpr instance. Thread-safe; load is lazy and happens once."""

    _instance: "PlateReader | None" = None
    _ilock = threading.Lock()

    def __init__(self, threads: int = 1):
        self._alpr = None
        self._lock = threading.Lock()
        self._failed: str | None = None
        self.threads = threads

    @classmethod
    def shared(cls) -> "PlateReader":
        with cls._ilock:
            if cls._instance is None:
                cls._instance = PlateReader()
            return cls._instance

    @property
    def available(self) -> bool:
        return self._ensure() is not None

    def _ensure(self):
        if self._alpr is not None or self._failed:
            return self._alpr
        with self._lock:
            if self._alpr is not None or self._failed:
                return self._alpr
            try:
                import onnxruntime as ort

                _point_fast_alpr_caches()
                from fast_alpr import ALPR

                so = ort.SessionOptions()
                so.intra_op_num_threads = self.threads
                so.inter_op_num_threads = 1
                ocr_dir = paths.ALPR_DIR / paths.ALPR_OCR
                onnx_files = sorted(ocr_dir.glob("*.onnx")) if ocr_dir.exists() else []
                yaml_files = sorted(ocr_dir.glob("*.yaml")) if ocr_dir.exists() else []
                kw = {}
                if onnx_files and yaml_files:
                    kw = {"ocr_model_path": str(onnx_files[0]), "ocr_config_path": str(yaml_files[0]), "ocr_model": None}
                else:
                    kw = {"ocr_model": paths.ALPR_OCR}
                self._alpr = ALPR(detector_model=paths.ALPR_DETECTOR, detector_conf_thresh=0.35,
                                  detector_providers=["CPUExecutionProvider"], detector_sess_options=so,
                                  ocr_device="cpu", ocr_providers=["CPUExecutionProvider"], ocr_sess_options=so, **kw)
                log.info("fast-alpr loaded from %s", paths.ALPR_DIR)
            except Exception as e:
                self._failed = str(e)
                log.warning("plate reader unavailable: %s", e)
        return self._alpr

    def read(self, car_crop: np.ndarray) -> PlateRead | None:
        """Detect and OCR the best plate inside a car crop. None if no plate box was found."""
        alpr = self._ensure()
        if alpr is None or car_crop is None or car_crop.size == 0:
            return None
        with self._lock:  # ORT sessions are thread-safe, but the pipeline object keeps small state
            results = alpr.predict(car_crop)
        best, best_key = None, None
        h, w = car_crop.shape[:2]
        for r in results:
            if r.ocr is None:
                continue
            c = r.ocr.confidence
            conf = float(np.mean(c)) if isinstance(c, (list, tuple)) and c else float(c or 0.0)
            conf *= float(r.detection.confidence) ** 0.25
            text, valid = normalize_kz(r.ocr.text)
            bb = r.detection.bounding_box
            x1, y1, x2, y2 = max(0, bb.x1), max(0, bb.y1), min(w, bb.x2), min(h, bb.y2)
            crop = car_crop[y1:y2, x1:x2].copy() if x2 > x1 and y2 > y1 else None
            cand = PlateRead(text if text else NA_PLATE, round(conf, 3), valid, crop)
            # in a tight row the crop also holds a neighbour's plate at its edge: this car's plate
            # sits near the horizontal centre, in the lower part of the box
            cx = ((bb.x1 + bb.x2) / 2) / max(1, w)
            cy = ((bb.y1 + bb.y2) / 2) / max(1, h)
            place = max(0.1, 1.0 - 1.2 * abs(cx - 0.5)) * (1.0 if cy >= 0.35 else 0.5)
            key = (cand.valid_kz, conf * place)
            if best_key is None or key > best_key:
                best, best_key = cand, key
        return best


class PlateManager:
    """Per-camera plate bookkeeping. Call `process(frame_image, tracks, seq)` each processed frame.

    ALPR is the most expensive stage on a CPU (~0.3-0.6 s per crop on a low-end laptop), so reads
    are rationed: at most `max_reads_per_frame` per frame, each track at most every `every_k`
    processed frames, stationary tracks first (those are the ones modules bill or flag), then the
    biggest boxes. A track that keeps failing is retried less and less often.
    """

    def __init__(self, reader: PlateReader | None = None, every_k: int = 3, min_box_h: int = 56,
                 max_reads_per_frame: int = 1, max_failures: int = 6):
        self.reader = reader or PlateReader.shared()
        self.every_k = every_k
        self.min_box_h = min_box_h
        self.max_reads_per_frame = max_reads_per_frame
        self.max_failures = max_failures
        self.voters: dict[int, PlateVoter] = {}
        self._last_seq: dict[int, int] = {}
        self._fails: dict[int, int] = {}
        self._prior: dict[int, PlateRead] = {}   # plate before a reverify, shown until a new read lands
        # every_k and the failure backoff count *processed* frames of this camera: the frame seq
        # counts ingested frames, which run far ahead when the camera is processed at 1 fps
        self._n = 0

    def reverify(self, track_ids) -> None:
        """The tracker found these tracks again after a long gap: it may be another car standing on
        the same spot. Start a fresh vote (and read soon), keeping the old plate as a fallback."""
        for tid in track_ids:
            v = self.voters.get(tid)
            if v is None:
                continue
            best = v.best()
            if best.text != NA_PLATE:
                # shown until a new read lands, but no longer as a confident identity: the car on the
                # spot may be another one, so modules must not treat it as a strong read
                self._prior[tid] = PlateRead(best.text, round(min(best.conf, 0.5), 3), best.valid_kz, best.crop)
            self.voters[tid] = PlateVoter()
            self._fails.pop(tid, None)
            self._last_seq.pop(tid, None)

    def _due(self, t: Track, seq: int) -> bool:
        fails = self._fails.get(t.track_id, 0)
        gap = self.every_k * (1 if fails < self.max_failures else 4 if fails < 3 * self.max_failures else 16)
        return seq - self._last_seq.get(t.track_id, -10**9) >= gap

    def process(self, image: np.ndarray, tracks: list[Track], seq: int | None = None) -> None:
        """`seq` is accepted for compatibility and ignored; reads are rationed per processed frame."""
        self._n += 1
        seq = self._n
        budget = self.max_reads_per_frame
        h, w = image.shape[:2]
        # who gets the (single) read this frame: tracks never tried first, so a car driving past a
        # gate is read before it leaves; then tracks still without a valid plate that are not
        # failing; then the rest. Within a tier the fewest failed attempts first (a parked car can
        # wait, a passing one cannot), then stationary cars, then the biggest boxes.
        def tier(t: Track) -> int:
            v = self.voters.get(t.track_id)
            if t.track_id not in self._last_seq:
                return 0
            if v is None or not v.best().valid_kz:
                return 1 if self._fails.get(t.track_id, 0) < self.max_failures else 3
            return 2

        order = sorted(tracks, key=lambda t: (tier(t), self._fails.get(t.track_id, 0), t.stationary_since is None,
                                              -(t.bbox[3] - t.bbox[1])))
        for t in order:
            v = self.voters.setdefault(t.track_id, PlateVoter())
            if budget > 0 and t.cls in (VehicleClass.car, VehicleClass.truck, VehicleClass.bus) \
                    and not v.locked() and self._due(t, seq):
                x1, y1, x2, y2 = (int(round(c)) for c in t.bbox)
                x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
                if y2 - y1 >= self.min_box_h and x2 - x1 >= self.min_box_h:
                    self._last_seq[t.track_id] = seq
                    budget -= 1
                    try:
                        r = self.reader.read(image[y1:y2, x1:x2])
                    except Exception as e:  # never let ALPR kill the pipeline
                        log.debug("plate read failed: %s", e)
                        r = None
                    if r is not None and r.valid_kz:
                        self._fails[t.track_id] = 0
                    else:
                        self._fails[t.track_id] = self._fails.get(t.track_id, 0) + 1
                    if r is not None:
                        # bigger boxes give sharper plates: weight by height
                        v.add(r, weight=min(2.0, (y2 - y1) / 120.0 + 0.5))
            best = v.best()
            if best.text == NA_PLATE and t.track_id in self._prior:
                best = self._prior[t.track_id]
            elif best.text != NA_PLATE:
                self._prior.pop(t.track_id, None)
            t.plate = best

    def forget(self, track_ids) -> None:
        for tid in track_ids:
            self.voters.pop(tid, None)
            self._last_seq.pop(tid, None)
            self._fails.pop(tid, None)
            self._prior.pop(tid, None)
