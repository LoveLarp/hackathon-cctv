from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ENGINE", "fake")

from api.fake_engine import FakeEngine  # noqa: E402
from api.main import create_app  # noqa: E402

from tests.api.helpers import ADMIN, Api  # noqa: E402
from tests.api.stub_module import StubModule  # noqa: E402


@pytest.fixture
def stub():
    return StubModule("yellow_line")


@pytest.fixture
def app(tmp_path, stub):
    return create_app(tmp_path / "data", testing=True, engine=FakeEngine(fast=True, max_fps=10),
                      module_factories={"yellow_line": lambda: stub, "parking": lambda: StubModule("parking")})


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def api(client) -> Api:
    r = client.post("/api/setup", json=ADMIN)
    assert r.status_code == 200, r.text
    return Api(client, r.json()["token"])
