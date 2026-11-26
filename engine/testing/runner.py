"""Testing mode: run an uploaded video through the live pipeline as a virtual camera.

    runner = TestRunner(video_path, out_dir, zones, on_update=fan_out_to_modules,
                        speedup=10, t0=time.time(), process_fps=5,
                        overlay_info=lambda upd: {"track_labels": {...}, "zone_states": {...}},
                        on_progress=lambda progress, fps: ...)
    result = runner.run()        # blocking; call from a thread. runner.cancel() stops it.

Clock: every processed frame gets ts = t0 + video_t * speedup, so a 5-minute rule fires after
300/speedup seconds of video. Motion (speed, stationarity) is measured on video time, so a sped-up
clock does not make moving cars look parked. `video_t_of(ts)` maps an event ts back to the video.

Outputs in out_dir: annotated.mp4 (H.264 via PyAV's libx264, else mp4v), first_frame.jpg.
Works offline: models are read from MODELS_DIR; a missing plate/CLIP model only disables that part.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from engine.detector import Detector
from engine.draw import draw_overlay
from engine.linker import Linker
from engine.pipeline import CameraPipeline, PipelineOptions
from engine.types import Frame, TrackUpdate, Zone

log = logging.getLogger(__name__)

TEST_CAMERA_ID = -1


@dataclass
class RunResult:
    frames: int
    processed: int
    video_duration_s: float
    wall_s: float
    fps: float                 # processed frames per wall second
    annotated_path: str | None
    first_frame_path: str | None
    cancelled: bool = False
    error: str | None = None


def first_frame(video_path: str | Path, out_jpg: str | Path | None = None) -> tuple[np.ndarray | None, dict]:
    """Read frame 0 (for drawing zones) and basic metadata {width, height, fps, frames, duration_s}."""
    cap = cv2.VideoCapture(str(video_path))
    ok, img = cap.read()
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.release()
    meta = {"width": int(img.shape[1]) if ok else 0, "height": int(img.shape[0]) if ok else 0,
            "fps": float(fps), "frames": n, "duration_s": round(n / fps, 2) if fps else 0.0}
    if ok and out_jpg:
        cv2.imwrite(str(out_jpg), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return (img if ok else None), meta


class _Mp4Writer:
    """H.264 (browser-playable) through PyAV, falling back to OpenCV's mp4v."""

    def __init__(self, path: str, w: int, h: int, fps: float):
        self.path = path
        self.kind = None
        self.n = 0
        w2, h2 = w - w % 2, h - h % 2
        self.size = (w2, h2)
        try:
            import av

            self._c = av.open(path, "w", options={"movflags": "+faststart"})
            self._rate = Fraction(fps).limit_denominator(1000)
            self._s = self._c.add_stream("libx264", rate=self._rate)
            self._s.width, self._s.height, self._s.pix_fmt = w2, h2, "yuv420p"
            self._s.options = {"preset": "veryfast", "crf": "25", "tune": "zerolatency"}
            self.kind = "h264"
        except Exception as e:
            log.info("PyAV H.264 unavailable (%s); using mp4v", e)
            self._vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w2, h2))
            self.kind = "mp4v"

    def write(self, bgr: np.ndarray) -> None:
        if bgr.shape[1] != self.size[0] or bgr.shape[0] != self.size[1]:
            bgr = bgr[:self.size[1], :self.size[0]]
        if self.kind == "h264":
            import av

            f = av.VideoFrame.from_ndarray(np.ascontiguousarray(bgr), format="bgr24")
            f.pts = self.n
            f.time_base = 1 / self._rate
            for p in self._s.encode(f):
                self._c.mux(p)
        else:
            self._vw.write(bgr)
        self.n += 1

    def close(self) -> None:
        if self.kind == "h264":
            for p in self._s.encode():
                self._c.mux(p)
            self._c.close()
        else:
            self._vw.release()


class TestRunner:
    __test__ = False  # not a pytest test class
    def __init__(self, video_path: str | Path, out_dir: str | Path, zones: list[Zone] | None = None,
                 on_update: Callable[[TrackUpdate], None] | None = None, speedup: float = 1.0,
                 t0: float | None = None, process_fps: float = 5.0, infer_size: int = 640,
                 camera_id: int = TEST_CAMERA_ID, overlay_info: Callable[[TrackUpdate], dict] | None = None,
                 on_progress: Callable[[float, float], None] | None = None, detector: Detector | None = None,
                 plates: bool = True, attributes: bool = True, roi: bool = True, write_video: bool = True,
                 max_out_width: int = 1280, linker: Linker | None = None,
                 should_stop: Callable[[], bool] | None = None):
        self.video_path = str(video_path)
        self.out_dir = Path(out_dir)
        self.zones = list(zones or [])
        self.on_update = on_update
        self.speedup = max(1e-3, float(speedup))
        self.t0 = time.time() if t0 is None else float(t0)
        self.process_fps = process_fps
        self.camera_id = camera_id
        self.overlay_info = overlay_info
        self.on_progress = on_progress
        self.write_video = write_video
        self.max_out_width = max_out_width
        self._cancel = threading.Event()
        self.should_stop = should_stop
        self.pipeline = CameraPipeline(
            camera_id, detector or Detector.shared(), linker or Linker(),
            PipelineOptions(infer_size=infer_size, roi=roi, plates=plates, attributes=attributes,
                            clip_sync=True, clock_scale=self.speedup, lost_frames=max(8, int(process_fps * 3))))
        self.updates = 0
        self.last_update: TrackUpdate | None = None

    def ts_of(self, video_t: float) -> float:
        return self.t0 + video_t * self.speedup

    def video_t_of(self, ts: float) -> float:
        return (ts - self.t0) / self.speedup

    def cancel(self) -> None:
        self._cancel.set()

    def set_zones(self, zones: list[Zone]) -> None:
        self.zones = list(zones)

    def run(self) -> RunResult:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            return RunResult(0, 0, 0.0, 0.0, 0.0, None, None, error=f"cannot open {self.video_path}")
        src_fps = cap.get(cv2.CAP_PROP_FPS)
        src_fps = src_fps if src_fps and 1 <= src_fps <= 240 else 25.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, int(round(src_fps / self.process_fps))) if self.process_fps else 1
        writer = None
        first_path = self.out_dir / "first_frame.jpg"
        ann_path = self.out_dir / "annotated.mp4"
        wall0 = time.time()
        idx = processed = 0
        last_overlay: dict = {}
        error = None
        scale = 1.0
        try:
            while not self._cancel.is_set():
                if self.should_stop is not None and self.should_stop():
                    self._cancel.set()
                    break
                ok, img = cap.read()
                if not ok:
                    break
                video_t = idx / src_fps
                if idx == 0:
                    cv2.imwrite(str(first_path), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if idx % step == 0:
                    frame = Frame(camera_id=self.camera_id, ts=self.ts_of(video_t), image=img, seq=idx)
                    upd = self.pipeline.process(frame, self.zones)
                    processed += 1
                    self.updates += 1
                    self.last_update = upd
                    if self.on_update is not None:
                        try:
                            self.on_update(upd)
                        except Exception:
                            log.exception("test on_update callback failed")
                    extra = {}
                    if self.overlay_info is not None:
                        try:
                            extra = self.overlay_info(upd) or {}
                        except Exception:
                            log.exception("overlay_info failed")
                    last_overlay = {"tracks": list(upd.tracks), **extra}
                    if self.on_progress is not None and total:
                        el = max(1e-3, time.time() - wall0)
                        self.on_progress(min(0.999, (idx + 1) / total), processed / el)
                if self.write_video:
                    if writer is None:
                        h, w = img.shape[:2]
                        scale = min(1.0, self.max_out_width / w)
                        writer = _Mp4Writer(str(ann_path), int(w * scale), int(h * scale), src_fps)
                    ann = draw_overlay(img, self.zones, last_overlay.get("tracks", ()),
                                       track_labels=last_overlay.get("track_labels"),
                                       zone_states=last_overlay.get("zone_states"),
                                       track_states=last_overlay.get("track_states"),
                                       header=f"t={video_t:6.1f}s  x{self.speedup:g}", copy=False)
                    if scale < 1.0:
                        ann = cv2.resize(ann, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    writer.write(ann)
                idx += 1
            # flush: report every still-active track as ended so modules can close sessions
            if not self._cancel.is_set() and self.on_update is not None and self.last_update is not None:
                ended = self.pipeline.reset()
                if ended:
                    lf = self.last_update.frame
                    self.on_update(TrackUpdate(frame=lf, tracks=[], ended=ended))
        except Exception as e:
            log.exception("test run failed")
            error = str(e)
        finally:
            cap.release()
            if writer is not None:
                writer.close()
        wall = time.time() - wall0
        if self.on_progress is not None and error is None and not self._cancel.is_set():
            self.on_progress(1.0, processed / max(wall, 1e-3))
        return RunResult(frames=idx, processed=processed, video_duration_s=round(idx / src_fps, 2),
                         wall_s=round(wall, 2), fps=round(processed / max(wall, 1e-3), 2),
                         annotated_path=str(ann_path) if writer is not None else None,
                         first_frame_path=str(first_path) if idx else None,
                         cancelled=self._cancel.is_set(), error=error)


def run(video_path, out_dir, zones=None, speedup: float = 1.0, t0: float | None = None, on_update=None,
        on_progress=None, overlay_extra=None, should_stop=None, max_fps: float = 10.0, **kw) -> dict:
    """Platform entry point (api/engine_adapter.py RealEngine.run_test).

    overlay_extra(update) -> {(camera_id, track_id): {"text", "state"}} labels drawn on the MP4.
    Returns {"frames", "processed", "fps", "annotated", "first_frame", "duration_s", "cancelled", "error"}.
    """
    from engine.drawing import _labels

    def info(upd: TrackUpdate) -> dict:
        extra = overlay_extra(upd) if overlay_extra is not None else None
        labels, states = _labels(list(upd.tracks), upd.frame.ts, extra)
        return {"track_labels": labels, "track_states": states}

    r = TestRunner(video_path, out_dir, zones, on_update=on_update, speedup=speedup, t0=t0,
                   process_fps=max_fps or 5.0, overlay_info=info, on_progress=on_progress,
                   should_stop=should_stop, **kw).run()
    if r.error:
        log.warning("test run error: %s", r.error)
    return {"frames": r.frames, "processed": r.processed, "fps": r.fps, "annotated": r.annotated_path,
            "first_frame": r.first_frame_path, "duration_s": r.video_duration_s, "cancelled": r.cancelled,
            "error": r.error}
