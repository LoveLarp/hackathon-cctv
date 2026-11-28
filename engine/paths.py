"""Filesystem locations shared by the engine and the tools."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Models live outside the repo so every worktree and the main checkout share one copy.
# models ship with the repo (models/); MODELS_DIR overrides
MODELS_DIR = Path(os.environ.get("MODELS_DIR", str(REPO_ROOT / "models")))
DATA_DIR = Path(os.environ.get("DATA_DIR", str(REPO_ROOT / "data")))
SNAPSHOT_DIR = Path(os.environ.get("SNAPSHOT_DIR", str(DATA_DIR / "snapshots")))
SAMPLES_DIR = REPO_ROOT / "tools" / "samples"

YOLO_NAME = "yolo11n"
YOLO_PT = MODELS_DIR / f"{YOLO_NAME}.pt"
YOLO_ONNX = MODELS_DIR / f"{YOLO_NAME}.onnx"
YOLO_OPENVINO_DIR = MODELS_DIR / f"{YOLO_NAME}_openvino_model"
YOLO_OPENVINO_INT8_DIR = MODELS_DIR / f"{YOLO_NAME}_int8_openvino_model"


CLIP_IMAGE_ONNX = MODELS_DIR / "clip_vitb32_image.onnx"
CLIP_IMAGE_ONNX_INT8 = MODELS_DIR / "clip_vitb32_image_int8.onnx"
CLIP_TEXT_NPY = MODELS_DIR / "clip_body_text.npy"
CLIP_LABELS_JSON = MODELS_DIR / "clip_body_labels.json"
