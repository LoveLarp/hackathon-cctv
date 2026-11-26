"""Camera sources.

    make_source(config, camera_id=0) -> Source
    test_source(config, timeout_s=10) -> (ok, width, height, jpeg_bytes | error_str)

`config` is the contract's camera object (source_type, url, username, password, preset, channel,
fps_cap, ...). Optional `options` dict: rtsp {transport: tcp|udp, timeout_s}, file {loop, realtime},
snapshot {interval_s, auth}, mjpeg {auth}, usb {width, height, fps}.
"""
from __future__ import annotations

import threading
import time

import cv2

from engine.sources.base import Backoff, Source, SourceError, redact, with_credentials
from engine.sources.file import FileSource
from engine.sources.mjpeg import MjpegSource
from engine.sources.presets import build_url, list_presets
from engine.sources.rtsp import RtspSource
from engine.sources.snapshot import SnapshotSource
from engine.sources.usb import UsbSource

SOURCE_TYPES = {"rtsp": RtspSource, "mjpeg": MjpegSource, "snapshot": SnapshotSource,
                "usb": UsbSource, "file": FileSource}

__all__ = ["Source", "SourceError", "Backoff", "make_source", "test_source", "resolve_url",
           "list_presets", "build_url", "redact", "with_credentials", "SOURCE_TYPES"]


def resolve_url(config: dict) -> str:
    """Use the brand preset when the url is just an IP/host (no scheme)."""
    url = str(config.get("url") or "").strip()
    preset = config.get("preset")
    if preset and preset != "null" and "://" not in url and config.get("source_type", "rtsp") == "rtsp":
        host, _, port = url.partition(":")
        return build_url(preset, ip=host, port=port or None, username=config.get("username") or "",
                         password=config.get("password") or "", channel=config.get("channel") or 1)
    return url


def make_source(config: dict, camera_id: int | None = None) -> Source:
    st = str(config.get("source_type") or "rtsp").lower()
    cls = SOURCE_TYPES.get(st)
    if cls is None:
        raise ValueError(f"unknown source_type {st!r}")
    opts = dict(config.get("options") or {})
    fps_cap = config.get("fps_cap")
    if st == "snapshot" and "interval_s" not in opts and fps_cap:
        opts["interval_s"] = max(0.2, 1.0 / float(fps_cap))
    if st == "file" and "max_fps" not in opts and fps_cap:
        opts["max_fps"] = float(fps_cap) * 1.5
    password = config.get("password") or ""
    if password == "***":  # redacted placeholder from the API: treat as unknown
        password = ""
    return cls(camera_id=int(camera_id if camera_id is not None else config.get("id") or 0),
               url=resolve_url(config), username=config.get("username") or "", password=password, options=opts)


def test_source(config: dict, timeout_s: float = 10.0) -> tuple[bool, int, int, bytes | str]:
    """Open, read one frame, close. Returns (ok, w, h, jpeg bytes) or (False, 0, 0, error)."""
    result: list = [False, 0, 0, "timeout"]

    def run():
        src = None
        try:
            src = make_source(dict(config, options={**(config.get("options") or {}), "realtime": False}))
            src.open()
            frame = None
            deadline = time.time() + timeout_s
            while frame is None and time.time() < deadline:
                frame = src.read()
            if frame is None:
                result[:] = [False, 0, 0, "no frame received"]
                return
            ok, jpg = cv2.imencode(".jpg", frame.image, [cv2.IMWRITE_JPEG_QUALITY, 85])
            h, w = frame.image.shape[:2]
            result[:] = [True, w, h, jpg.tobytes()] if ok else [False, w, h, "jpeg encode failed"]
        except Exception as e:
            result[:] = [False, 0, 0, str(e) or e.__class__.__name__]
        finally:
            if src is not None:
                try:
                    src.close()
                except Exception:
                    pass

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout_s + 2)
    return tuple(result)  # type: ignore[return-value]
