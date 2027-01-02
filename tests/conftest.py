"""Shared by every test."""

import httpx
import pixeltable_pgserver
import pytest

from agentweather.config import SECRET_NAMES


@pytest.fixture(autouse=True)
def no_live_calls(monkeypatch):
    """Tests use recorded answers. A test that tries to reach a real server fails at once."""

    def refuse(self, request):
        raise AssertionError(f"a test tried to call {request.url.host}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    for name in SECRET_NAMES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="session")
def postgres(tmp_path_factory):
    """The address of a real PostgreSQL server on this computer, which is deleted after the tests.

    A stand-in would only repeat what we believe about SQL, and that has hidden a mistake before.
    """
    folder = tmp_path_factory.mktemp("postgres")
    server = pixeltable_pgserver.get_server(folder, cleanup_mode="delete")
    yield server.get_uri()
    server.cleanup()
