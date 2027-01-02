"""Impossible values are set aside and become missing. They are never silently used."""

import logging

import numpy as np
import pandas as pd
import pytest

from agentweather.guardrails.data_checks import LIMITS, set_aside_impossible
from agentweather.sources.openmeteo import AIR_QUALITY, WEATHER

HOURS = pd.date_range("2027-01-01T05:00Z", periods=3, freq="h")


def table(**columns):
    return pd.DataFrame({"event_time": HOURS, **columns})


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("humidity_pct", 140.0),
        ("precipitation_mm", -0.1),
        ("o3_ugm3", -1.0),  # Open-Meteo really has this in its past data for Karachi
        ("pm2_5_ugm3", -9999.0),
        ("temperature_c", 298.5),  # kelvin by mistake
        ("wind_direction_deg", 361.0),
        ("uv_index", np.inf),
    ],
)
def test_an_impossible_value_becomes_missing_and_is_reported(column, value):
    good = 1.0

    checked, rejected = set_aside_impossible("Example", table(**{column: [good, value, good]}))

    assert checked[column].isna().tolist() == [False, True, False]
    assert rejected[["source", "event_time", "column"]].values.tolist() == [
        ["Example", HOURS[1], column]
    ]
    assert rejected["value"].tolist() == [value]


@pytest.mark.parametrize("column", sorted(LIMITS))
def test_values_exactly_on_the_limits_are_possible(column):
    low, high = LIMITS[column]

    checked, rejected = set_aside_impossible("Example", table(**{column: [low, high, low]}))

    assert checked[column].tolist() == [low, high, low]
    assert rejected.empty


def test_a_value_that_was_already_missing_is_not_reported():
    checked, rejected = set_aside_impossible("Example", table(humidity_pct=[50.0, None, 60.0]))

    assert rejected.empty
    assert checked["humidity_pct"].isna().sum() == 1


def test_the_original_table_is_not_changed():
    original = table(humidity_pct=[50.0, 140.0, 60.0])

    set_aside_impossible("Example", original)

    assert original["humidity_pct"].tolist() == [50.0, 140.0, 60.0]


def test_the_log_counts_values_without_showing_them(caplog):
    # AQICN's readings may not appear in our public logs.
    caplog.set_level(logging.WARNING)

    set_aside_impossible("AQICN", table(sensor_aqi=[50.0, -77.0, -77.0]))

    assert "AQICN" in caplog.text
    assert "2 impossible" in caplog.text
    assert "77" not in caplog.text


def test_every_column_we_fetch_has_limits():
    assert set(WEATHER) | set(AIR_QUALITY) | {"sensor_aqi"} == set(LIMITS)


@pytest.mark.parametrize(
    ("column", "highest"),
    [
        ("aqi", 300.0),
        ("pm2_5_ugm3", 448.9),
        ("pm10_ugm3", 642.6),
        ("no2_ugm3", 215.2),
        ("o3_ugm3", 680.0),
        ("so2_ugm3", 260.1),
        ("co_ugm3", 5014.0),
        ("uv_index", 11.8),
        ("temperature_c", 41.6),
        ("wind_speed_kmh", 46.6),
        ("precipitation_mm", 19.5),
    ],
)
def test_twice_the_highest_value_seen_in_karachi_since_2022_still_passes(column, highest):
    # The worst hours matter most, so the limits may never come close to real extremes.
    factor = 1.3 if column in ("temperature_c", "uv_index") else 2

    _, rejected = set_aside_impossible("Example", table(**{column: [highest * factor] * 3}))

    assert rejected.empty


@pytest.mark.parametrize(
    ("column", "value"),
    [("aqi", -1.0), ("aqi", 1001.0), ("sensor_aqi", -1.0), ("wind_speed_kmh", -1.0)]
    + [("uv_index", 21.0), ("pressure_hpa", 101.3), ("cloud_cover_pct", 101.0)]
    + [("pm10_ugm3", -1.0), ("no2_ugm3", -1.0), ("so2_ugm3", -1.0), ("co_ugm3", -1.0)],
)
def test_other_impossible_values_are_caught_too(column, value):
    checked, _ = set_aside_impossible("Example", table(**{column: [value] * 3}))

    assert checked[column].isna().all()
