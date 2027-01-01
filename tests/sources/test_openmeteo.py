"""Open-Meteo: weather and air quality, past and live, in our units and in UTC."""

import httpx
import pandas as pd
import pytest
from helpers import CITY, END, HOURS, START, client_returning, saved

from agentweather.sources import fetch, openmeteo
from agentweather.sources.fetch import SourceError

WEATHER, AIR = "openmeteo_weather", "openmeteo_air_quality"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(fetch, "sleep", lambda seconds: None)


def weather(answer, start=START, end=END, **options):
    return openmeteo.fetch_weather(client_returning(answer), CITY, start, end, **options)


def test_weather_has_one_row_per_hour_in_utc_with_units_in_the_names():
    table = weather(saved(WEATHER))

    assert list(table.columns) == [
        "event_time",
        "temperature_c",
        "humidity_pct",
        "precipitation_mm",
        "wind_speed_kmh",
        "wind_direction_deg",
        "pressure_hpa",
        "cloud_cover_pct",
    ]
    assert list(table["event_time"]) == HOURS
    assert str(table["event_time"].dt.tz) == "UTC"
    assert list(table["temperature_c"]) == [20.0, 22.4, 24.1, 25.1, 25.4, 25.2]
    assert table.drop(columns="event_time").dtypes.eq(float).all()


def test_air_quality_has_aqi_uv_and_pollutants():
    table = openmeteo.fetch_air_quality(client_returning(saved(AIR)), CITY, START, END)

    assert list(table["aqi"]) == [87, 86, 85, 85, 84, 83]
    assert list(table["uv_index"]) == [2.25, 3.7, 4.45, 4.25, 3.25, 1.95]
    assert table["pm2_5_ugm3"].iloc[0] == 25.3
    assert {"pm10_ugm3", "no2_ugm3", "o3_ugm3", "so2_ugm3", "co_ugm3"} <= set(table.columns)


@pytest.mark.parametrize(
    ("past", "host"),
    [(False, "api.open-meteo.com"), (True, "historical-forecast-api.open-meteo.com")],
)
def test_past_and_live_weather_differ_only_in_the_address(past, host):
    client = client_returning(saved(WEATHER))

    openmeteo.fetch_weather(client, CITY, START, END, past=past)

    url = client.calls[0].url
    assert url.host == host
    assert (url.params["start_hour"], url.params["end_hour"]) == (
        "2027-01-01T05:00",
        "2027-01-01T10:00",
    )
    assert "timezone" not in url.params or url.params["timezone"] == "UTC"


def test_a_range_given_in_city_time_is_asked_for_in_utc():
    client = client_returning(saved(WEATHER))

    openmeteo.fetch_weather(
        client, CITY, START.tz_convert("Asia/Karachi"), END.tz_convert("Asia/Karachi")
    )

    assert client.calls[0].url.params["start_hour"] == "2027-01-01T05:00"


def test_a_time_without_a_timezone_is_refused():
    with pytest.raises(ValueError, match="timezone"):
        weather(saved(WEATHER), start=pd.Timestamp("2027-01-01T05:00"))


def test_hours_outside_the_range_are_dropped_so_no_forecast_slips_in():
    table = weather(saved(WEATHER), end=END - pd.Timedelta(hours=2))

    assert table["event_time"].max() == END - pd.Timedelta(hours=2)


def test_an_answer_about_other_hours_is_an_error():
    with pytest.raises(SourceError, match="none of the hours"):
        weather(saved(WEATHER), START + pd.Timedelta(days=9), END + pd.Timedelta(days=9))


def test_a_missing_value_stays_missing():
    answer = saved(WEATHER)
    answer["hourly"]["temperature_2m"][2] = None

    assert weather(answer)["temperature_c"].isna().tolist() == [False, False, True] + [False] * 3


def test_a_changed_unit_is_refused():
    answer = saved(WEATHER)
    answer["hourly_units"]["wind_speed_10m"] = "m/s"

    with pytest.raises(SourceError, match="wind_speed_10m.*km/h.*m/s"):
        weather(answer)


def test_times_that_are_not_utc_are_refused():
    answer = saved(WEATHER) | {"utc_offset_seconds": 18000}

    with pytest.raises(SourceError, match="UTC"):
        weather(answer)


def test_an_empty_answer_is_an_error():
    answer = saved(WEATHER)
    answer["hourly"] = {name: [] for name in answer["hourly"]}

    with pytest.raises(SourceError, match="no hours"):
        weather(answer)


def drop_hourly(answer):
    del answer["hourly"]


def drop_variable(answer):
    del answer["hourly"]["cloud_cover"]


def shorten_variable(answer):
    answer["hourly"]["cloud_cover"].pop()


def put_text_in_values(answer):
    answer["hourly"]["cloud_cover"][0] = "cloudy"


def break_a_time(answer):
    answer["hourly"]["time"][0] = "yesterday"


def make_hourly_a_list(answer):
    answer["hourly"] = [1, 2, 3]


@pytest.mark.parametrize(
    "damage",
    [
        drop_hourly,
        drop_variable,
        shorten_variable,
        put_text_in_values,
        break_a_time,
        make_hourly_a_list,
    ],
)
def test_a_malformed_answer_is_an_error(damage):
    answer = saved(WEATHER)
    damage(answer)

    with pytest.raises(SourceError, match="Open-Meteo"):
        weather(answer)


@pytest.mark.parametrize(
    ("answer", "status", "text"),
    [(httpx.ReadTimeout("slow"), 200, "ReadTimeout"), ({"reason": "limit"}, 429, "HTTP 429")],
    ids=["timeout", "rate limited"],
)
def test_a_source_that_does_not_answer_is_an_error(answer, status, text):
    with pytest.raises(SourceError, match=text):
        openmeteo.fetch_weather(client_returning(answer, status), CITY, START, END)


def test_answers_from_2022_have_the_same_shape():
    start = pd.Timestamp("2022-08-05T00:00Z")

    old = weather(saved("openmeteo_weather_2022"), start, start + pd.Timedelta(hours=5), past=True)

    assert list(old.columns) == list(weather(saved(WEATHER)).columns)
    assert old["precipitation_mm"].iloc[0] == 0.1
