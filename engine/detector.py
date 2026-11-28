"""YOLO11n vehicle detector. OpenVINO runtime first, onnxruntime as fallback.

Never imports ultralytics or torch. Models come from MODELS_DIR (see tools/export_models.py).
One Detector is shared by every camera and every worker thread.
"""
from __future__ import annotations

import logging
import os
import threading
import time

import cv2
import numpy as np

from engine import paths
from engine.types import Detection, VehicleClass

log = logging.getLogger(__name__)

# COCO ids → our classes
COCO_VEHICLES = {2: VehicleClass.car, 3: VehicleClass.motorcycle, 5: VehicleClass.bus, 7: VehicleClass.truck}
_COCO_IDS = np.array(sorted(COCO_VEHICLES), dtype=int)


def letterbox(img: np.ndarray, size: int) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize keeping aspect into size x size with grey padding. Returns (img, scale, (pad_x, pad_y))."""
    h, w = img.shape[:2]
    s = size / max(h, w)
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w, h) else img
    px, py = (size - nw) // 2, (size - nh) // 2
    out = np.full((size, size, 3), 114, dtype=np.uint8)
    out[py:py + nh, px:px + nw] = resized
    return out, s, (px, py)


def to_blob(img: np.ndarray) -> np.ndarray:
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0


def decode_yolo(out: np.ndarray, scale: float, pad: tuple[int, int], conf: float, iou: float,
                offset: tuple[float, float] = (0.0, 0.0), clip: tuple[int, int] | None = None) -> list[Detection]:
    """Decode a (1, 84, N) YOLOv8/11 head into vehicle detections in source-image coordinates."""
    p = out[0] if out.ndim == 3 else out
    if p.shape[0] != 84 and p.shape[1] == 84:
        p = p.T
    scores = p[4:][_COCO_IDS]                     # (4, N) only vehicle classes
    best = scores.argmax(0)
    sc = scores[best, np.arange(scores.shape[1])]
    keep = sc >= conf
    if not keep.any():
        return []
    cx, cy, w, h = p[0][keep], p[1][keep], p[2][keep], p[3][keep]
    sc, cls = sc[keep], _COCO_IDS[best[keep]]
    x1 = (cx - w / 2 - pad[0]) / scale + offset[0]
    y1 = (cy - h / 2 - pad[1]) / scale + offset[1]
    bw, bh = w / scale, h / scale
    # class-agnostic NMS: a van scored as both "car" and "truck" must stay one box (one track)
    shift = np.zeros_like(cx)
    boxes = np.stack([x1 + shift, y1, bw, bh], 1).tolist()
    idx = cv2.dnn.NMSBoxes(boxes, sc.tolist(), conf, iou)
    res: list[Detection] = []
    for i in np.array(idx).reshape(-1):
        bx1, by1 = float(x1[i]), float(y1[i])
        bx2, by2 = bx1 + float(bw[i]), by1 + float(bh[i])
        if clip is not None:
            W, H = clip
            bx1, by1, bx2, by2 = max(0.0, bx1), max(0.0, by1), min(float(W), bx2), min(float(H), by2)
        if bx2 - bx1 < 2 or by2 - by1 < 2:
            continue
        res.append(Detection((bx1, by1, bx2, by2), COCO_VEHICLES[int(cls[i])], round(float(sc[i]), 3)))
    return res


class Detector:
    """Thread-safe shared detector.

    detect(image, size=None, offset=(0,0), clip=None) -> list[Detection]
    `offset` maps an ROI crop back to full-frame coords; `clip` = (W, H) of the full frame.
    """

    _shared: "Detector | None" = None
    _slock = threading.Lock()

    def __init__(self, backend: str = "auto", size: int = 640, conf: float = 0.3, iou: float = 0.45,
                 streams: int = 1, threads: int | None = None):
        self.size = size
        self.conf = conf
        self.iou = iou
        self.streams = max(1, streams)
        self.threads = threads or max(1, (os.cpu_count() or 4) - 1)
        self.backend = None
        self._local = threading.local()
        self._ov_core = None
        self._ov_models: dict[int, object] = {}
        self._ov_lock = threading.Lock()
        self._ort = None
        self.last_ms = 0.0
        want = os.environ.get("DETECTOR_BACKEND", backend)
        if want in ("auto", "openvino"):
            try:
                self._init_openvino()
                self.backend = "openvino"
            except Exception as e:
                if want == "openvino":
                    raise
                log.warning("OpenVINO unavailable (%s), falling back to onnxruntime", e)
        if self.backend is None:
            self._init_ort()
            self.backend = "onnxruntime"
        log.info("detector backend=%s size=%d", self.backend, size)

    @classmethod
    def shared(cls, **kw) -> "Detector":
        with cls._slock:
            if cls._shared is None:
                cls._shared = Detector(**kw)
            return cls._shared

    # ------------------------------------------------------------ backends
    def _ov_xml(self):
        order = [paths.YOLO_OPENVINO_INT8_DIR, paths.YOLO_OPENVINO_DIR]
        if os.environ.get("DETECTOR_PRECISION", "").lower() == "fp16":
            order.reverse()
        for d in order:
            xml = d / f"{paths.YOLO_NAME}.xml"
            if xml.exists():
                return xml
        raise FileNotFoundError(f"no OpenVINO model in {paths.MODELS_DIR}; run tools/export_models.py")

    def _init_openvino(self) -> None:
        import openvino as ov

        self._ov_core = ov.Core()
        self._ov_path = self._ov_xml()
        self._compiled(self.size)  # compile the default size eagerly
        self.model_path = str(self._ov_path)

    def _compiled(self, size: int):
        cm = self._ov_models.get(size)
        if cm is not None:
            return cm
        with self._ov_lock:
            cm = self._ov_models.get(size)
            if cm is None:
                model = self._ov_core.read_model(str(self._ov_path))
                if model.inputs[0].get_partial_shape().is_dynamic or size != 640:
                    model.reshape([1, 3, size, size])
                # 1 stream = lowest latency per frame; more streams let several workers infer in parallel
                hint = "LATENCY" if self.streams == 1 else "THROUGHPUT"
                cfg = {"PERFORMANCE_HINT": hint, "NUM_STREAMS": str(self.streams),
                       "INFERENCE_NUM_THREADS": str(self.threads)}
                cm = self._ov_core.compile_model(model, "CPU", cfg)
                self._ov_models[size] = cm
        return cm

    def _init_ort(self) -> None:
        import onnxruntime as ort

        if not paths.YOLO_ONNX.exists():
            raise FileNotFoundError(f"{paths.YOLO_ONNX} missing; run tools/export_models.py")
        so = ort.SessionOptions()
        so.intra_op_num_threads = max(1, self.threads // self.streams)
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._ort = ort.InferenceSession(str(paths.YOLO_ONNX), so, providers=["CPUExecutionProvider"])
        inp = self._ort.get_inputs()[0]
        self._ort_in = inp.name
        self._ort_static = inp.shape[2] if isinstance(inp.shape[2], int) else 0
        self.model_path = str(paths.YOLO_ONNX)

    # ------------------------------------------------------------ inference
    def _infer(self, blob: np.ndarray, size: int) -> np.ndarray:
        if self.backend == "openvino":
            reqs = getattr(self._local, "reqs", None)
            if reqs is None:
                reqs = self._local.reqs = {}
            req = reqs.get(size)
            if req is None:
                req = reqs[size] = self._compiled(size).create_infer_request()
            req.infer({0: blob})
            return req.get_output_tensor(0).data.copy()
        return self._ort.run(None, {self._ort_in: blob})[0]

    def detect(self, image: np.ndarray, size: int | None = None, offset: tuple[float, float] = (0.0, 0.0),
               clip: tuple[int, int] | None = None, conf: float | None = None) -> list[Detection]:
        size = int(size or self.size)
        if self.backend == "onnxruntime" and self._ort_static:
            size = self._ort_static
        size = max(160, min(1280, size // 32 * 32))
        t0 = time.perf_counter()
        lb, s, pad = letterbox(image, size)
        out = self._infer(to_blob(lb), size)
        if clip is None and offset == (0.0, 0.0):
            clip = (image.shape[1], image.shape[0])
        dets = decode_yolo(out, s, pad, self.conf if conf is None else conf, self.iou, offset, clip)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return dets


# ---------------------------------------------------------------- false-positive filters
# Plausible box shapes (width / height) per class, and the smallest box worth tracking, as a fraction of
# the frame. Trees, poles, lamp posts and road markings come out as very tall or very flat boxes.
ASPECT_RANGE = {VehicleClass.car: (0.45, 4.5), VehicleClass.truck: (0.4, 5.0),
                VehicleClass.bus: (0.4, 5.0), VehicleClass.motorcycle: (0.25, 3.0)}
MIN_BOX_H_FRAC = 0.02
MIN_BOX_W_FRAC = 0.015


def plausible(det: Detection, frame_wh: tuple[int, int]) -> bool:
    """Size and shape sanity for a vehicle box in a frame of `frame_wh` (width, height)."""
    W, H = frame_wh
    x1, y1, x2, y2 = det.bbox
    w, h = x2 - x1, y2 - y1
    if h < MIN_BOX_H_FRAC * H or w < MIN_BOX_W_FRAC * W:
        return False
    lo, hi = ASPECT_RANGE.get(det.cls, (0.3, 4.5))
    return lo <= w / max(h, 1e-6) <= hi


def merge_duplicates(dets: list[Detection], iou: float = 0.5, inside: float = 0.85,
                     inside_area: float = 0.4, same_class_iou: float = 0.7) -> list[Detection]:
    """One vehicle scored as two classes (car + truck, van + car) comes out as two overlapping boxes
    whenever their IoU is below the NMS threshold. Keep the more confident box of every pair that
    overlaps by `iou`, or where the smaller box lies `inside` within the larger and is at least
    `inside_area` of its area. Two boxes of the SAME class need `same_class_iou` (NMS already took
    care of the rest): two parked neighbours of one class legitimately overlap 0.4-0.67."""
    if len(dets) < 2:
        return dets
    order = sorted(range(len(dets)), key=lambda i: -dets[i].conf)
    kept: list[Detection] = []
    for i in order:
        a = dets[i]
        ax1, ay1, ax2, ay2 = a.bbox
        aa = max(1e-6, (ax2 - ax1) * (ay2 - ay1))
        dup = False
        for k in kept:
            bx1, by1, bx2, by2 = k.bbox
            ix, iy = min(ax2, bx2) - max(ax1, bx1), min(ay2, by2) - max(ay1, by1)
            if ix <= 0 or iy <= 0:
                continue
            inter = ix * iy
            ba = max(1e-6, (bx2 - bx1) * (by2 - by1))
            r = inter / (aa + ba - inter)
            if a.cls == k.cls:
                if r >= same_class_iou:
                    dup = True
                    break
                continue
            if r >= iou or (inter / min(aa, ba) >= inside and min(aa, ba) / max(aa, ba) >= inside_area):
                dup = True
                break
        if not dup:
            kept.append(a)
    return kept
