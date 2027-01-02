"""One run: fetch every source, carry on when one is down, and build complete hours."""

import logging
import re
import sys

import httpx
import pandas as pd
import pytest
from helpers import CITY, END, KEY, saved

from agentweather.pipeline import ingest
from agentweather.sources import fetch

START = END - pd.Timedelta(hours=2)
MEASURED = END + pd.Timedelta(minutes=40)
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
    monkeypatch.setenv("AQICN_TOKEN", "not-a-real-token")


def all_services(**replaced):
    """A client that answers for every service. Replace an answer with an exception to break it."""
    answers = {
        "weather": saved("openmeteo_weather"),
        "air_quality": saved("openmeteo_air_quality"),
        "pollution": saved("openweather_pollution"),
        "current": saved("openweather_current") | {"dt": int(MEASURED.timestamp())},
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
    day_before = pd.Timestamp("2026-12-31T08:00Z")
    weather_call, air_call, pollution_call = (call.url.params for call in client.calls[:3])
    assert weather_call["start_hour"] == air_call["start_hour"] == "2026-12-31T08:00"
    assert pollution_call["start"] == str(int(day_before.timestamp()))


def test_each_service_gets_its_own_key(keys):
    client = all_services()

    ingest.run(client, CITY, START, END)

    sent = {
        (call.url.host, call.url.params.get("appid"), call.url.params.get("token"))
        for call in client.calls
        if "open-meteo" not in call.url.host
    }
    assert sent == {
        ("api.openweathermap.org", KEY, None),
        ("api.waqi.info", None, "not-a-real-token"),
    }


def test_a_live_gap_is_filled_from_the_current_weather(keys):
    weather = saved("openmeteo_weather")
    weather["hourly"]["temperature_2m"][5] = None

    run = ingest.run(all_services(weather=weather), CITY, START, END)

    assert run.hours["temperature_c"].iloc[2] == 26.06
    assert run.hours["temperature_c_from_openweather"].tolist() == [False, False, True]
    assert not run.hours["temperature_c_was_imputed"].any()
    assert "OpenWeather: temperature_c" in ingest.describe(run, CITY)


def test_openweathers_placeholder_for_no_value_becomes_missing(keys):
    # Its real history holds four values of -9999, for example PM10 on 7 February 2024.
    pollution = saved("openweather_pollution")
    pollution["list"][-1]["components"]["pm10"] = -9999

    run = ingest.run(all_services(pollution=pollution), CITY, START, END)

    assert run.hours["pm10_ugm3_openweather"].isna().tolist() == [False, False, True]
    assert run.rejected["value"].tolist() == [-9999]


def test_future_hours_are_refused_because_they_would_be_forecasts(keys):
    now = pd.Timestamp.now(tz="UTC")

    with pytest.raises(ValueError, match="future"):
        ingest.run(all_services(), CITY, START, now + pd.Timedelta(hours=2), past=True)


def test_a_range_in_city_time_and_off_the_hour_gives_the_same_hours(keys):
    start = START.tz_convert("Asia/Karachi") + pd.Timedelta(minutes=25)
    end = END.tz_convert("Asia/Karachi") + pd.Timedelta(minutes=25)

    expected = ingest.run(all_services(), CITY, START, END).hours
    got = ingest.run(all_services(), CITY, start, end).hours

    pd.testing.assert_frame_equal(got, expected)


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
    assert run.hours["pm2_5_ugm3"].notna().all()
    assert run.hours["pm2_5_ugm3_openweather"].isna().all()


def test_impossible_values_are_gone_before_the_sources_are_joined(keys):
    air = saved("openmeteo_air_quality")
    air["hourly"]["ozone"][4] = -1.0

    run = ingest.run(all_services(air_quality=air), CITY, START, END)

    assert run.rejected["column"].tolist() == ["o3_ugm3"]
    ozone = run.hours["o3_ugm3"]
    assert ozone.iloc[1] == ozone.iloc[0] > 0  # the last real value, and not -1 or OpenWeather's
    assert run.hours["o3_ugm3_was_imputed"].tolist() == [False, True, False]


def test_past_runs_use_past_weather_and_skip_the_sources_without_history(keys):
    client = all_services()

    run = ingest.run(client, CITY, START, END, past=True)

    assert {call.url.host for call in client.calls} == {
        "historical-forecast-api.open-meteo.com",
        "air-quality-api.open-meteo.com",
        "api.openweathermap.org",
    }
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


def test_the_command_prints_72_hours_and_hides_keys(keys, monkeypatch, capsys):
    factory, hook = logging.getLogRecordFactory(), sys.excepthook
    client = all_services(pollution=httpx.ConnectError("down"))
    loaded = []
    monkeypatch.setattr(ingest.httpx, "Client", lambda: client)
    monkeypatch.setattr(ingest, "load_env_file", lambda: loaded.append(True))
    monkeypatch.setattr(ingest, "live_window", lambda now: (END - pd.Timedelta(hours=71), END))
    try:
        ingest.main()
        record = logging.getLogger("x").makeRecord("x", 20, "f", 1, f"?appid={KEY}", (), None)
    finally:
        logging.setLogRecordFactory(factory)
        sys.excepthook = hook

    printed = capsys.readouterr().out
    rows = [line for line in printed.splitlines() if re.search(r"\d\d:00 ", line)]
    assert len(rows) == 72
    assert "pollution: down" in printed
    assert loaded == [True]
    assert "historical" not in client.calls[0].url.host
    assert KEY not in record.getMessage()
