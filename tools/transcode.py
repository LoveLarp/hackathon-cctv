"""Trim + rescale + re-encode a video to H.264 MP4 with PyAV's bundled libx264 (the system ffmpeg
on Fedora has no working H.264 encoder). Falls back to mpeg4 if libx264 is unavailable.

    python tools/transcode.py IN OUT [--start 0] [--duration 60] [--width 640] [--fps 15]
"""
from __future__ import annotations

import argparse
from fractions import Fraction

import av


def transcode(src: str, dst: str, start: float = 0.0, duration: float = 60.0, width: int = 640,
              fps: float = 15.0, bitrate: int = 900_000) -> int:
    inp = av.open(src)
    vs = inp.streams.video[0]
    vs.thread_type = "AUTO"
    if start > 0:
        inp.seek(int(start / vs.time_base), stream=vs)
    out = av.open(dst, "w", options={"movflags": "+faststart"})
    rate = Fraction(fps).limit_denominator(1000)
    try:
        os_ = out.add_stream("libx264", rate=rate)
        os_.options = {"preset": "veryfast", "crf": "26"}
    except Exception:
        os_ = out.add_stream("mpeg4", rate=rate)
        os_.bit_rate = bitrate
    ow, oh = None, None
    n, next_t, t0 = 0, None, None
    for frame in inp.decode(vs):
        t = float(frame.pts * vs.time_base) if frame.pts is not None else n / fps
        if t < start:
            continue
        if t0 is None:
            t0 = t
            next_t = t
        if t - t0 > duration:
            break
        if t + 1e-6 < next_t:
            continue
        next_t += 1.0 / fps
        if ow is None:
            ow = width
            oh = int(round(frame.height * width / frame.width / 2)) * 2
            os_.width, os_.height, os_.pix_fmt = ow, oh, "yuv420p"
        f = frame.reformat(width=ow, height=oh, format="yuv420p")
        f.pts = n
        f.time_base = 1 / rate
        for p in os_.encode(f):
            out.mux(p)
        n += 1
    for p in os_.encode():
        out.mux(p)
    out.close()
    inp.close()
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--fps", type=float, default=15.0)
    a = ap.parse_args()
    n = transcode(a.src, a.dst, a.start, a.duration, a.width, a.fps)
    print(f"wrote {a.dst}: {n} frames")
    if n == 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
