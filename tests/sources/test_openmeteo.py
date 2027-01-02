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


def weather(answer, start=START, end=END, status=200, **options):
    return openmeteo.fetch_weather(client_returning(answer, status), CITY, start, end, **options)


def air_quality(answer, start=START, end=END, status=200):
    return openmeteo.fetch_air_quality(client_returning(answer, status), CITY, start, end)


both_services = pytest.mark.parametrize(
    ("fetch_it", "name"), [(weather, WEATHER), (air_quality, AIR)], ids=["weather", "air quality"]
)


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


def test_every_weather_column_holds_its_own_variable():
    assert weather(saved(WEATHER)).iloc[0].drop("event_time").to_dict() == {
        "temperature_c": 20.0,
        "humidity_pct": 18,
        "precipitation_mm": 0.0,
        "wind_speed_kmh": 11.1,
        "wind_direction_deg": 59,
        "pressure_hpa": 1020.0,
        "cloud_cover_pct": 93,
    }


def test_every_air_quality_column_holds_its_own_variable():
    table = air_quality(saved(AIR))

    assert list(table["event_time"]) == HOURS
    assert table.iloc[0].drop("event_time").to_dict() == {
        "aqi": 87,
        "uv_index": 2.25,
        "pm2_5_ugm3": 25.3,
        "pm10_ugm3": 26.0,
        "no2_ugm3": 17.4,
        "o3_ugm3": 74.0,
        "so2_ugm3": 16.2,
        "co_ugm3": 700.0,
    }


def test_the_request_names_our_city_the_right_service_and_every_variable():
    client = client_returning(saved(WEATHER))
    openmeteo.fetch_weather(client, CITY, START, END)
    client_air = client_returning(saved(AIR))
    openmeteo.fetch_air_quality(client_air, CITY, START, END)

    url, url_air = client.calls[0].url, client_air.calls[0].url
    assert (url_air.host, url_air.path) == ("air-quality-api.open-meteo.com", "/v1/air-quality")
    for each in (url, url_air):
        assert (each.params["latitude"], each.params["longitude"]) == ("24.8607", "67.0011")
    assert url.params["hourly"] == (
        "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m,"
        "pressure_msl,cloud_cover"
    )
    assert url_air.params["hourly"] == (
        "us_aqi,uv_index,pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide"
    )


def test_afternoon_hours_are_asked_for_on_a_24_hour_clock():
    start, end = pd.Timestamp("2027-01-01T13:00Z"), pd.Timestamp("2027-01-01T23:00Z")

    _, params = openmeteo.air_quality_request(CITY, start, end)

    assert (params["start_hour"], params["end_hour"]) == ("2027-01-01T13:00", "2027-01-01T23:00")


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


@pytest.mark.parametrize(
    ("fetch_it", "name", "variable", "ours", "theirs"),
    [
        (weather, WEATHER, "wind_speed_10m", "km/h", "m/s"),
        (air_quality, AIR, "carbon_monoxide", "μg/m³", "mg/m³"),
    ],
)
def test_a_changed_unit_is_refused(fetch_it, name, variable, ours, theirs):
    answer = saved(name)
    answer["hourly_units"][variable] = theirs

    with pytest.raises(SourceError, match=f"{variable}.*{ours}.*{theirs}"):
        fetch_it(answer)


def test_times_that_are_not_utc_are_refused():
    answer = saved(WEATHER) | {"utc_offset_seconds": 18000}

    with pytest.raises(SourceError, match="UTC"):
        weather(answer)


@both_services
def test_an_empty_answer_is_an_error(fetch_it, name):
    answer = saved(name)
    answer["hourly"] = {variable: [] for variable in answer["hourly"]}

    with pytest.raises(SourceError, match="no hours"):
        fetch_it(answer)


def drop_hourly(answer):
    del answer["hourly"]


def make_hourly_a_list(answer):
    answer["hourly"] = [1, 2, 3]


def drop_the_times(answer):
    del answer["hourly"]["time"]


def break_a_time(answer):
    answer["hourly"]["time"][0] = "yesterday"


def last_variable(answer):
    return list(answer["hourly"])[-1]


def drop_variable(answer):
    del answer["hourly"][last_variable(answer)]


def shorten_variable(answer):
    answer["hourly"][last_variable(answer)].pop()


def send_one_value_for_all_hours(answer):
    answer["hourly"][last_variable(answer)] = 25


def put_text_in_values(answer):
    answer["hourly"][last_variable(answer)][0] = "25"


def put_true_in_values(answer):
    answer["hourly"][last_variable(answer)][0] = True


@both_services
@pytest.mark.parametrize(
    "damage",
    [
        drop_hourly,
        make_hourly_a_list,
        drop_the_times,
        break_a_time,
        drop_variable,
        shorten_variable,
        send_one_value_for_all_hours,
        put_text_in_values,
        put_true_in_values,
    ],
)
def test_a_malformed_answer_is_an_error(fetch_it, name, damage):
    answer = saved(name)
    damage(answer)

    with pytest.raises(SourceError, match="Open-Meteo"):
        fetch_it(answer)


@both_services
@pytest.mark.parametrize(
    ("answer", "status", "text"),
    [
        (httpx.ReadTimeout("slow"), 200, "ReadTimeout"),
        ({"reason": "limit"}, 429, "HTTP 429.*limit"),
    ],
    ids=["timeout", "rate limited"],
)
def test_a_source_that_does_not_answer_is_an_error(fetch_it, name, answer, status, text):
    with pytest.raises(SourceError, match=text):
        fetch_it(answer, status=status)


def test_answers_from_2022_have_the_same_shape():
    start = pd.Timestamp("2022-08-05T00:00Z")

    old = weather(saved("openmeteo_weather_2022"), start, start + pd.Timedelta(hours=5), past=True)

    assert list(old.columns) == list(weather(saved(WEATHER)).columns)
    assert old["precipitation_mm"].iloc[0] == 0.1
