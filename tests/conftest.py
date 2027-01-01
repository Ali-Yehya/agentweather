"""Shared by every test."""

import httpx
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
