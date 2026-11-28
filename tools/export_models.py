"""One-off model preparation. Needs the `build` extras (ultralytics, torch, open_clip).

    /home/aibar/hackathon-cctv/.venv/bin/python tools/export_models.py [--skip-yolo] [--skip-alpr] [--skip-clip] [--int8]

Writes into MODELS_DIR (default /home/aibar/hackathon/models):
  yolo11n.pt, yolo11n.onnx, yolo11n_openvino_model/ (FP16), optionally yolo11n_int8_openvino_model/
  alpr/<plate-detector>/..., alpr/<plate-ocr>/...
  clip_vitb32_image.onnx (+ _int8 variant), clip_body_text.npy, clip_body_labels.json

The runtime never imports ultralytics/torch; it only reads these files.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import paths  # noqa: E402

# Several phrasings per body type; their normalised embeddings are averaged.
BODY_PROMPTS: dict[str, list[str]] = {
    "sedan": ["a sedan car", "a four-door sedan with a separate trunk", "a saloon car on a street"],
    "hatchback": ["a hatchback car", "a small hatchback with a rear liftgate", "a compact city hatchback"],
    "suv": ["a large SUV", "a big off-road sport utility vehicle", "a full-size four-wheel-drive SUV"],
    "crossover": ["a crossover car", "a compact crossover SUV", "a small urban crossover vehicle"],
    "minivan": ["a minivan", "a family minivan with sliding doors", "a people carrier MPV"],
    "pickup": ["a pickup truck", "a pickup truck with an open cargo bed", "a double-cab pickup"],
    "van": ["a delivery van", "a cargo van", "a panel van for goods"],
}
TEMPLATES = ["a photo of {}.", "a CCTV camera image of {}.", "a street surveillance photo of {}."]


def log(msg: str) -> None:
    print(f"[export {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def export_yolo(int8: bool) -> None:
    from ultralytics import YOLO

    paths.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    cwd = os.getcwd()
    os.chdir(paths.MODELS_DIR)  # ultralytics downloads weights into the cwd
    try:
        model = YOLO(f"{paths.YOLO_NAME}.pt")
        # dynamic shapes, so each camera can pick its own inference size (320/416/640...)
        if not paths.YOLO_ONNX.exists():
            log("exporting ONNX")
            model.export(format="onnx", imgsz=640, opset=17, simplify=True, dynamic=True)
        if not (paths.YOLO_OPENVINO_DIR / f"{paths.YOLO_NAME}.xml").exists():
            log("exporting OpenVINO FP16")
            model.export(format="openvino", imgsz=640, half=True, dynamic=True)
        if int8 and not paths.YOLO_OPENVINO_INT8_DIR.exists():
            log("exporting OpenVINO INT8 (needs nncf and calibration data)")
            try:
                model.export(format="openvino", imgsz=640, int8=True, dynamic=True, data="coco8.yaml")
            except Exception as e:  # pragma: no cover - optional path
                log(f"INT8 export failed, FP16 stays the default: {e}")
    finally:
        os.chdir(cwd)
    log(f"YOLO ready in {paths.MODELS_DIR}")


def export_alpr() -> None:
    from open_image_models.detection.core import hub as det_hub
    from fast_plate_ocr.inference import hub as ocr_hub

    det = det_hub.download_model(paths.ALPR_DETECTOR, save_directory=paths.ALPR_DIR / paths.ALPR_DETECTOR)
    ocr = ocr_hub.download_model(paths.ALPR_OCR, save_directory=paths.ALPR_DIR / paths.ALPR_OCR)
    log(f"ALPR ready: {det}, {ocr}")



CLIP_ARCH, CLIP_TAG = "ViT-B-32", "laion2b_s34b_b79k"


def _clip_weights() -> Path:
    """Download (once) the open_clip safetensors and return its path."""
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download("laion/CLIP-ViT-B-32-laion2B-s34B-b79K", "open_clip_model.safetensors",
                                cache_dir=str(paths.MODELS_DIR / "hf_cache")))


def _clip_text_step() -> None:
    import numpy as np
    import torch
    import open_clip

    torch.set_num_threads(2)
    model, _, _ = open_clip.create_model_and_transforms(CLIP_ARCH, pretrained=str(_clip_weights()))
    model.eval()
    tok = open_clip.get_tokenizer(CLIP_ARCH)
    labels = list(BODY_PROMPTS)
    rows = []
    with torch.no_grad():
        for lab in labels:
            texts = [t.format(p) for p in BODY_PROMPTS[lab] for t in TEMPLATES]
            emb = model.encode_text(tok(texts)).float()
            emb = emb / emb.norm(dim=-1, keepdim=True)
            mean = emb.mean(0)
            rows.append((mean / mean.norm()).numpy())
    np.save(paths.CLIP_TEXT_NPY, np.stack(rows).astype(np.float32))
    cfg = getattr(model.visual, "preprocess_cfg", {}) or {}
    paths.CLIP_LABELS_JSON.write_text(json.dumps({
        "labels": labels, "size": 224,
        "mean": list(cfg.get("mean", (0.48145466, 0.4578275, 0.40821073))),
        "std": list(cfg.get("std", (0.26862954, 0.26130258, 0.27577711))),
        "logit_scale": float(model.logit_scale.exp().item()),
        "model": f"open_clip {CLIP_ARCH} {CLIP_TAG}",
    }, indent=1))
    log("text embeddings saved")


def _clip_visual_step() -> None:
    """Build only the vision tower and fill it tensor by tensor from the mmapped safetensors.

    Loading the whole CLIP model and then tracing it does not fit in 3 GB of RAM.
    """
    import torch
    import open_clip
    from open_clip.model import CLIPVisionCfg, _build_vision_tower
    from safetensors import safe_open

    torch.set_num_threads(2)
    # traced in FP16 to halve peak memory (the tracer copies every weight); _clip_fp32_step widens it back
    torch.set_default_dtype(torch.float16)
    cfg = open_clip.get_model_config(CLIP_ARCH)
    visual = _build_vision_tower(cfg["embed_dim"], CLIPVisionCfg(**cfg["vision_cfg"]))
    sd = visual.state_dict()
    with safe_open(str(_clip_weights()), framework="pt") as f:
        for k in sd:
            sd[k].copy_(f.get_tensor("visual." + k).to(sd[k].dtype))
    visual.eval().requires_grad_(False)

    class ImageEncoder(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, x):
            e = self.m(x)
            return e / e.norm(dim=-1, keepdim=True)

    log("exporting CLIP image encoder to ONNX")
    with torch.no_grad():
        torch.onnx.export(ImageEncoder(visual), torch.randn(1, 3, 224, 224), str(_CLIP_FP16_TMP),
                          input_names=["image"], output_names=["embedding"],
                          dynamic_axes={"image": {0: "n"}, "embedding": {0: "n"}}, opset_version=17, dynamo=False,
                          do_constant_folding=False)


_CLIP_FP16_TMP = paths.MODELS_DIR / "clip_vitb32_image_fp16.tmp.onnx"


def _fold_constants(m) -> int:
    """Small numpy constant folder (Transpose/Slice/Shape/... chains on weights), in place.

    onnxruntime's optimiser and torch's do_constant_folding both need >1 GB extra on this model;
    this frees each source weight as soon as its last consumer is folded.
    """
    import numpy as np
    from onnx import helper, numpy_helper

    inits = {i.name: i for i in m.graph.initializer}
    uses: dict[str, int] = {}
    for n in m.graph.node:
        for i in n.input:
            if i:
                uses[i] = uses.get(i, 0) + 1
    for o in m.graph.output:
        uses[o.name] = uses.get(o.name, 0) + 1
    const: dict[str, np.ndarray] = {}

    def get(name):
        if name in const:
            return const[name]
        arr = numpy_helper.to_array(inits[name])
        const[name] = arr
        return arr

    def attr(n, key, default=None):
        for a in n.attribute:
            if a.name == key:
                return helper.get_attribute_value(a)
        return default

    def run(n, x):
        op = n.op_type
        if op == "Constant":
            return [numpy_helper.to_array(attr(n, "value"))] if attr(n, "value") is not None else None
        if op == "Identity":
            return [x[0]]
        if op == "Transpose":
            return [np.transpose(x[0], attr(n, "perm"))]
        if op == "Shape":
            return [np.array(x[0].shape, np.int64)]
        if op == "Cast":
            return [x[0].astype(helper.tensor_dtype_to_np_dtype(attr(n, "to")))]
        if op == "Unsqueeze":
            out = x[0]
            for ax in sorted(int(a) % (out.ndim + len(x[1])) for a in x[1]):
                out = np.expand_dims(out, ax)
            return [out]
        if op == "Squeeze":
            return [np.squeeze(x[0], tuple(int(a) for a in x[1])) if len(x) > 1 else np.squeeze(x[0])]
        if op == "Reshape":
            shape = [d if d != 0 else x[0].shape[i] for i, d in enumerate(x[1].tolist())]
            return [x[0].reshape(shape)]
        if op == "Concat":
            return [np.concatenate(x, axis=attr(n, "axis"))]
        if op == "Gather":
            return [np.take(x[0], x[1], axis=attr(n, "axis", 0))]
        if op == "Slice":
            data, starts, ends = x[0], x[1], x[2]
            axes = x[3] if len(x) > 3 else np.arange(len(starts))
            steps = x[4] if len(x) > 4 else np.ones(len(starts), np.int64)
            sl = [slice(None)] * data.ndim
            for s, e, a, st in zip(starts, ends, axes, steps):
                sl[int(a)] = slice(int(s), int(min(e, 2**62)) if e > -2**62 else None, int(st))
            return [np.ascontiguousarray(data[tuple(sl)])]
        binops = {"Add": np.add, "Sub": np.subtract, "Mul": np.multiply, "Div": None, "Equal": np.equal}
        if op in binops:
            a, b = x
            if op == "Div":
                return [(a // b) if np.issubdtype(a.dtype, np.integer) else (a / b).astype(a.dtype)]
            r = binops[op](a, b)
            return [r.astype(a.dtype) if op != "Equal" else r]
        if op == "Where":
            return [np.where(x[0], x[1], x[2])]
        if op == "ConstantOfShape":
            v = attr(n, "value")
            val = numpy_helper.to_array(v) if v is not None else np.zeros(1, np.float32)
            return [np.full(tuple(int(d) for d in x[0]), val.reshape(-1)[0], dtype=val.dtype)]
        if op == "Expand":
            return [np.broadcast_to(x[0], np.broadcast_shapes(x[0].shape, tuple(int(d) for d in x[1]))).copy()]
        return None

    kept, folded = [], 0
    for n in m.graph.node:
        ins = [i for i in n.input if i]
        if all(i in const or i in inits for i in ins):
            try:
                outs = run(n, [get(i) for i in ins])
            except Exception:
                outs = None
            if outs is not None:
                for name, val in zip(n.output, outs):
                    const[name] = np.asarray(val)
                for i in ins:
                    uses[i] -= 1
                    if uses[i] <= 0:
                        const.pop(i, None)
                        if i in inits:
                            inits.pop(i).ClearField("raw_data")
                folded += 1
                continue
        kept.append(n)
    # materialise folded values that live nodes still need; drop unused source weights
    live = {i for n in kept for i in n.input if i} | {o.name for o in m.graph.output}
    new_inits = [i for name, i in inits.items() if name in live]
    for name in sorted(live):
        if name in const and name not in inits:
            new_inits.append(numpy_helper.from_array(const.pop(name), name))
    del m.graph.initializer[:]
    m.graph.initializer.extend(new_inits)
    del m.graph.node[:]
    m.graph.node.extend(kept)
    return folded




def _clip_finish_step() -> None:
    """FP16 traced graph → fold constants → INT8 weight-only MatMuls + FP32 everything else.

    Works on the 175 MB FP16 file and frees each weight once converted, so the peak stays far
    below what onnxruntime's quantize_dynamic / optimiser need (>1 GB extra, OOM on 3 GB RAM).
    MatMuls with a constant weight become com.microsoft DynamicQuantizeMatMul (per-column
    symmetric int8 scales); onnxruntime's CPU provider runs them natively.
    """
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    m = onnx.load(str(_CLIP_FP16_TMP))
    log(f"folded {_fold_constants(m)} constant nodes")
    F16, F32 = TensorProto.FLOAT16, TensorProto.FLOAT
    inits = {i.name: i for i in m.graph.initializer}
    uses: dict[str, int] = {}
    for n in m.graph.node:
        for i in n.input:
            uses[i] = uses.get(i, 0) + 1

    new_nodes, new_inits, nq = [], [], 0
    quantised: set[str] = set()
    for n in m.graph.node:
        w = inits.get(n.input[1]) if n.op_type == "MatMul" and len(n.input) == 2 else None
        if w is not None and len(w.dims) == 2 and w.dims[0] * w.dims[1] >= 16384 and uses.get(w.name) == 1:
            arr = numpy_helper.to_array(w).astype(np.float32)           # (K, N)
            w.ClearField("raw_data")
            scale = (np.maximum(np.abs(arr).max(axis=0), 1e-8) / 127.0).astype(np.float32)
            q = np.clip(np.round(arr / scale), -127, 127).astype(np.int8)
            del arr
            b = w.name
            new_inits += [numpy_helper.from_array(q, b + "_q"), numpy_helper.from_array(scale, b + "_scale"),
                          numpy_helper.from_array(np.zeros_like(q[0]), b + "_zp")]
            quantised.add(b)
            new_nodes.append(helper.make_node("DynamicQuantizeMatMul", [n.input[0], b + "_q", b + "_scale", b + "_zp"],
                                              list(n.output), name=(n.name or b) + "_dq", domain="com.microsoft"))
            nq += 1
            continue
        for a in n.attribute:
            if n.op_type == "Cast" and a.name == "to" and a.i == F16:
                a.i = F32
            if a.type == onnx.AttributeProto.TENSOR and a.t.data_type == F16:
                a.t.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(a.t).astype(np.float32), a.t.name))
        new_nodes.append(n)
    for name, init in inits.items():
        if name in quantised:
            continue
        if init.data_type == F16:
            init = numpy_helper.from_array(numpy_helper.to_array(init).astype(np.float32), name)
        new_inits.append(init)
    del m.graph.initializer[:]
    m.graph.initializer.extend(new_inits)
    del m.graph.node[:]
    m.graph.node.extend(new_nodes)
    del m.graph.value_info[:]
    for vi in list(m.graph.input) + list(m.graph.output):
        if vi.type.tensor_type.elem_type == F16:
            vi.type.tensor_type.elem_type = F32
    if not any(o.domain == "com.microsoft" for o in m.opset_import):
        m.opset_import.append(helper.make_opsetid("com.microsoft", 1))
    onnx.save(m, str(paths.CLIP_IMAGE_ONNX_INT8))
    _CLIP_FP16_TMP.unlink(missing_ok=True)
    log(f"INT8 CLIP encoder written ({nq} MatMuls quantised)")


_CLIP_STEPS = {"text": _clip_text_step, "visual": _clip_visual_step, "finish": _clip_finish_step}


def export_clip(keep_cache: bool = False) -> None:
    """Each step runs in its own process so the memory of one is gone before the next starts."""
    import subprocess

    _clip_weights()
    todo = []
    if not paths.CLIP_TEXT_NPY.exists() or not paths.CLIP_LABELS_JSON.exists():
        todo.append("text")
    if not paths.CLIP_IMAGE_ONNX_INT8.exists():
        if not _CLIP_FP16_TMP.exists():
            todo.append("visual")
        todo.append("finish")
    for step in todo:
        log(f"CLIP step: {step}")
        r = subprocess.run([sys.executable, __file__, "--clip-step", step])
        if r.returncode != 0:
            raise SystemExit(f"CLIP step {step} failed ({r.returncode}); free some RAM and re-run")
    if not keep_cache:
        shutil.rmtree(paths.MODELS_DIR / "hf_cache", ignore_errors=True)
    log("CLIP ready")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-yolo", action="store_true")
    ap.add_argument("--skip-alpr", action="store_true")
    ap.add_argument("--skip-clip", action="store_true")
    ap.add_argument("--int8", action="store_true", help="also try an OpenVINO INT8 export (needs nncf)")
    ap.add_argument("--force-yolo", action="store_true", help="re-export YOLO even if files exist")
    ap.add_argument("--keep-hf-cache", action="store_true")
    ap.add_argument("--clip-step", choices=list(_CLIP_STEPS), help=argparse.SUPPRESS)
    a = ap.parse_args()
    paths.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    if a.clip_step:
        _CLIP_STEPS[a.clip_step]()
        return
    if a.force_yolo:
        paths.YOLO_ONNX.unlink(missing_ok=True)
        shutil.rmtree(paths.YOLO_OPENVINO_DIR, ignore_errors=True)
    if not a.skip_yolo:
        export_yolo(a.int8)
    if not a.skip_alpr:
        export_alpr()
    if not a.skip_clip:
        export_clip(keep_cache=a.keep_hf_cache)


if __name__ == "__main__":
    main()
