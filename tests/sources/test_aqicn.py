"""AQICN: one live reading from a real sensor. The answers here are made up, not saved ones."""

import httpx
import pandas as pd
import pytest
from helpers import KEY, client_returning

from agentweather.sources import aqicn, fetch
from agentweather.sources.fetch import SourceError


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(fetch, "sleep", lambda seconds: None)


def answer(aqi=999, time="2027-01-01T15:40:00+05:00"):
    return {"status": "ok", "data": {"aqi": aqi, "time": {"iso": time}, "city": {"name": "x"}}}


def reading(body, status=200):
    return aqicn.fetch_reading(client_returning(body, status), KEY)


def test_a_reading_is_one_row_in_utc_at_the_hour_it_was_measured_in():
    table = reading(answer())

    assert list(table.columns) == ["event_time", "sensor_aqi"]
    assert table["event_time"].tolist() == [pd.Timestamp("2027-01-01T10:00Z")]
    assert table["sensor_aqi"].tolist() == [999]


def test_the_station_is_the_one_we_chose():
    client = client_returning(answer())

    aqicn.fetch_reading(client, KEY)

    url = client.calls[0].url
    assert (url.host, url.path) == ("api.waqi.info", "/feed/A401143/")
    assert dict(url.params) == {"token": KEY}


@pytest.mark.parametrize("status", ["nug", None, {"aqi": 987}, "error"])
def test_a_refused_answer_never_shows_a_reading(status):
    # The terms of AQICN don't allow its readings in our public logs.
    with pytest.raises(SourceError) as error:
        reading(answer(aqi=987) | {"status": status})

    assert "987" not in str(error.value)


@pytest.mark.parametrize(
    ("body", "status", "text"),
    [
        ({"status": "error", "data": f"Invalid key {KEY}"}, 200, "Invalid key"),
        ({"status": "error", "message": "Unknown station"}, 200, "Unknown station"),
        (answer(aqi="-"), 200, "no AQI"),
        (answer(aqi=True), 200, "AQICN"),
        (answer(time="soon"), 200, "AQICN"),
        (answer(time="2027-01-01T15:40:00"), 200, "timezone"),
        ({"status": "ok", "data": []}, 200, "AQICN"),
        ({}, 200, "AQICN"),
        ({}, 429, "HTTP 429"),
        (httpx.ReadTimeout("slow"), 200, "ReadTimeout"),
    ],
    ids=[
        "bad key",
        "no station",
        "no value",
        "true for a value",
        "bad time",
        "time without zone",
        "malformed",
        "empty",
        "rate limited",
        "timeout",
    ],
)
def test_a_bad_answer_is_an_error_without_the_key(monkeypatch, body, status, text):
    monkeypatch.setenv("AQICN_TOKEN", KEY)

    with pytest.raises(SourceError, match=text) as error:
        reading(body, status)

    assert KEY not in str(error.value)
