"""Sources are joined into exactly one row per hour, sorted, in UTC."""

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentweather.pipeline.fuse import POLLUTANTS, WEATHER_COLUMNS, fuse
from agentweather.sources.openmeteo import AIR_QUALITY

START, END = pd.Timestamp("2027-01-01T00:00Z"), pd.Timestamp("2027-01-01T05:00Z")
HOURS = pd.date_range(START, END, freq="h")
AIR_COLUMNS = list(AIR_QUALITY)


def source(columns, hours=HOURS, value=10.0):
    """A source whose every value is the same, so that changes stand out."""
    return pd.DataFrame({"event_time": hours, **{column: value for column in columns}})


def all_sources(**replaced):
    return {
        "weather": source(WEATHER_COLUMNS),
        "air_quality": source(AIR_COLUMNS),
        "pollution": source(POLLUTANTS, value=20.0),
        "current": source(WEATHER_COLUMNS, hours=HOURS[-1:], value=99.0),
    } | replaced


def test_one_row_per_hour_over_the_whole_range():
    fused = fuse(START, END, **all_sources())

    assert fused["event_time"].tolist() == list(HOURS)
    assert str(fused["event_time"].dt.tz) == "UTC"


def test_values_stay_with_their_own_hour():
    weather = source(WEATHER_COLUMNS)
    weather["temperature_c"] = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    air = source(AIR_COLUMNS)
    air["aqi"] = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]

    shuffled = all_sources(
        weather=weather.iloc[::-1], air_quality=air.sample(frac=1, random_state=1)
    )
    fused = fuse(START, END, **shuffled)

    assert (fused["aqi"] - fused["temperature_c"]).eq(100).all()


def test_a_missing_hour_is_a_row_with_missing_values():
    fused = fuse(START, END, **all_sources(weather=source(WEATHER_COLUMNS).drop(index=2)))

    assert len(fused) == 6
    assert fused["temperature_c"].isna().tolist() == [False, False, True, False, False, False]
    assert not fused["temperature_c_from_openweather"].any()
    assert fused["aqi"].notna().all()


def test_a_repeated_hour_is_one_row_with_the_last_known_value():
    weather = source(WEATHER_COLUMNS)
    later = weather.iloc[[2]].assign(temperature_c=11.0, humidity_pct=np.nan)

    fused = fuse(START, END, **all_sources(weather=pd.concat([weather, later])))

    assert len(fused) == 6
    assert fused.loc[2, "temperature_c"] == 11.0
    assert fused.loc[2, "humidity_pct"] == 10.0


def test_hours_outside_the_range_are_left_out():
    longer = source(WEATHER_COLUMNS, hours=pd.date_range(START, periods=30, freq="h"))

    assert fuse(START, END, **all_sources(weather=longer))["event_time"].max() == END


@pytest.mark.parametrize("pollutant", POLLUTANTS)
def test_pollutants_are_open_meteos_with_openweathers_kept_beside_them(pollutant):
    fused = fuse(START, END, **all_sources())

    assert fused[pollutant].eq(10).all()
    assert fused[f"{pollutant}_openweather"].eq(20).all()


def test_openweathers_pollutants_never_fill_a_gap():
    # Their scale changed in April 2025, so they can't stand in for Open-Meteo's.
    air = source(AIR_COLUMNS)
    air.loc[1, "pm2_5_ugm3"] = None

    fused = fuse(START, END, **all_sources(air_quality=air))

    assert fused["pm2_5_ugm3"].isna().tolist() == [False, True, False, False, False, False]
    assert fused["pm2_5_ugm3_openweather"].eq(20).all()


def test_current_weather_fills_only_the_gaps_and_is_flagged():
    weather = source(WEATHER_COLUMNS)
    weather.loc[5, "temperature_c"] = None

    fused = fuse(START, END, **all_sources(weather=weather))

    assert fused.loc[5, "temperature_c"] == 99.0
    assert fused.loc[5, "humidity_pct"] == 10.0
    assert fused["temperature_c_from_openweather"].tolist() == [False] * 5 + [True]
    assert not fused["humidity_pct_from_openweather"].any()


@pytest.mark.parametrize("down", ["weather", "air_quality", "pollution", "current"])
def test_one_source_being_down_keeps_every_hour_and_every_column(down):
    complete = fuse(START, END, **all_sources())

    fused = fuse(START, END, **all_sources(**{down: None}))

    assert list(fused.columns) == list(complete.columns)
    assert fused.dtypes.equals(complete.dtypes)
    assert fused["event_time"].tolist() == list(HOURS)


def test_all_sources_down_still_gives_empty_hours():
    fused = fuse(START, END, weather=None, air_quality=None, pollution=None, current=None)

    assert len(fused) == 6
    assert fused["aqi"].isna().all()


values = st.one_of(st.none(), st.floats(min_value=0, max_value=50))
messy_rows = st.lists(st.tuples(st.integers(min_value=-3, max_value=9), values), max_size=40)


@given(weather=messy_rows, air=messy_rows, pollution=messy_rows)
def test_any_mix_of_gaps_and_repeats_gives_one_sorted_row_per_hour(weather, air, pollution):
    def messy(rows, columns):
        times = pd.DatetimeIndex([START + pd.Timedelta(hours=hour) for hour, _ in rows], tz="UTC")
        data = {column: np.array([v for _, v in rows], dtype=float) for column in columns}
        return pd.DataFrame({"event_time": times, **data})

    fused = fuse(
        START,
        END,
        weather=messy(weather, WEATHER_COLUMNS),
        air_quality=messy(air, AIR_COLUMNS),
        pollution=messy(pollution, POLLUTANTS),
        current=None,
    )

    assert fused["event_time"].tolist() == list(HOURS)
    for position, hour in enumerate(HOURS):
        known = [v for h, v in weather if START + pd.Timedelta(hours=h) == hour and v is not None]
        got = fused.loc[position, "temperature_c"]
        assert got == known[-1] if known else np.isnan(got)
