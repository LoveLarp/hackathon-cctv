"""Multi-camera benchmark: N virtual cameras looping a sample clip through the real engine.

    /home/aibar/hackathon/.venv/bin/python tools/benchmark.py [--cameras 1,2,4,8] [--seconds 30]
        [--video tools/samples/parking_lot_cctv.mp4] [--infer-size 416] [--workers 2] [--fps-cap 8]
        [--plates] [--attributes] [--motion-gate] [--cpu-budget 100]

Prints, per camera count: processed fps per camera, total fps, process CPU % (of the whole machine
and in "cores"), RSS memory, mean detector latency. By default the motion gate is off and plates /
attributes are off, so the numbers are the raw detector+tracker capacity.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psutil  # noqa: E402

from engine import paths  # noqa: E402
from engine.camera_manager import CameraManager  # noqa: E402
from engine.detector import Detector  # noqa: E402
from engine.workers import Engine  # noqa: E402


def pick_video(arg: str | None) -> str:
    if arg:
        return arg
    for name in ("parking_lot_cctv.mp4", "street_traffic.mp4", "illegal_parking_street.mp4", "synthetic_traffic.mp4"):
        p = paths.SAMPLES_DIR / name
        if p.exists():
            return str(p)
    raise SystemExit("no sample video; run tools/get_samples.sh")


def run(n: int, a, detector: Detector) -> dict:
    cm = CameraManager()
    eng = Engine(cm, zones_for=lambda cid: [], workers=a.workers, cpu_budget_pct=a.cpu_budget,
                 detector=detector, motion_gate=a.motion_gate, plates=a.plates, attributes=a.attributes)
    for i in range(1, n + 1):
        cm.add({"id": i, "source_type": "file", "url": a.video, "fps_cap": a.fps_cap, "infer_size": a.infer_size,
                "enabled": True, "options": {"loop": True, "realtime": True, "start_s": (i * 3.7) % 20}})
    deadline = time.time() + 15
    while time.time() < deadline and any(cm.latest_frame(i) is None for i in range(1, n + 1)):
        time.sleep(0.1)
    eng.start()
    proc = psutil.Process(os.getpid())
    time.sleep(min(5.0, a.seconds / 4))          # warm-up
    base = {cid: c["processed"] for cid, c in eng.scheduler.stats()["cameras"].items()}
    proc.cpu_percent(None)
    lat = []
    t0 = time.time()
    rss_peak = 0
    while time.time() - t0 < a.seconds:
        time.sleep(1.0)
        lat.append(detector.last_ms)
        rss_peak = max(rss_peak, proc.memory_info().rss)
    span = time.time() - t0
    cpu = proc.cpu_percent(None)
    stats = eng.scheduler.stats()["cameras"]
    per = {cid: (stats[cid]["processed"] - base.get(cid, 0)) / span for cid in stats}
    eng.stop()
    cm.stop()
    return {"n": n, "per_cam": per, "total": sum(per.values()), "cpu_cores": cpu / 100.0,
            "cpu_pct": cpu / (os.cpu_count() or 1), "rss_mb": rss_peak / 2**20,
            "det_ms": sum(lat) / max(1, len(lat)), "workers": eng.pool.stats() if eng.pool.workers else []}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cameras", default="1,2,4,8")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--video")
    ap.add_argument("--infer-size", type=int, default=416)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--fps-cap", type=float, default=8)
    ap.add_argument("--cpu-budget", type=float, default=100)
    ap.add_argument("--plates", action="store_true")
    ap.add_argument("--attributes", action="store_true")
    ap.add_argument("--motion-gate", action="store_true")
    a = ap.parse_args()
    a.video = pick_video(a.video)
    det = Detector.shared(streams=a.workers)
    print(f"video={a.video}  backend={det.backend} model={det.model_path}")
    print(f"infer_size={a.infer_size} workers={a.workers} fps_cap={a.fps_cap} plates={a.plates} "
          f"attributes={a.attributes} motion_gate={a.motion_gate} cpu={os.cpu_count()} cores\n")
    print(f"{'cams':>4} {'fps/cam (each)':<34} {'total':>6} {'cpu%':>6} {'cores':>6} {'rss MB':>7} {'det ms':>7}")
    for n in [int(x) for x in a.cameras.split(",") if x.strip()]:
        r = run(n, a, det)
        each = " ".join(f"{v:4.1f}" for v in r["per_cam"].values())
        print(f"{r['n']:>4} {each:<34} {r['total']:6.1f} {r['cpu_pct']:6.1f} {r['cpu_cores']:6.2f} "
              f"{r['rss_mb']:7.0f} {r['det_ms']:7.0f}", flush=True)


if __name__ == "__main__":
    main()
