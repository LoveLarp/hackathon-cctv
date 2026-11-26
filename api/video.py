"""Browser-playable MP4 writing (H.264 via PyAV, MPEG-4 Part 2 as a last resort)."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import numpy as np


class Mp4Writer:
    def __init__(self, path: Path | str, fps: float, width: int, height: int):
        import av

        self.path = str(path)
        self.width = width - (width % 2)
        self.height = height - (height % 2)
        self.container = av.open(self.path, mode="w", options={"movflags": "+faststart"})
        rate = Fraction(fps).limit_denominator(1000) if fps > 0 else Fraction(10)
        self.stream = None
        for codec in ("libx264", "h264", "mpeg4"):
            try:
                self.stream = self.container.add_stream(codec, rate=rate)
                break
            except Exception:  # noqa: BLE001 - codec not built in
                continue
        if self.stream is None:
            raise RuntimeError("no usable video encoder")
        self.stream.width = self.width
        self.stream.height = self.height
        self.stream.pix_fmt = "yuv420p"
        if self.stream.codec_context.name in ("libx264", "h264"):
            self.stream.options = {"preset": "veryfast", "crf": "26"}
        self.frames = 0

    def write(self, bgr: np.ndarray) -> None:
        import av

        if bgr.shape[1] != self.width or bgr.shape[0] != self.height:
            bgr = bgr[: self.height, : self.width]
        frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(bgr), format="bgr24")
        for packet in self.stream.encode(frame):
            self.container.mux(packet)
        self.frames += 1

    def close(self) -> None:
        try:
            for packet in self.stream.encode():
                self.container.mux(packet)
        finally:
            self.container.close()
