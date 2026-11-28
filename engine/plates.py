"""Local plate detection and OCR. Never downloads models during a camera update."""
from __future__ import annotations

import logging
import re
import threading

from engine.paths import MODELS_DIR
from engine.types import PlateRead

log = logging.getLogger(__name__)


def normalize_plate(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


class PlateReader:
    _instance = None
    _init_lock = threading.Lock()

    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.error: str | None = None
        try:
            from fast_alpr import ALPR
            from open_image_models.detection.core.yolo_v9.inference import YoloV9Detector
            import onnxruntime as ort

            root = MODELS_DIR / "alpr"
            detector = root / "yolo-v9-t-384-license-plate-end2end/yolo-v9-t-384-license-plates-end2end.onnx"
            ocr = root / "cct-xs-v2-global-model/cct_xs_v2_global.onnx"
            config = root / "cct-xs-v2-global-model/cct_xs_v2_global_plate_config.yaml"
            if not all(p.is_file() for p in (detector, ocr, config)):
                raise FileNotFoundError(f"Plate models missing under {root}")
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 1
            opts.inter_op_num_threads = 1
            det = YoloV9Detector(detector, ["license_plate"], conf_thresh=0.5,
                                 providers=["CPUExecutionProvider"], sess_options=opts)
            self.model = ALPR(detector=det, ocr_model=None, ocr_model_path=ocr,
                              ocr_config_path=config, ocr_device="cpu", ocr_sess_options=opts)
        except Exception as exc:
            self.error = str(exc)
            log.warning("Plate reader unavailable: %s", exc)

    @classmethod
    def shared(cls):
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def read(self, image) -> PlateRead | None:
        if self.model is None or image.size == 0:
            return None
        with self.lock:
            results = self.model.predict(image)
        reads = []
        for result in results:
            if result.ocr is None:
                continue
            text = normalize_plate(result.ocr.text)
            confidence = result.ocr.confidence
            conf = sum(confidence) / len(confidence) if isinstance(confidence, list) and confidence else float(confidence or 0)
            if 5 <= len(text) <= 12 and conf >= 0.75:
                reads.append(PlateRead(text=text, conf=conf, valid_kz=bool(re.fullmatch(r"\d{3}[A-Z]{2,3}\d{2}", text))))
        return max(reads, key=lambda r: r.conf, default=None)
