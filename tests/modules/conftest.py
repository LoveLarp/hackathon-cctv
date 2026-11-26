import pytest

from mod_fixtures import FakeServices


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()
