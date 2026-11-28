import pytest
from fastapi.testclient import TestClient

from api.fake_engine import FakeEngine
from api.main import create_app
from tests.api.helpers import ADMIN, add_camera, wait_for


def test_settings_roundtrip(api):
    s = api.get("/api/settings").json()
    assert s["mrp_kzt"] == 4325 and s["engine"]["workers"] == 2 and "yl" not in s
    r = api.put("/api/settings", json={**s, "mrp_kzt": 4500, "engine": {"workers": 3}})
    assert r.status_code == 200
    s2 = r.json()
    assert s2["mrp_kzt"] == 4500 and s2["engine"] == {**s["engine"], "workers": 3}
    assert api.get("/api/parking/ping").json()["mrp"] == 4500
    assert api.ctx.runtime.services["parking"].setting("engine.workers") == 3
    assert api.put("/api/settings", json={"language_default": "de"}).status_code == 422
    assert api.put("/api/settings", json={"modules_enabled": ["x"]}).status_code == 422
    assert api.put("/api/settings", json={"modules_enabled": ["yellow_line"]}).status_code == 422


def test_module_switch_stops_updates(api, stub):
    api.put("/api/settings", json={"modules_enabled": []})
    add_camera(api)
    import time
    time.sleep(0.6)
    assert stub.updates == 0
    api.put("/api/settings", json={"modules_enabled": ["parking"]})
    assert wait_for(lambda: stub.updates > 0)


def test_system_health_and_logs(api):
    add_camera(api)
    h = wait_for(lambda: (x := api.get("/api/system/health").json())["cameras"] and x)
    assert set(h) >= {"cpu_pct", "mem_mb", "workers", "cameras", "uptime_s"}
    assert h["engine"] == "fake" and h["workers"][0]["id"] == 0
    logs = api.get("/api/system/logs", params={"lines": 50}).json()
    assert isinstance(logs["lines"], list)
    mods = api.get("/api/modules").json()
    assert {m["name"]: m["loaded"] for m in mods} == {"parking": True}


def test_missing_modules_are_tolerated(tmp_path):
    def broken():
        raise RuntimeError("boom")

    app = create_app(tmp_path / "d", testing=True, engine=FakeEngine(fast=True),
                     module_factories={"parking": broken})
    with TestClient(app) as c:
        token = c.post("/api/setup", json=ADMIN).json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        assert c.get("/api/live", headers=h).json()["modules"] == {}
        assert c.get("/api/parking/ping", headers=h).status_code == 404


def test_discovery_of_real_module_packages():
    from api.runtime import discover_modules
    found = discover_modules(("does_not_exist",))
    assert found == {}


def test_state_survives_restart(tmp_path):
    def boot():
        return TestClient(create_app(tmp_path / "d", testing=True, engine=FakeEngine(fast=True), module_factories={}))

    with boot() as c:
        token = c.post("/api/setup", json=ADMIN).json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        cid = c.post("/api/cameras", headers=h, json={"name": "A", "url": "rtsp://x", "modules": ["parking"]}).json()["id"]
        c.put(f"/api/cameras/{cid}/zones", headers=h, json=[{"id": 0, "kind": "space", "label": "P1",
                                                             "polygon": [[0, 0], [9, 0], [9, 9]], "params": {}}])
    with boot() as c:
        h = {"Authorization": f"Bearer {token}"}      # same secret.key: tokens survive a restart
        assert c.get("/api/setup/status").json() == {"needs_setup": False}
        assert c.get("/api/cameras", headers=h).json()[0]["name"] == "A"
        assert c.app.state.ctx.runtime.zones_for(cid)[0].label == "P1"
        with c.app.state.ctx.db.connect() as conn:
            assert conn.exec_driver_sql("pragma journal_mode").scalar() == "wal"


@pytest.mark.parametrize("path", ["/", "/index.html", "/some/deep/route"])
def test_console_static_with_spa_fallback(tmp_path, path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>console</title>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    app = create_app(tmp_path / "d", testing=True, engine=FakeEngine(fast=True), module_factories={},
                     console_dir=dist)
    with TestClient(app) as c:
        r = c.get(path)
        assert r.status_code == 200 and "<title>console</title>" in r.text
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/api/nope").status_code == 404
        assert c.get("/api/setup/status").json() == {"needs_setup": True}


def test_plate_routes_are_gone(api):
    assert api.get("/api/plates").status_code == 404
    assert api.get("/api/plates/export.csv").status_code == 404
