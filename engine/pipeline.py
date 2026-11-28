"""Per-camera processing chain shared by live cameras and the testing runner:

    ROI crop → detector → ByteTrack → plates (every K frames) → attributes (once) → linker → TrackUpdate
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from engine.attributes import AttributeManager
from engine.detector import Detector, merge_duplicates, plausible
from engine.geometry import bbox_union, in_boundary
from engine.linker import Linker
from engine.plates import PlateManager, PlateReader
from engine.tracker import CameraTracker, MotionParams
from engine.types import Frame, TrackUpdate, Zone

log = logging.getLogger(__name__)


@dataclass
class PipelineOptions:
    infer_size: int = 640
    roi: bool = True                 # crop detection to the union of zone boxes
    roi_pad_frac: float = 0.12       # padding around the zone union, as a fraction of frame size
    roi_max_frac: float = 0.75       # if the ROI covers more of the frame than this, use the full frame
    boundary: bool = True            # drop detections whose anchor is outside the `boundary` zone(s)
    boundary_tol_frac: float = 0.025  # anchor may sit this far (fraction of the long side) outside the edge
    boundary_pad_frac: float = 0.05  # ROI padding around the boundary (box tops stick out above the anchor)
    plates: bool = True
    plate_every_k: int = 3
    attributes: bool = True
    clip_sync: bool = False
    clock_scale: float = 1.0         # testing mode: frame.ts runs `speedup` times faster than motion
    lost_s: float = 4.0              # a track missing longer than this (media seconds) ends


def boundary_polys(zones: list[Zone]) -> list[list[tuple[float, float]]]:
    """Polygons of the camera's `boundary` ("analysis area") zones; empty when none is drawn."""
    return [list(z.polygon) for z in zones if z.kind == "boundary" and len(z.polygon) >= 3]


def mask_detections(dets: list, polys: list, frame_wh: tuple[int, int], tol_frac: float = 0.025) -> list:
    """Keep only detections whose anchor (bottom-centre) is inside one of `polys` (or within
    `tol_frac` of the long side of its edge). No polygons = no masking."""
    if not polys:
        return dets
    tol = tol_frac * max(frame_wh)
    return [d for d in dets if in_boundary(((d.bbox[0] + d.bbox[2]) / 2, d.bbox[3]), polys, tol)]


def roi_for(zones: list[Zone], frame_wh: tuple[int, int], pad_frac: float = 0.12,
            max_frac: float = 0.75, boundary_pad_frac: float = 0.05) -> tuple[float, float, float, float] | None:
    """Detection window = padded union of the camera's zone boxes, or None for the full frame.
    With a `boundary` zone drawn the window is the boundary's box (its anchors are all that count),
    with a smaller pad; other zones are covered by the boundary or are ignored by the mask anyway."""
    if not zones:
        return None
    W, H = frame_wh
    bnd = boundary_polys(zones)
    if bnd:
        zones = [Zone(id=0, camera_id=0, kind="boundary", label="", polygon=p) for p in bnd]
        pad_frac = boundary_pad_frac
    pad = pad_frac * max(W, H)
    polys = []
    for z in zones:
        if z.kind == "gate" and len(z.polygon) >= 2:
            # a gate is a line: a car crossing it is much taller than the normal pad, so give the
            # line a band of a quarter frame on each side or its boxes get cut at the ROI edge
            ext = max(0.0, 0.25 * max(W, H) - pad)
            polys.append([(x + dx, y + dy) for x, y in z.polygon for dx in (-ext, ext) for dy in (-ext, ext)])
        else:
            polys.append(z.polygon)
    box = bbox_union(polys, pad=pad, clamp=(W, H))
    if box is None:
        return None
    x1, y1, x2, y2 = box
    if (x2 - x1) * (y2 - y1) > max_frac * W * H:
        return None
    # vehicles are tall near the bottom: extend upward by half a pad so box tops are not cut
    y1 = max(0.0, y1 - pad * 0.5)
    return (int(x1), int(y1), int(x2), int(y2))


class CameraPipeline:
    def __init__(self, camera_id: int, detector: Detector | None = None, linker: Linker | None = None,
                 options: PipelineOptions | None = None, plate_reader: PlateReader | None = None,
                 motion: MotionParams | None = None):
        self.camera_id = camera_id
        self.opts = options or PipelineOptions()
        self.detector = detector or Detector.shared()
        self.linker = linker
        self.tracker = CameraTracker(camera_id, lost_s=self.opts.lost_s, motion=motion)
        self.plates = PlateManager(plate_reader, every_k=self.opts.plate_every_k) if self.opts.plates else None
        self.attrs = AttributeManager(sync=self.opts.clip_sync) if self.opts.attributes else None
        self.last_roi = None
        self.timings: dict[str, float] = {}

    def process(self, frame: Frame, zones: list[Zone] | None = None) -> TrackUpdate:
        t0 = time.perf_counter()
        img = frame.image
        H, W = img.shape[:2]
        zones = zones or []
        roi = roi_for(zones, (W, H), self.opts.roi_pad_frac, self.opts.roi_max_frac,
                      self.opts.boundary_pad_frac if self.opts.boundary else self.opts.roi_pad_frac) if self.opts.roi else None
        self.last_roi = roi
        if roi is not None:
            x1, y1, x2, y2 = roi
            dets = self.detector.detect(img[y1:y2, x1:x2], size=self.opts.infer_size, offset=(x1, y1), clip=(W, H))
        else:
            dets = self.detector.detect(img, size=self.opts.infer_size)
        dets = [d for d in dets if plausible(d, (W, H))]
        if self.opts.boundary:
            dets = mask_detections(dets, boundary_polys(zones), (W, H), self.opts.boundary_tol_frac)
        dets = merge_duplicates(dets)
        t1 = time.perf_counter()
        tracks, ended = self.tracker.update(frame, dets, clock_scale=self.opts.clock_scale)
        t2 = time.perf_counter()
        if self.plates is not None:
            if self.tracker.reacquired:
                self.plates.reverify(self.tracker.reacquired)
            self.plates.process(img, [t for t in tracks if t.last_ts == frame.ts], frame.seq)
            for t in tracks:
                if t.plate is None and t.track_id in self.plates.voters:
                    t.plate = self.plates.voters[t.track_id].best()
        t3 = time.perf_counter()
        if self.attrs is not None:
            self.attrs.process(img, [t for t in tracks if t.last_ts == frame.ts])
            self.attrs.finish_ended(ended)
        if self.linker is not None:
            for t in tracks:
                self.linker.assign(t)
        if self.plates is not None and ended:
            self.plates.forget([t.track_id for t in ended])
        t4 = time.perf_counter()
        self.timings = {"detect_ms": (t1 - t0) * 1000, "track_ms": (t2 - t1) * 1000,
                        "plates_ms": (t3 - t2) * 1000, "attrs_ms": (t4 - t3) * 1000, "total_ms": (t4 - t0) * 1000}
        return TrackUpdate(frame=frame, tracks=tracks, ended=ended)

    def reset(self) -> list:
        return self.tracker.reset()
