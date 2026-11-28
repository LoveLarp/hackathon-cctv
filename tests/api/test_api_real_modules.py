"""Boot the platform with the real Yellow Line and Parking modules (discovered from modules/)."""
import pytest
from fastapi.testclient import TestClient

from api.fake_engine import FakeEngine
from api.main import create_app
from tests.api.helpers import ADMIN, CAMERA, Api, wait_for


@pytest.fixture
def real(tmp_path):
    app = create_app(tmp_path / "data", testing=True, engine=FakeEngine(fast=True, max_fps=8))
    with TestClient(app) as c:
        token = c.post("/api/setup", json=ADMIN).json()["token"]
        yield Api(c, token)


def test_real_modules_load_and_respond(real):
    api = real
    rt = api.ctx.runtime
    assert set(rt.modules) == {"yellow_line", "parking"}
    r = api.get("/api/yellow_line/violations")
    assert r.status_code == 200, r.text
    assert set(r.json()) >= {"items", "total"}
    occ = api.get("/api/parking/occupancy")
    assert occ.status_code == 200, occ.text
    assert set(occ.json()) >= {"total", "occupied", "free", "by_camera"}
    sessions = api.get("/api/parking/sessions")
    assert sessions.status_code == 200 and isinstance(sessions.json(), list)
    assert api.get("/api/parking/tariff").json()["grace_min"] == 15
    assert api.get("/api/yellow_line/stats", params={"from": 0, "to": 2e9}).status_code == 200
    # Services extras the modules rely on
    svc = rt.services["parking"]
    assert svc.setting("_db_engine") is api.ctx.db
    assert svc.setting("yl")["grace_1_4"] == 60 and svc.setting("yl.grace_1_4") == 60
    assert svc.snapshot_image(12345, "frame") is None
    # downloads take ?token=
    anon = api.as_(None)
    assert anon.get("/api/yellow_line/violations/export.csv").status_code == 401
    assert anon.get(f"/api/yellow_line/violations/export.csv?token={api.token}").status_code == 200
    assert anon.get(f"/api/parking/sessions/export.csv?token={api.token}").status_code == 200


def test_real_modules_on_live_fake_engine(real):
    api = real
    api.ctx.settings.set("pk.occupy_s", 1)
    api.ctx.settings.set("pk.free_s", 1)
    cam = api.post("/api/cameras", json={**CAMERA, "modules": ["yellow_line", "parking"]}).json()
    assert api.ctx.runtime.services["parking"].camera_ids("parking") == [cam["id"]]
    zones = [
        {"id": 0, "camera_id": 0, "kind": "space", "label": f"P{i}",
         "polygon": [[100 + i * 200, 300], [260 + i * 200, 300], [260 + i * 200, 460], [100 + i * 200, 460]],
         "params": {"tag": "regular"}} for i in range(3)
    ] + [{"id": 0, "camera_id": 0, "kind": "yellow_1_4", "label": "Kerb",
          "polygon": [[0, 480], [960, 480], [960, 540], [0, 540]], "params": {"grace_s": 5}}]
    assert api.put(f"/api/cameras/{cam['id']}/zones", json=zones).status_code == 200

    def occupied():
        o = api.get("/api/parking/occupancy").json()
        return o["occupied"] > 0 and o

    occ = wait_for(occupied, timeout=30, step=0.3)
    assert occ and occ["total"] == 3, occ
    sessions = wait_for(lambda: api.get("/api/parking/sessions").json(), timeout=10)
    assert sessions and sessions[0]["entry_snapshot_id"]
    # the entry photo is a real file reachable with ?token=
    snap = sessions[0]["entry_snapshot_id"]
    assert api.as_(None).get(f"/api/snapshots/{snap}/frame.jpg?token={api.token}").status_code == 200
    # manual close works without an engine frame being passed in (snapshot(update=None))
    sid = sessions[0]["id"]
    r = api.post(f"/api/parking/sessions/{sid}/close")
    assert r.status_code == 200, r.text
    closed = api.get(f"/api/parking/sessions/{sid}").json()
    assert closed["state"] == "closed" and closed["exit_snapshot_id"]
    assert api.as_(None).get(f"/api/parking/sessions/{sid}/receipt.pdf?token={api.token}&lang=ru").content[:4] == b"%PDF"
    r = api.put(f"/api/parking/sessions/{sid}/category", json={"category": "resident"})
    assert r.status_code == 200 and r.json()["category"] == "resident", r.text
    assert api.get(f"/api/parking/sessions/{sid}").json()["category"] == "resident"
    assert "plate" not in closed and "global_id" not in closed
    types = {e["type"] for e in api.get("/api/events", params={"limit": 200}).json()["items"]}
    assert {"space_occupied", "session_open", "session_close"} <= types
    assert all("plate" not in e for e in api.get("/api/events", params={"limit": 20}).json()["items"])
