"""HTTP API mounted at /api/parking (docs/contracts.md)."""
from __future__ import annotations

import bisect
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from modules.common.i18n import lang_of, tr
from modules.common.plates import is_valid, normalize
from modules.common.runtime import csv_bytes, fmt_dt, fmt_duration

from . import tariff as tariff_engine
from .models import PKSession
from .reports import receipt_pdf


class PlateBody(BaseModel):
    plate: str


class TariffBody(BaseModel):
    grace_min: float = 15
    charge_from: str = "arrival"
    unit: str = "hour"
    day_rate: float = 200
    night_rate: float = 100
    night_from: str = "22:00"
    night_to: str = "07:00"
    daily_cap: float = 2000
    category_rules: dict[str, float] = {}
    tz: str = "Asia/Almaty"


MAX_BUCKETS = 2000


def build_router(mod) -> APIRouter:
    r = APIRouter(tags=["parking"])

    def query_sessions(s: Session, state, from_, to, plate, limit, camera_id=None, space_zone_id=None) -> list[dict]:
        q = select(PKSession)
        if camera_id is not None:
            q = q.where(PKSession.camera_id == camera_id)
        if space_zone_id is not None:
            q = q.where(PKSession.space_zone_id == space_zone_id)
        if from_ is not None:
            q = q.where(PKSession.entry_ts >= from_)
        if to is not None:
            q = q.where(PKSession.entry_ts <= to)
        if plate:
            q = q.where(PKSession.plate.contains(normalize(plate)))
        if state == "closed":
            q = q.where(PKSession.exit_ts != None)  # noqa: E711
        elif state in ("grace", "billable"):
            q = q.where(PKSession.exit_ts == None)  # noqa: E711
        rows = s.exec(q.order_by(PKSession.entry_ts.desc()).limit(limit)).all()
        now = mod.services.now()
        out = [mod.dto(x, now) for x in rows]
        return [d for d in out if not state or d["state"] == state]

    def get_or_404(s: Session, sid: int) -> PKSession:
        x = s.get(PKSession, sid)
        if x is None:
            raise HTTPException(404, "session not found")
        return x

    @r.get("/sessions")
    def sessions(state: str | None = None, from_: float | None = Query(None, alias="from"),
                 to: float | None = None, plate: str | None = None, limit: int = Query(1000, ge=1, le=10000),
                 camera_id: int | None = None, space_zone_id: int | None = None):
        with Session(mod.engine) as s:
            return query_sessions(s, state, from_, to, plate, limit, camera_id, space_zone_id)

    @r.get("/sessions/export.csv")
    def export_csv(state: str | None = None, from_: float | None = Query(None, alias="from"),
                   to: float | None = None, plate: str | None = None, lang: str | None = None):
        lg = lang_of(lang)
        with Session(mod.engine) as s:
            items = query_sessions(s, state, from_, to, plate, 100000)
        header = ["id", tr(lg, "plate"), tr(lg, "camera"), tr(lg, "pk.space"), tr(lg, "pk.entry"),
                  tr(lg, "pk.exit"), tr(lg, "duration"), "duration_s", tr(lg, "category"),
                  tr(lg, "status"), tr(lg, "pk.amount") + " (₸)"]
        rows = [[d["id"], d["plate"], d["camera_id"], d["space_label"], fmt_dt(d["entry_ts"]),
                 fmt_dt(d["exit_ts"]) if d["exit_ts"] else "", fmt_duration(d["duration_s"]),
                 round(d["duration_s"]), d["category"] or "", tr(lg, f"enum.sstate.{d['state']}"),
                 d["amount_kzt"]] for d in items]
        return Response(csv_bytes(header, rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="parking-sessions.csv"'})

    @r.get("/sessions/{sid}")
    def session(sid: int):
        with Session(mod.engine) as s:
            return mod.dto(get_or_404(s, sid), mod.services.now())

    @r.put("/sessions/{sid}/plate")
    def set_plate(sid: int, body: PlateBody):
        p = normalize(body.plate)
        if not is_valid(p):
            raise HTTPException(422, f"invalid plate: {body.plate}")
        with mod._lock, Session(mod.engine) as s:
            x = get_or_404(s, sid)
            x.plate, x.plate_conf, x.plate_manual = p, 1.0, True
            x.category = mod.category(p)
            if x.exit_ts is not None:
                x.amount_kzt = tariff_engine.amount(mod.tariff, x.entry_ts, x.exit_ts, x.category)
            s.add(x)
            s.commit()
            s.refresh(x)
            return mod.dto(x, mod.services.now())

    @r.post("/sessions/{sid}/close")
    def close(sid: int):
        x = mod.manual_close(sid)
        if x is None:
            raise HTTPException(404, "session not found")
        return mod.dto(x, mod.services.now())

    @r.get("/sessions/{sid}/receipt.pdf")
    def receipt(sid: int, lang: str | None = None):
        with Session(mod.engine) as s:
            x = get_or_404(s, sid)
            pdf = receipt_pdf(mod, x, lang_of(lang))
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="receipt-{sid}.pdf"'})

    @r.get("/occupancy")
    def occupancy():
        by_camera = []
        for cid in mod.camera_ids():
            try:
                zones = [z for z in mod.services.zones(cid) if z.kind == "space"]
            except Exception:
                zones = []
            if not zones:
                continue
            spaces = []
            with mod._lock:
                for z in zones:
                    sp = mod._spaces.get((cid, z.id))
                    occ = bool(sp and sp.occupied)
                    spaces.append({"zone_id": z.id, "label": z.label, "tag": (z.params or {}).get("tag", "regular"),
                                   "state": "occupied" if occ else "free",
                                   "session_id": sp.session_id if occ else None})
            by_camera.append({"camera_id": cid, "spaces": spaces})
        total = sum(len(c["spaces"]) for c in by_camera)
        occupied = sum(1 for c in by_camera for sp in c["spaces"] if sp["state"] == "occupied")
        return {"total": total, "occupied": occupied, "free": total - occupied, "by_camera": by_camera}

    @r.get("/tariff")
    def get_tariff():
        return mod.tariff

    @r.put("/tariff")
    def put_tariff(body: TariffBody):
        try:
            return mod.set_tariff(body.model_dump())
        except (ValueError, KeyError) as e:
            raise HTTPException(422, str(e))

    @r.get("/revenue")
    def revenue(from_: float | None = Query(None, alias="from"), to: float | None = None,
                bucket: str = Query("day", pattern="^(day|hour)$")):
        now = mod.services.now()
        to = now if to is None else to
        from_ = to - 7 * 86400 if from_ is None else from_
        tz = ZoneInfo(mod.tariff.get("tz") or "Asia/Almaty")
        start = datetime.fromtimestamp(from_, tz)
        start = start.replace(minute=0, second=0, microsecond=0)
        if bucket == "day":
            start = start.replace(hour=0)
        step = timedelta(days=1) if bucket == "day" else timedelta(hours=1)
        edges: list[float] = []
        cur = start
        while cur.timestamp() < to and len(edges) < MAX_BUCKETS:
            edges.append(cur.timestamp())
            cur = (cur + step) if bucket == "hour" else datetime.combine(
                (cur + step).date(), cur.time(), tz)
        edges.append(cur.timestamp())
        with Session(mod.engine) as s:
            rows = s.exec(select(PKSession.exit_ts, PKSession.amount_kzt).where(
                PKSession.exit_ts != None, PKSession.exit_ts >= edges[0], PKSession.exit_ts < edges[-1],  # noqa: E711
            )).all()
        out = [{"ts": e, "amount_kzt": 0, "sessions": 0} for e in edges[:-1]]
        for ets, amt in rows:
            i = bisect.bisect_right(edges, ets) - 1
            if 0 <= i < len(out):
                out[i]["amount_kzt"] += int(amt or 0)
                out[i]["sessions"] += 1
        return out

    return r
