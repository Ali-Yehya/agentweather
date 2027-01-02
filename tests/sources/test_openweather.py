"""OpenWeather: pollutants with history, and current weather to fill gaps in live data."""

import httpx
import pandas as pd
import pytest
from helpers import CITY, END, HOURS, KEY, START, client_returning, saved

from agentweather.sources import fetch, openweather
from agentweather.sources.fetch import SourceError

POLLUTION, CURRENT = "openweather_pollution", "openweather_current"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(fetch, "sleep", lambda seconds: None)


def pollution(answer, status=200):
    return openweather.fetch_pollution(client_returning(answer, status), CITY, KEY, START, END)


def current(answer, status=200):
    return openweather.fetch_current(client_returning(answer, status), CITY, KEY)


def test_pollution_has_one_row_per_hour_in_utc():
    table = pollution(saved(POLLUTION))

    assert list(table["event_time"]) == HOURS
    assert str(table["event_time"].dt.tz) == "UTC"
    assert table.iloc[0].drop("event_time").to_dict() == {
        "pm2_5_ugm3": 53.75,
        "pm10_ugm3": 147.98,
        "no2_ugm3": 4,
        "o3_ugm3": 116.9,
        "so2_ugm3": 7.67,
        "co_ugm3": 330.52,
    }


def test_pollution_leaves_out_their_own_1_to_5_index():
    assert not any("aqi" in column for column in pollution(saved(POLLUTION)).columns)


def test_pollution_asks_its_history_about_our_city_and_hours():
    client = client_returning(saved(POLLUTION))

    openweather.fetch_pollution(client, CITY, KEY, START, END)

    url = client.calls[0].url
    assert (url.host, url.path) == ("api.openweathermap.org", "/data/2.5/air_pollution/history")
    assert dict(url.params) == {
        "lat": "24.8607",
        "lon": "67.0011",
        "appid": KEY,
        "start": "1798779600",
        "end": "1798797600",
    }


def test_pollution_hours_outside_the_range_are_dropped():
    answer = saved(POLLUTION)
    answer["list"][-1]["dt"] += 3600 * 5

    assert pollution(answer)["event_time"].max() <= END


def test_a_pollutant_that_is_left_out_is_missing_and_not_zero():
    answer = saved(POLLUTION)
    del answer["list"][1]["components"]["pm2_5"]

    assert pollution(answer)["pm2_5_ugm3"].isna().tolist() == [False, True] + [False] * 4


def test_current_weather_is_converted_to_our_units():
    answer = saved(CURRENT) | {"rain": {"1h": 3.16}}  # it was dry when the answer was saved
    row = current(answer).iloc[0]

    assert row["temperature_c"] == 26.06
    assert row["wind_speed_kmh"] == pytest.approx(22.212)  # 6.17 m/s
    assert row["precipitation_mm"] == 3.16
    assert (row["humidity_pct"], row["pressure_hpa"], row["cloud_cover_pct"]) == (9, 1018, 75)
    assert row["wind_direction_deg"] == 70


def test_current_weather_asks_about_our_city_in_metric_units():
    client = client_returning(saved(CURRENT))

    openweather.fetch_current(client, CITY, KEY)

    url = client.calls[0].url
    assert (url.host, url.path) == ("api.openweathermap.org", "/data/2.5/weather")
    assert dict(url.params) == {
        "lat": "24.8607",
        "lon": "67.0011",
        "units": "metric",
        "appid": KEY,
    }


def test_current_weather_belongs_to_the_hour_it_was_measured_in():
    # Measured at 10:40. Rounding up would put it in an hour that has not happened yet.
    answer = saved(CURRENT) | {"dt": int(pd.Timestamp("2027-01-01T10:40Z").timestamp())}

    assert current(answer)["event_time"].iloc[0] == pd.Timestamp("2027-01-01T10:00Z")


def test_no_rain_in_the_answer_means_no_rain():
    answer = saved(CURRENT)  # a real answer from a dry hour

    assert "rain" not in answer
    assert current(answer)["precipitation_mm"].iloc[0] == 0


def test_current_weather_without_a_value_leaves_it_missing():
    answer = saved(CURRENT)
    answer["wind"], answer["clouds"] = {}, {}
    row = current(answer).iloc[0]

    assert row[["wind_speed_kmh", "wind_direction_deg", "cloud_cover_pct"]].isna().all()
    assert row["temperature_c"] == 26.06


@pytest.mark.parametrize("fetch_it", [pollution, current])
@pytest.mark.parametrize(
    ("answer", "status", "text"),
    [
        (httpx.ReadTimeout("slow"), 200, "ReadTimeout"),
        ({"message": "limit"}, 429, "HTTP 429"),
        ({"cod": 401, "message": f"Invalid API key {KEY} appid={KEY}"}, 401, "HTTP 401"),
        ({}, 200, "OpenWeather"),
        ({"list": []}, 200, "OpenWeather"),
        ({"list": ["x"], "main": 3, "wind": 4, "dt": "x"}, 200, "OpenWeather"),
        ({"list": [{"dt": "x", "components": {"pm2_5": "x"}}]}, 200, "OpenWeather"),
    ],
    ids=["timeout", "rate limited", "bad key", "empty", "empty list", "malformed", "text values"],
)
def test_a_bad_answer_is_an_error_without_the_key(monkeypatch, fetch_it, answer, status, text):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)

    with pytest.raises(SourceError, match=text) as error:
        fetch_it(answer, status)

    assert KEY not in str(error.value)
