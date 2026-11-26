import http.server
import threading
import time

import cv2
import numpy as np
import pytest

from engine.camera_manager import CameraManager, spec_to_config
from engine.sources import Backoff, make_source, resolve_url, test_source as probe_source
from engine.sources.onvif import parse_probe_match
from engine.sources.presets import build_url, list_presets


def _clip(path, n=30, w=160, h=120, fps=15):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n):
        img = np.zeros((h, w, 3), np.uint8)
        cv2.rectangle(img, (i * 4, 40), (i * 4 + 30, 70), (0, 0, 255), -1)
        vw.write(img)
    vw.release()
    return str(path)


def test_presets_shape_and_build():
    ps = list_presets()
    assert {p["key"] for p in ps} == {"hikvision", "dahua", "uniview", "ezviz"}
    for p in ps:
        assert {"key", "label", "url_template", "fields"} <= set(p)
    assert build_url("hikvision", "10.0.0.5", username="admin", password="p@ss", channel=2) == \
        "rtsp://admin:p%40ss@10.0.0.5:554/Streaming/Channels/201"
    assert build_url("dahua", "10.0.0.6") == "rtsp://10.0.0.6:554/cam/realmonitor?channel=1&subtype=0"
    assert resolve_url({"source_type": "rtsp", "preset": "uniview", "url": "1.2.3.4:5554", "username": "u",
                        "password": "x"}) == "rtsp://u:x@1.2.3.4:5554/unicast/c1/s0/live"


def test_backoff_grows_and_caps():
    b = Backoff(base=1, cap=8, jitter=0)
    assert [b.next_delay() for _ in range(5)] == [1, 2, 4, 8, 8]
    b.reset()
    assert b.next_delay() == 1


def test_onvif_parse():
    xml = """<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
      xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"><s:Body><d:ProbeMatches><d:ProbeMatch>
      <d:Scopes>onvif://www.onvif.org/name/HIKVISION%20DS-2CD onvif://www.onvif.org/hardware/DS-2CD2143G2</d:Scopes>
      <d:XAddrs>http://[fe80::1]/onvif/device_service http://192.168.1.64/onvif/device_service</d:XAddrs>
      </d:ProbeMatch></d:ProbeMatches></s:Body></s:Envelope>"""
    r = parse_probe_match(xml, "192.168.1.64")
    assert r == [{"ip": "192.168.1.64", "xaddr": "http://192.168.1.64/onvif/device_service",
                  "name": "HIKVISION DS-2CD", "model": "DS-2CD2143G2", "manufacturer": "HIKVISION"}]
    assert parse_probe_match("not xml") == []


def test_file_source_and_probe(tmp_path):
    p = _clip(tmp_path / "c.mp4")
    ok, w, h, jpg = probe_source({"source_type": "file", "url": p})
    assert ok and (w, h) == (160, 120) and jpg[:2] == b"\xff\xd8"
    ok, *_rest, err = probe_source({"source_type": "file", "url": str(tmp_path / "missing.mp4")})
    assert not ok and "not found" in err
    src = make_source({"source_type": "file", "url": p, "options": {"loop": True, "realtime": False}}, 7)
    src.open()
    seqs = [src.read().seq for _ in range(40)]   # loops past the end
    src.close()
    assert seqs[-1] == 40


class _Mjpeg(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        ok, jpg = cv2.imencode(".jpg", np.full((48, 64, 3), 128, np.uint8))
        try:
            for _ in range(5):
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg.tobytes() + b"\r\n")
                time.sleep(0.02)
        except BrokenPipeError:
            pass


def test_mjpeg_source():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Mjpeg)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        src = make_source({"source_type": "mjpeg", "url": f"http://127.0.0.1:{srv.server_port}/x"})
        src.open()
        frames = [src.read() for _ in range(3)]
        assert all(f is not None and f.image.shape == (48, 64, 3) for f in frames)
        src.close()
    finally:
        srv.shutdown()


def test_camera_manager_ingest_health_and_reconnect(tmp_path):
    p = _clip(tmp_path / "c.mp4", n=10)
    events = []
    cm = CameraManager(on_health=lambda cid, h: events.append((cid, h["state"])))
    cm.add({"id": 1, "source_type": "file", "url": p, "fps_cap": 8, "options": {"loop": False}})
    cm.add({"id": 2, "source_type": "file", "url": str(tmp_path / "nope.mp4")})
    cm.add({"id": 3, "source_type": "file", "url": p, "enabled": False})
    deadline = time.time() + 5
    while time.time() < deadline and cm.latest(1) is None:
        time.sleep(0.05)
    assert cm.latest_frame(1).shape == (120, 160, 3)
    assert cm.latest_jpeg(1)[:2] == b"\xff\xd8"
    assert (1, "online") in events
    time.sleep(1.5)  # clip ends (no loop) → offline, then reconnects with backoff
    assert (1, "offline") in events
    assert cm.health(2)["state"] == "offline" and "not found" in cm.health(2)["error"]
    assert cm.health(3)["state"] == "disabled"
    cm.remove(2)
    assert cm.health(2) is None
    cm.stop()


def test_spec_to_config():
    class Spec:
        id, name, source_type, url, username, password = 4, "n", "rtsp", "rtsp://h/x", "u", "p"
        channel, enabled, fps_cap, infer_size, modules = 1, True, 5, 416, ["parking"]

        def resolved_url(self):
            return "rtsp://u:p@h/x"

    c = spec_to_config(Spec())
    assert c["id"] == 4 and c["url"] == "rtsp://u:p@h/x" and c["infer_size"] == 416


def test_update_never_blocks_on_a_hanging_source(tmp_path, monkeypatch):
    """Regression: disabling a camera froze the API when close() on its capture hung (OpenCV
    cross-thread release). halt() must return within its budget and must not hold the registry lock."""
    import threading
    import engine.camera_manager as cmmod
    from engine.sources.base import Source

    forever = threading.Event()

    class Stuck(Source):
        kind = "file"

        def open(self):
            self.is_open = True

        def _grab(self):
            time.sleep(0.05)
            return None

        def close(self):
            forever.wait()  # simulates a release() that never returns

    stuck_reads = threading.Event()

    class StuckRead(Stuck):
        def _grab(self):
            stuck_reads.set()
            forever.wait()  # a network read that never returns

    monkeypatch.setattr(cmmod, "make_source", lambda cfg, cid: StuckRead(cid) if cfg.get("url") == "hang" else Stuck(cid))
    cm = CameraManager()
    cm.add({"id": 1, "source_type": "file", "url": "x", "stall_s": 999})
    cm.add({"id": 2, "source_type": "file", "url": "hang", "stall_s": 999})
    stuck_reads.wait(3)
    t = time.time()
    cm.update({"id": 2, "enabled": False})
    assert time.time() - t < 4.0
    t = time.time()
    assert cm.health(1) is not None  # registry lock is free
    cm.update({"id": 1, "enabled": False})
    assert time.time() - t < 4.0
    forever.set()
    cm.stop()
