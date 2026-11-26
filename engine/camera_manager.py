"""Camera registry and ingest: one thread per camera, latest frame only, reconnect with backoff.

    cm = CameraManager(on_health=lambda cam_id, health: ...)
    cm.add(camera_dict)            # contract camera object; disabled cameras get state "disabled"
    cm.update(camera_dict)         # restarts ingest only if the source changed
    cm.remove(cam_id)
    cm.latest_frame(cam_id) -> Frame | None
    cm.latest_jpeg(cam_id, quality=80, max_width=None) -> bytes | None   (cached per frame)
    cm.wait_frame(cam_id, after_seq, timeout) -> Frame | None           (for MJPEG streaming)
    cm.health(cam_id) -> {"state","fps","latency_ms","last_frame_ts","error"}
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

import cv2

from engine.sources import Backoff, Source, SourceError, make_source, redact
from engine.types import Frame

log = logging.getLogger(__name__)

HealthCallback = Callable[[int, dict], None]
_SOURCE_KEYS = ("source_type", "url", "username", "password", "preset", "channel", "options")


class _Camera:
    def __init__(self, mgr: "CameraManager", config: dict):
        self.mgr = mgr
        self.id = int(config["id"])
        self.config = dict(config)
        self.lock = threading.Condition()
        self.frame: Frame | None = None
        self._jpeg: tuple[int, int, int, bytes] | None = None   # (seq, quality, width, bytes)
        self.state = "disabled" if not config.get("enabled", True) else "connecting"
        self.error: str | None = None
        self.fps = 0.0
        self.last_frame_ts = 0.0
        self.latency_ms: float | None = None
        self.proc_latency_ms: float | None = None
        self.width = 0
        self.height = 0
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.source: Source | None = None
        self.reconnects = 0

    # ---------------------------------------------------------------- thread
    def start(self) -> None:
        if not self.config.get("enabled", True):
            self._set_state("disabled", None)
            return
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, name=f"cam-{self.id}", daemon=True)
        self.thread.start()

    def halt(self, join: float = 3.0) -> None:
        self.stop.set()
        src = self.source
        if src is not None:
            try:
                src.close()  # unblocks most reads
            except Exception:
                pass
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(join)
        self.thread = None

    def _run(self) -> None:
        backoff = Backoff(base=1.0, cap=30.0)
        stall_s = float(self.config.get("stall_s", 15.0))
        while not self.stop.is_set():
            self._set_state("connecting", self.error)
            try:
                self.source = make_source(self.config, self.id)
                self.source.open()
            except Exception as e:
                self._fail(f"{e}")
                if not backoff.wait(self.stop):
                    break
                continue
            got_first = False
            last_ok = time.time()
            try:
                while not self.stop.is_set():
                    f = self.source.read()
                    now = time.time()
                    if f is None:
                        if now - last_ok > stall_s:
                            raise SourceError(f"no frames for {stall_s:.0f}s")
                        continue
                    last_ok = now
                    if not got_first:
                        got_first = True
                        backoff.reset()
                    self._store(f)
            except Exception as e:
                if not self.stop.is_set():
                    self._fail(str(e))
            finally:
                try:
                    self.source.close()
                except Exception:
                    pass
            if self.stop.is_set():
                break
            self.reconnects += 1
            if not backoff.wait(self.stop):
                break
        if not self.config.get("enabled", True):
            self._set_state("disabled", None)

    def _store(self, f: Frame) -> None:
        with self.lock:
            self.frame = f
            self.height, self.width = f.image.shape[:2]
            self.last_frame_ts = f.ts
            self.fps = self.source.fps if self.source else 0.0
            self.latency_ms = self.source.latency_ms if self.source else None
            self.lock.notify_all()
        if self.state != "online":
            self._set_state("online", None)

    def _fail(self, err: str) -> None:
        err = redact(err) if "://" in err else err
        log.info("camera %s: %s", self.id, err)
        self._set_state("offline", err)

    def _set_state(self, state: str, error: str | None) -> None:
        changed = state != self.state
        self.state, self.error = state, error
        if changed and self.mgr._cams.get(self.id) is self:
            self.mgr._emit_health(self.id)

    # ---------------------------------------------------------------- views
    def health(self) -> dict:
        fps = self.fps
        if self.state == "online" and self.last_frame_ts and time.time() - self.last_frame_ts > 5:
            fps = 0.0
        lat = self.proc_latency_ms if self.proc_latency_ms is not None else self.latency_ms
        return {"state": self.state, "fps": round(fps, 1),
                "latency_ms": None if lat is None else int(round(lat)),
                "last_frame_ts": self.last_frame_ts, "error": self.error}


class CameraManager:
    def __init__(self, on_health: HealthCallback | None = None):
        self._cams: dict[int, _Camera] = {}
        self._lock = threading.RLock()
        self._health_cbs: list[HealthCallback] = [on_health] if on_health else []

    # ---------------------------------------------------------------- registry
    def add(self, config: dict) -> None:
        cid = int(config["id"])
        with self._lock:
            if cid in self._cams:
                self.update(config)
                return
            cam = _Camera(self, config)
            self._cams[cid] = cam
        cam.start()

    def update(self, config: dict) -> None:
        cid = int(config["id"])
        with self._lock:
            cam = self._cams.get(cid)
            if cam is None:
                self.add(config)
                return
            old = cam.config
            new = dict(old, **config)
            if config.get("password") == "***":
                new["password"] = old.get("password", "")
            restart = any(old.get(k) != new.get(k) for k in _SOURCE_KEYS) or \
                bool(old.get("enabled", True)) != bool(new.get("enabled", True)) or \
                (new.get("source_type") in ("snapshot", "file") and old.get("fps_cap") != new.get("fps_cap"))
            if not restart:
                cam.config = new
                return
            cam.halt()
            fresh = _Camera(self, new)
            fresh.state = cam.state
            self._cams[cid] = fresh
        fresh.start()

    def remove(self, cam_id: int) -> None:
        with self._lock:
            cam = self._cams.pop(int(cam_id), None)
        if cam is not None:
            cam.halt()

    def sync(self, configs: list[dict]) -> None:
        """Make the running set match `configs` exactly."""
        want = {int(c["id"]): c for c in configs}
        for cid in list(self._cams):
            if cid not in want:
                self.remove(cid)
        for c in want.values():
            self.update(c) if int(c["id"]) in self._cams else self.add(c)

    def stop(self) -> None:
        with self._lock:
            cams = list(self._cams.values())
            self._cams.clear()
        for c in cams:
            c.stop.set()
        for c in cams:
            c.halt()

    # ---------------------------------------------------------------- queries
    def camera_ids(self) -> list[int]:
        with self._lock:
            return list(self._cams)

    def config(self, cam_id: int) -> dict | None:
        cam = self._cams.get(int(cam_id))
        return dict(cam.config) if cam else None

    def latest_frame(self, cam_id: int) -> Frame | None:
        cam = self._cams.get(int(cam_id))
        if cam is None:
            return None
        with cam.lock:
            return cam.frame

    def wait_frame(self, cam_id: int, after_seq: int = -1, timeout: float = 2.0) -> Frame | None:
        cam = self._cams.get(int(cam_id))
        if cam is None:
            return None
        with cam.lock:
            if cam.frame is None or cam.frame.seq <= after_seq:
                cam.lock.wait(timeout)
            f = cam.frame
        return f if f is not None and f.seq > after_seq else None

    def latest_jpeg(self, cam_id: int, quality: int = 80, max_width: int | None = None) -> bytes | None:
        cam = self._cams.get(int(cam_id))
        if cam is None:
            return None
        with cam.lock:
            f = cam.frame
            cached = cam._jpeg
        if f is None:
            return None
        mw = int(max_width or 0)
        if cached and cached[0] == f.seq and cached[1] == quality and cached[2] == mw:
            return cached[3]
        img = f.image
        if mw and img.shape[1] > mw:
            s = mw / img.shape[1]
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
        if not ok:
            return None
        data = buf.tobytes()
        with cam.lock:
            cam._jpeg = (f.seq, quality, mw, data)
        return data

    def health(self, cam_id: int) -> dict | None:
        cam = self._cams.get(int(cam_id))
        return cam.health() if cam else None

    def all_health(self) -> dict[int, dict]:
        with self._lock:
            return {cid: c.health() for cid, c in self._cams.items()}

    def frame_size(self, cam_id: int) -> tuple[int, int] | None:
        cam = self._cams.get(int(cam_id))
        return (cam.width, cam.height) if cam and cam.width else None

    def report_latency(self, cam_id: int, ms: float) -> None:
        """The scheduler reports capture→processed latency; health shows it instead of read latency."""
        cam = self._cams.get(int(cam_id))
        if cam is not None:
            cam.proc_latency_ms = ms if cam.proc_latency_ms is None else cam.proc_latency_ms * 0.8 + ms * 0.2

    # ---------------------------------------------------------------- callbacks
    def on_health_change(self, cb: HealthCallback) -> None:
        self._health_cbs.append(cb)

    def _emit_health(self, cam_id: int) -> None:
        cam = self._cams.get(cam_id)
        if cam is None:
            return
        h = cam.health()
        for cb in list(self._health_cbs):
            try:
                cb(cam_id, h)
            except Exception:
                log.exception("health callback failed")
