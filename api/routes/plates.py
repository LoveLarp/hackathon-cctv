from __future__ import annotations

import csv
import io
import json
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, col, or_, select

from engine import platedb

from ..auth import operator, viewer
from ..context import AppContext, get_ctx
from ..locale import t as tr
from ..models import Plate

router = APIRouter(prefix="/api/plates", tags=["plates"])
MAX_UPLOAD = 10 * 1024 * 1024


class PlateIn(BaseModel):
    plate: str
    owner: str = ""
    category: str = "subscriber"
    valid_from: str | None = None
    valid_to: str | None = None
    note: str = ""


def _dto(p: Plate) -> dict:
    return {"id": p.id, "plate": p.plate, "owner": p.owner, "category": p.category, "valid_from": p.valid_from,
            "valid_to": p.valid_to, "note": p.note}


def _clean_in(body: PlateIn) -> dict:
    plate = platedb.normalize(body.plate)
    if not platedb.is_valid(plate):
        raise HTTPException(422, f"invalid plate: {body.plate}")
    if body.category not in platedb.CATEGORIES:
        raise HTTPException(422, f"unknown category: {body.category}")
    try:
        vf = platedb.parse_date(body.valid_from)
        vt = platedb.parse_date(body.valid_to)
    except ValueError as e:
        raise HTTPException(422, f"bad date: {e}") from None
    if vf and vt and vt < vf:
        raise HTTPException(422, "valid_to is before valid_from")
    return {"plate": plate, "owner": body.owner.strip(), "category": body.category, "valid_from": vf,
            "valid_to": vt, "note": body.note.strip()}


@router.get("", dependencies=[Depends(viewer)])
def list_plates(q: str | None = None, category: str | None = None, ctx: AppContext = Depends(get_ctx)):
    stmt = select(Plate)
    if category:
        stmt = stmt.where(Plate.category == category)
    if q:
        needle = q.strip()
        cleaned = platedb.clean(needle)
        conds = [col(Plate.owner).icontains(needle), col(Plate.note).icontains(needle)]
        if cleaned:
            conds.append(col(Plate.plate).contains(cleaned))
        stmt = stmt.where(or_(*conds))
    with Session(ctx.db) as s:
        return [_dto(p) for p in s.exec(stmt.order_by(Plate.plate)).all()]


@router.post("", dependencies=[Depends(operator)], status_code=201)
def create_plate(body: PlateIn, ctx: AppContext = Depends(get_ctx)):
    data = _clean_in(body)
    with Session(ctx.db) as s:
        if s.exec(select(Plate).where(Plate.plate == data["plate"])).first():
            raise HTTPException(409, f"{data['plate']} is already in the database")
        p = Plate(**data)
        s.add(p)
        s.commit()
        s.refresh(p)
    ctx.refresh_plates()
    return _dto(p)


@router.put("/{pid}", dependencies=[Depends(operator)])
def update_plate(pid: int, body: PlateIn, ctx: AppContext = Depends(get_ctx)):
    data = _clean_in(body)
    with Session(ctx.db) as s:
        p = s.get(Plate, pid)
        if p is None:
            raise HTTPException(404, "plate entry not found")
        other = s.exec(select(Plate).where(Plate.plate == data["plate"], Plate.id != pid)).first()
        if other:
            raise HTTPException(409, f"{data['plate']} is already in the database")
        for k, v in data.items():
            setattr(p, k, v)
        p.updated_ts = time.time()
        s.add(p)
        s.commit()
        s.refresh(p)
    ctx.refresh_plates()
    return _dto(p)


@router.delete("/{pid}", dependencies=[Depends(operator)], status_code=204)
def delete_plate(pid: int, ctx: AppContext = Depends(get_ctx)):
    with Session(ctx.db) as s:
        p = s.get(Plate, pid)
        if p is None:
            raise HTTPException(404, "plate entry not found")
        s.delete(p)
        s.commit()
    ctx.refresh_plates()
    return Response(status_code=204)


async def _read_table(file: UploadFile) -> list[list[str]]:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "the file is larger than 10 MB")
    try:
        rows = platedb.parse_table(data, file.filename or "")
    except Exception as e:  # noqa: BLE001 - corrupt xlsx etc.
        raise HTTPException(422, f"cannot read the file: {e.__class__.__name__}") from None
    if len(rows) < 1:
        raise HTTPException(422, "the file has no rows")
    return rows


@router.post("/import/preview", dependencies=[Depends(operator)])
async def import_preview(file: UploadFile = File(...)):
    rows = await _read_table(file)
    columns = [c or f"#{i + 1}" for i, c in enumerate(rows[0])]
    mapping = platedb.suggest_mapping(columns)
    if mapping.get("plate") is None:
        # no header word matched: pick the column whose values look most like plates
        best, score = None, 0
        for i, c in enumerate(columns):
            n = sum(1 for r in rows[1:21] if i < len(r) and platedb.is_valid(platedb.normalize(r[i])))
            if n > score and c not in mapping.values():
                best, score = c, n
        mapping["plate"] = best
    return {"columns": columns, "sample_rows": [[str(c) for c in r] for r in rows[1:9]],
            "suggested_mapping": mapping}


@router.post("/import", dependencies=[Depends(operator)])
async def import_plates(file: UploadFile = File(...), mapping: str = Form("{}"), ctx: AppContext = Depends(get_ctx)):
    try:
        m = json.loads(mapping or "{}")
        if not isinstance(m, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "mapping must be a JSON object") from None
    rows = await _read_table(file)
    rows[0] = [c or f"#{i + 1}" for i, c in enumerate(rows[0])]
    res = platedb.prepare_import(rows, m)
    inserted = updated = 0
    with ctx.plates_lock, Session(ctx.db) as s:
        existing = {p.plate: p for p in s.exec(select(Plate)).all()}
        for e in res.entries:
            e = {k: v for k, v in e.items() if k != "row"}
            p = existing.get(e["plate"])
            if p is None:
                s.add(Plate(**e))
                inserted += 1
            else:
                for k in ("owner", "valid_from", "valid_to", "note"):
                    if e[k]:
                        setattr(p, k, e[k])
                p.category = e["category"]
                p.updated_ts = time.time()
                s.add(p)
                updated += 1
        s.commit()
    ctx.refresh_plates()
    return {"inserted": inserted, "updated": updated, "merged": res.merged, "errors": res.errors}


@router.get("/export.csv", dependencies=[Depends(viewer)])
def export_csv(lang: str = "kk", category: str | None = None, ctx: AppContext = Depends(get_ctx)):
    stmt = select(Plate).order_by(Plate.plate)
    if category:
        stmt = stmt.where(Plate.category == category)
    with Session(ctx.db) as s:
        rows = s.exec(stmt).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([tr(lang, f"export.{f}") for f in platedb.FIELDS])
    for p in rows:
        w.writerow([p.plate, p.owner, p.category, _dmy(p.valid_from), _dmy(p.valid_to), p.note])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="plates.csv"'})


def _dmy(iso: str | None) -> str:
    if not iso:
        return ""
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"
