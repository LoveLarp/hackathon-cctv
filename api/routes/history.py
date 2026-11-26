from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import Session, col, select

from engine.platedb import clean

from .. import dto
from ..auth import admin, viewer
from ..context import AppContext, get_ctx
from ..models import EventRow, SnapshotRow

router = APIRouter(prefix="/api", tags=["history"])


class PruneIn(BaseModel):
    older_than_days: float


@router.get("/live", dependencies=[Depends(viewer)])
def live(ctx: AppContext = Depends(get_ctx)):
    return ctx.runtime.live_snapshot()


def _filtered(q, camera_id, from_, to, plate, colour, body, zone_id, module, reason):
    if camera_id is not None:
        q = q.where(SnapshotRow.camera_id == camera_id)
    if from_ is not None:
        q = q.where(SnapshotRow.ts >= from_)
    if to is not None:
        q = q.where(SnapshotRow.ts <= to)
    if plate:
        q = q.where(col(SnapshotRow.plate).contains(clean(plate)))
    if colour:
        q = q.where(SnapshotRow.colour == colour)
    if body:
        q = q.where(SnapshotRow.body == body)
    if zone_id is not None:
        q = q.where(SnapshotRow.zone_id == zone_id)
    if module:
        q = q.where(SnapshotRow.module == module)
    if reason:
        q = q.where(SnapshotRow.reason == reason)
    return q


@router.get("/history", dependencies=[Depends(viewer)])
def history(camera_id: int | None = None, from_: float | None = Query(None, alias="from"), to: float | None = None,
             plate: str | None = None, colour: str | None = None, body: str | None = None,
             zone_id: int | None = None, module: str | None = None, reason: str | None = None,
             limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0), ctx: AppContext = Depends(get_ctx)):
    args = (camera_id, from_, to, plate, colour, body, zone_id, module, reason)
    with Session(ctx.db) as s:
        total = s.exec(_filtered(select(func.count()).select_from(SnapshotRow), *args)).one()
        rows = s.exec(_filtered(select(SnapshotRow), *args).order_by(col(SnapshotRow.ts).desc(), col(SnapshotRow.id).desc())
                      .offset(offset).limit(limit)).all()
    return {"items": [dto.snapshot_dto(r) for r in rows], "total": total}


@router.get("/history/timeline", dependencies=[Depends(viewer)])
def timeline(from_: float = Query(..., alias="from"), to: float = Query(...), camera_id: int | None = None,
             bucket: int = Query(60, ge=1), ctx: AppContext = Depends(get_ctx)):
    if to <= from_:
        return []
    # keep the series bounded: widen the bucket if the range would need more than 5000 points
    span = to - from_
    if span / bucket > 5000:
        bucket = int(span / 5000) + 1
    b = func.cast((SnapshotRow.ts - from_) / bucket, type_=_int())
    q = select(b, func.count()).where(SnapshotRow.ts >= from_, SnapshotRow.ts < to)
    if camera_id is not None:
        q = q.where(SnapshotRow.camera_id == camera_id)
    with Session(ctx.db) as s:
        counts = {int(k): int(n) for k, n in s.exec(q.group_by(b)).all()}
    n = int(span // bucket) + (1 if span % bucket else 0)
    return [{"ts": from_ + i * bucket, "count": counts.get(i, 0)} for i in range(n)]


def _int():
    from sqlalchemy import Integer
    return Integer


@router.get("/snapshots/{sid}/{kind}.jpg", dependencies=[Depends(viewer)])
def snapshot_file(sid: int, kind: str, ctx: AppContext = Depends(get_ctx)):
    if kind not in ("frame", "car", "plate"):
        raise HTTPException(404, "unknown image kind")
    with Session(ctx.db) as s:
        row = s.get(SnapshotRow, sid)
    if row is None:
        raise HTTPException(404, "snapshot not found")
    rel = {"frame": row.frame_path, "car": row.car_path, "plate": row.plate_path}[kind]
    path = (ctx.data_dir / rel) if rel else None
    if path is None or not path.exists():
        raise HTTPException(404, f"no {kind} image for this snapshot")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/snapshots/{sid}", dependencies=[Depends(viewer)])
def snapshot_meta(sid: int, ctx: AppContext = Depends(get_ctx)):
    with Session(ctx.db) as s:
        row = s.get(SnapshotRow, sid)
    if row is None:
        raise HTTPException(404, "snapshot not found")
    return dto.snapshot_dto(row)


@router.post("/history/prune", dependencies=[Depends(admin)])
def prune(body: PruneIn, ctx: AppContext = Depends(get_ctx)):
    if body.older_than_days < 0:
        raise HTTPException(422, "older_than_days must be ≥ 0")
    return {"deleted": ctx.runtime.prune(body.older_than_days)}


@router.get("/events", dependencies=[Depends(viewer)])
def events(type: str | None = None, camera_id: int | None = None, module: str | None = None,
           from_: float | None = Query(None, alias="from"), to: float | None = None, plate: str | None = None,
           limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0), ctx: AppContext = Depends(get_ctx)):
    q = select(EventRow)
    cq = select(func.count()).select_from(EventRow)
    conds = []
    if type:
        conds.append(EventRow.type == type)
    if camera_id is not None:
        conds.append(EventRow.camera_id == camera_id)
    if module:
        conds.append(EventRow.module == module)
    if from_ is not None:
        conds.append(EventRow.ts >= from_)
    if to is not None:
        conds.append(EventRow.ts <= to)
    if plate:
        conds.append(col(EventRow.plate).contains(clean(plate)))
    for c in conds:
        q, cq = q.where(c), cq.where(c)
    with Session(ctx.db) as s:
        total = s.exec(cq).one()
        rows = s.exec(q.order_by(col(EventRow.ts).desc()).offset(offset).limit(limit)).all()
    return {"items": [dto.event_row_dto(r) for r in rows], "total": total}
