"""Parking HTTP API through FastAPI's TestClient."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mod_fixtures import FakeServices
from test_pk_module import SPACE_CAM, empty, make_module, park

ALM = ZoneInfo("Asia/Almaty")
T0 = datetime(2026, 11, 26, 10, 0, tzinfo=ALM).timestamp()

DTO_KEYS = {"id", "cls", "body", "colour", "space_zone_id", "space_label", "camera_id",
            "entry_ts", "exit_ts", "duration_s", "state", "category", "amount_kzt", "entry_snapshot_id",
            "exit_snapshot_id", "space_snapshot_id", "track_id", "closed_by"}


@pytest.fixture
def ctx(services: FakeServices):
    m = make_module(services)
    app = FastAPI()
    app.include_router(m.router(), prefix="/api/parking")
    services.clock = T0 + 7200
    return m, TestClient(app), services


def closed_session(m, start, minutes):
    park(m, start, start + minutes * 60, step=30)
    empty(m, start + minutes * 60, start + minutes * 60 + 12)


def test_sessions_list_shape_and_filters(ctx):
    m, c, _ = ctx
    closed_session(m, T0, 61)                         # last seen at +60:30 → 61 started minutes
    park(m, T0 + 4000, T0 + 4020)
    r = c.get("/api/parking/sessions")
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list) and len(items) == 2
    assert set(items[0]) == DTO_KEYS
    assert items[0]["state"] == "billable" and "plate" not in items[0] and "global_id" not in items[0]
    assert items[1]["state"] == "closed" and items[1]["amount_kzt"] == 204
    assert [s["state"] for s in c.get("/api/parking/sessions", params={"state": "closed"}).json()] == ["closed"]
    assert len(c.get("/api/parking/sessions", params={"state": "billable"}).json()) == 1
    assert len(c.get("/api/parking/sessions", params={"from": T0 + 100}).json()) == 1


def test_sessions_filter_by_camera_and_space_and_photo_fields(ctx):
    m, c, s = ctx
    closed_session(m, T0, 30)
    park(m, T0 + 4000, T0 + 4020)
    items = c.get("/api/parking/sessions", params={"camera_id": SPACE_CAM, "space_zone_id": 30}).json()
    assert len(items) == 2 and all(x["space_zone_id"] == 30 for x in items)
    assert c.get("/api/parking/sessions", params={"camera_id": SPACE_CAM + 100}).json() == []
    assert c.get("/api/parking/sessions", params={"space_zone_id": 31}).json() == []
    assert len(c.get("/api/parking/sessions", params={"space_zone_id": 30, "limit": 1}).json()) == 1
    closed, open_ = items[1], items[0]
    # the space photo is the snapshot taken with the occupying track, so it carries the car crop
    assert closed["space_snapshot_id"] and closed["space_snapshot_id"] == closed["entry_snapshot_id"]
    snap = s.snapshots[closed["space_snapshot_id"] - 1]
    assert snap[1] == closed["track_id"] == 1 and snap[3] == "space_occupied"
    assert closed["closed_by"] == "space" and open_["closed_by"] is None


def test_get_session_and_404(ctx):
    m, c, _ = ctx
    park(m, T0, T0 + 20)
    assert c.get("/api/parking/sessions/1").json()["id"] == 1
    assert c.get("/api/parking/sessions/99").status_code == 404


def test_plate_endpoint_is_gone(ctx):
    m, c, s = ctx
    park(m, T0, T0 + 20)
    assert c.put("/api/parking/sessions/1/plate", json={"plate": "321XYZ05"}).status_code in (404, 405)


def test_category_edit(ctx):
    m, c, s = ctx
    park(m, T0, T0 + 20)
    s.clock = T0 + 7200
    assert c.get("/api/parking/categories").json()["items"][:2] == ["taxi", "route"]
    assert c.put("/api/parking/sessions/1/category", json={"category": "nope"}).status_code == 422
    assert c.put("/api/parking/sessions/9/category", json={"category": "taxi"}).status_code == 404
    r = c.put("/api/parking/sessions/1/category", json={"category": "Subscriber"}).json()
    assert r["category"] == "subscriber" and r["amount_kzt"] == 0 and set(r) == DTO_KEYS
    r = c.put("/api/parking/sessions/1/category", json={"category": "resident"}).json()
    assert r["category"] == "resident" and r["amount_kzt"] == 200      # 2 h = 400, multiplier 0.5
    assert c.put("/api/parking/sessions/1/category", json={"category": None}).json()["category"] is None
    empty(m, T0 + 20, T0 + 40)        # the space frees: the closed session keeps its category-aware amount
    c.put("/api/parking/sessions/1/category", json={"category": "subscriber"})
    assert c.get("/api/parking/sessions/1").json()["amount_kzt"] == 0


def test_manual_close(ctx):
    m, c, s = ctx
    park(m, T0, T0 + 20)
    s.clock = T0 + 3600
    r = c.post("/api/parking/sessions/1/close").json()
    assert r["state"] == "closed" and r["exit_ts"] == T0 + 3600 and r["amount_kzt"] == 200
    assert s.reasons()[-1] == "manual"
    assert c.post("/api/parking/sessions/42/close").status_code == 404
    # the car is still there: no second session opens while it stays
    park(m, T0 + 20, T0 + 60, still_since=T0)
    assert len(c.get("/api/parking/sessions").json()) == 1


def test_occupancy(ctx):
    m, c, _ = ctx
    park(m, T0, T0 + 20)
    occ = c.get("/api/parking/occupancy").json()
    assert (occ["total"], occ["occupied"], occ["free"]) == (2, 1, 1)
    [cam] = occ["by_camera"]
    assert cam["camera_id"] == SPACE_CAM
    sp = {x["zone_id"]: x for x in cam["spaces"]}
    assert sp[30] == {"zone_id": 30, "label": "A-01", "tag": "regular", "state": "occupied", "session_id": 1}
    assert sp[31]["state"] == "free" and sp[31]["tag"] == "disabled" and sp[31]["session_id"] is None


def test_occupancy_uses_platform_camera_list(ctx):
    m, c, s = ctx
    s.camera_ids = lambda module: [SPACE_CAM]          # optional Services extension
    occ = c.get("/api/parking/occupancy").json()
    assert occ["total"] == 2 and occ["occupied"] == 0


def test_tariff_roundtrip(ctx):
    m, c, _ = ctx
    t = c.get("/api/parking/tariff").json()
    assert t["grace_min"] == 15 and t["tz"] == "Asia/Almaty" and t["category_rules"]["resident"] == 0.5
    t.update(day_rate=300, unit="started_hour")
    r = c.put("/api/parking/tariff", json=t)
    assert r.status_code == 200 and r.json()["day_rate"] == 300
    assert c.get("/api/parking/tariff").json()["unit"] == "started_hour"
    assert c.put("/api/parking/tariff", json={**t, "night_to": "7am"}).status_code == 422
    assert c.put("/api/parking/tariff", json={**t, "unit": "week"}).status_code == 422
    # persisted for the next start
    m2 = type(m)()
    m.services.settings["_db_engine"] = m.engine
    m2.start(m.services)
    assert m2.tariff["day_rate"] == 300


def test_tariff_change_affects_open_not_closed(ctx):
    m, c, s = ctx
    closed_session(m, T0, 61)
    park(m, T0 + 4000, T0 + 4020)
    t = c.get("/api/parking/tariff").json()
    c.put("/api/parking/tariff", json={**t, "day_rate": 0, "night_rate": 0})
    items = {i["state"]: i for i in c.get("/api/parking/sessions").json()}
    assert items["closed"]["amount_kzt"] == 204
    assert items["billable"]["amount_kzt"] == 0


def test_revenue_buckets(ctx):
    m, c, s = ctx
    closed_session(m, T0, 61)                          # 204 ₸, closes on Nov 26
    closed_session(m, T0 + 86400, 121)   # 2 h 0:30 → 121 min → 404 ₸, Nov 27
    day0 = datetime(2026, 11, 26, tzinfo=ALM).timestamp()
    r = c.get("/api/parking/revenue", params={"from": day0, "to": day0 + 3 * 86400, "bucket": "day"}).json()
    assert [b["ts"] for b in r] == [day0, day0 + 86400, day0 + 2 * 86400]
    assert [(b["amount_kzt"], b["sessions"]) for b in r] == [(204, 1), (404, 1), (0, 0)]
    h = c.get("/api/parking/revenue", params={"from": T0, "to": T0 + 3 * 3600, "bucket": "hour"}).json()
    assert len(h) == 3 and h[1]["amount_kzt"] == 204
    assert c.get("/api/parking/revenue", params={"bucket": "week"}).status_code == 422


def test_csv_export(ctx):
    m, c, _ = ctx
    closed_session(m, T0, 61)
    r = c.get("/api/parking/sessions/export.csv", params={"lang": "kk"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.content.decode("utf-8-sig").strip().splitlines()
    assert len(lines) == 2 and "Нөмір" not in lines[0]
    assert "26.11.2026 10:00:00" in lines[1] and lines[1].endswith(",204")


@pytest.mark.parametrize("lang", ["kk", "ru", "en"])
def test_receipt_pdf(ctx, lang):
    m, c, _ = ctx
    closed_session(m, T0, 61)
    r = c.get("/api/parking/sessions/1/receipt.pdf", params={"lang": lang})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 5000


def test_receipt_pdf_open_session_and_404(ctx):
    m, c, s = ctx
    park(m, T0, T0 + 20)
    m.set_category(1, "resident")
    assert c.get("/api/parking/sessions/1/receipt.pdf").content.startswith(b"%PDF")
    assert c.get("/api/parking/sessions/9/receipt.pdf").status_code == 404
