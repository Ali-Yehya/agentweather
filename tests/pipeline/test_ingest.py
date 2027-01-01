"""One run: fetch every source, carry on when one is down, and build complete hours."""

import httpx
import pandas as pd
import pytest
from helpers import CITY, END, KEY, saved

from agentweather.pipeline import ingest
from agentweather.sources import fetch

START = END - pd.Timedelta(hours=2)
SENSOR_VALUE = 987
SENSOR = {
    "status": "ok",
    "data": {"aqi": SENSOR_VALUE, "time": {"iso": "2027-01-01T15:40:00+05:00"}},
}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(fetch, "sleep", lambda seconds: None)


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)
    monkeypatch.setenv("AQICN_TOKEN", KEY)


def all_services(**replaced):
    """A client that answers for every service. Replace an answer with an exception to break it."""
    answers = {
        "weather": saved("openmeteo_weather"),
        "air_quality": saved("openmeteo_air_quality"),
        "pollution": saved("openweather_pollution_from_docs"),
        "current": saved("openweather_current_from_docs"),
        "sensor": SENSOR,
    } | replaced
    places = {
        "api.open-meteo.com": "weather",
        "historical-forecast-api.open-meteo.com": "weather",
        "air-quality-api.open-meteo.com": "air_quality",
        "api.waqi.info": "sensor",
    }
    calls = []

    def handler(request):
        calls.append(request)
        path = request.url.path
        openweather = "pollution" if "pollution" in path else "current"
        answer = answers[places.get(request.url.host, openweather)]
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(200, json=answer)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.calls = calls
    return client


def test_all_sources_together_give_complete_hours(keys):
    run = ingest.run(all_services(), CITY, START, END)

    assert run.hours["event_time"].tolist() == list(pd.date_range(START, END, freq="h"))
    assert run.problems == {}
    assert run.hours["aqi"].tolist() == [85, 84, 83]
    assert run.hours["pm2_5_ugm3_openweather"].notna().all()
    assert len(run.sources["sensor"]) == 1


def test_the_sensor_reading_is_not_part_of_the_fused_hours(keys):
    hours = ingest.run(all_services(), CITY, START, END).hours

    assert not any("sensor" in column for column in hours.columns)


def test_earlier_hours_are_fetched_so_that_the_first_hour_can_be_filled(keys):
    weather = saved("openmeteo_weather")
    weather["hourly"]["temperature_2m"][3] = None  # 08:00, the first hour of the window
    client = all_services(weather=weather, current=httpx.ConnectError("down"))

    hours = ingest.run(client, CITY, START, END).hours

    assert hours["temperature_c"].iloc[0] == 24.1  # the value from 07:00
    assert hours["temperature_c_was_imputed"].tolist() == [True, False, False]
    assert client.calls[0].url.params["start_hour"] == "2026-12-31T08:00"


@pytest.mark.parametrize("down", ["weather", "air_quality", "pollution", "current", "sensor"])
def test_one_source_down_is_reported_and_the_rest_goes_on(keys, down):
    complete = ingest.run(all_services(), CITY, START, END)

    run = ingest.run(all_services(**{down: httpx.ConnectError("down")}), CITY, START, END)

    assert list(run.problems) == [down]
    assert "ConnectError" in run.problems[down]
    assert run.sources[down] is None
    assert list(run.hours.columns) == list(complete.hours.columns)
    assert len(run.hours) == 3


def test_a_missing_key_counts_as_a_source_that_is_down():
    run = ingest.run(all_services(), CITY, START, END)

    assert set(run.problems) == {"pollution", "current", "sensor"}
    assert "OPENWEATHER_API_KEY" in run.problems["pollution"]
    assert run.hours["pm2_5_ugm3"].tolist() == run.hours["pm2_5_ugm3_openmeteo"].tolist()


def test_impossible_values_are_gone_before_the_sources_are_joined(keys):
    air = saved("openmeteo_air_quality")
    air["hourly"]["ozone"][4] = -1.0

    run = ingest.run(all_services(air_quality=air), CITY, START, END)

    assert run.rejected["column"].tolist() == ["o3_ugm3"]
    assert run.hours["o3_ugm3"].iloc[1] == 75.102  # only OpenWeather's value is left
    assert run.hours["o3_ugm3"].min() > 0


def test_past_runs_use_past_weather_and_skip_the_sources_without_history(keys):
    client = all_services()

    run = ingest.run(client, CITY, START, END, past=True)

    hosts = [call.url.host for call in client.calls]
    assert "historical-forecast-api.open-meteo.com" in hosts
    assert "api.waqi.info" not in hosts
    assert set(run.sources) == {"weather", "air_quality", "pollution"}


def test_the_live_window_is_the_last_72_hours_up_to_the_current_one():
    start, end = ingest.live_window(pd.Timestamp("2027-01-01T18:25+05:00"))

    assert end == pd.Timestamp("2027-01-01T13:00Z")
    assert len(pd.date_range(start, end, freq="h")) == 72


def test_the_printed_table_shows_city_time_filled_values_and_sources_but_no_sensor_value(keys):
    weather = saved("openmeteo_weather")
    weather["hourly"]["temperature_2m"][4] = None
    client = all_services(weather=weather, pollution=httpx.ConnectError("down"))

    text = ingest.describe(ingest.run(client, CITY, START, END), CITY)

    assert "Fri 01 Jan 15:00" in text  # 10:00 UTC
    assert "temperature_c" in text
    assert "pollution: down. OpenWeather pollution: no answer (ConnectError)" in text
    assert "sensor: 1 hour" in text
    assert str(SENSOR_VALUE) not in text


def test_a_client_that_breaks_in_an_unknown_way_is_not_hidden(keys):
    with pytest.raises(ZeroDivisionError):
        ingest.run(all_services(weather=ZeroDivisionError()), CITY, START, END)
