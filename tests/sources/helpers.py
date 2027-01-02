"""Small tools for testing the source clients with saved answers."""

import json
from pathlib import Path

import httpx
import pandas as pd

from agentweather.config import load_city

FIXTURES = Path(__file__).parents[1] / "fixtures"
CITY = load_city()
KEY = "not-a-real-key"
START, END = pd.Timestamp("2027-01-01T05:00Z"), pd.Timestamp("2027-01-01T10:00Z")
HOURS = list(pd.date_range(START, END, freq="h"))


def saved(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def client_returning(answer, status: int = 200) -> httpx.Client:
    """A client whose every request gets this answer. The requests are kept in client.calls."""
    calls = []

    def handler(request):
        calls.append(request)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(status, json=answer)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.calls = calls
    return client
