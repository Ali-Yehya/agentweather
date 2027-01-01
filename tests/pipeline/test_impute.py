"""Gaps are filled from the past only, by the same rule in the backfill and in live runs."""

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentweather.pipeline.impute import LOOKBACK_HOURS, METRICS, impute

START = pd.Timestamp("2027-01-01T00:00Z")


def hours(values, metric="temperature_c"):
    """A fused table where one metric has these values and all others are complete."""
    times = pd.date_range(START, periods=len(values), freq="h")
    table = pd.DataFrame({"event_time": times, **{name: 1.0 for name in METRICS}})
    table[metric] = np.array(values, dtype=float)
    return table


def count_up(length, gap_start, gap_length):
    """0, 1, 2, ... with a gap, so that every value tells which hour it came from."""
    values = np.arange(length, dtype=float)
    values[gap_start : gap_start + gap_length] = np.nan
    return values


@pytest.mark.parametrize("gap", [1, 2, 3])
def test_gaps_up_to_3_hours_carry_the_last_value_forward(gap):
    filled = impute(hours(count_up(60, 30, gap)))

    assert filled["temperature_c"].iloc[30 : 30 + gap].tolist() == [29.0] * gap
    assert filled["temperature_c_was_imputed"].sum() == gap


@pytest.mark.parametrize("gap", [4, 10, 24])
def test_from_the_4th_hour_the_same_hour_yesterday_is_used(gap):
    filled = impute(hours(count_up(80, 30, gap)))

    assert filled["temperature_c"].iloc[30:33].tolist() == [29.0] * 3
    assert filled["temperature_c"].iloc[33 : 30 + gap].tolist() == [
        float(hour - 24) for hour in range(33, 30 + gap)
    ]
    assert filled["temperature_c_was_imputed"].sum() == gap


def test_after_24_hours_a_gap_stays_missing():
    filled = impute(hours(count_up(90, 30, 30)))

    assert filled["temperature_c"].iloc[30:54].notna().all()
    assert filled["temperature_c"].iloc[54:60].isna().all()
    assert not filled["temperature_c_was_imputed"].iloc[54:60].any()


def test_a_filled_value_is_never_used_to_fill_another_one():
    values = count_up(80, 30, 3)
    values[50:60] = np.nan  # hours 54 to 56 would need hours 30 to 32, which were filled

    filled = impute(hours(values))

    assert filled["temperature_c"].iloc[54:57].isna().all()
    assert filled["temperature_c"].iloc[53] == 29.0 or filled["temperature_c"].iloc[53] == 29
    assert filled["temperature_c"].iloc[57] == 33.0


def test_a_gap_at_the_very_start_stays_missing():
    assert impute(hours([np.nan, np.nan, 5.0]))["temperature_c"].isna().tolist() == [
        True,
        True,
        False,
    ]


def test_real_values_are_never_changed_or_flagged():
    values = count_up(60, 30, 5)

    filled = impute(hours(values))

    real = ~np.isnan(values)
    assert filled["temperature_c"][real].tolist() == values[real].tolist()
    assert not filled["temperature_c_was_imputed"][real].any()


def test_no_metric_is_forgotten():
    assert set(METRICS) == {
        *("aqi", "uv_index", "temperature_c", "humidity_pct", "precipitation_mm"),
        *("wind_speed_kmh", "wind_direction_deg", "pressure_hpa", "cloud_cover_pct"),
        *("pm2_5_ugm3", "pm10_ugm3", "no2_ugm3", "o3_ugm3", "so2_ugm3", "co_ugm3"),
    }


@pytest.mark.parametrize("metric", METRICS)
def test_every_metric_has_its_own_flag(metric):
    filled = impute(hours(count_up(40, 30, 2), metric))

    flagged = [name for name in METRICS if filled[f"{name}_was_imputed"].any()]
    assert flagged == [metric]


def test_a_table_with_a_missing_row_is_refused():
    # Counting rows would then no longer mean counting hours.
    with pytest.raises(ValueError, match="every hour"):
        impute(hours(range(40)).drop(index=7))


gappy = st.lists(
    st.one_of(st.none(), st.floats(min_value=-5, max_value=45)), min_size=1, max_size=120
)


@given(values=gappy, cut=st.integers(min_value=1, max_value=120))
def test_later_data_never_changes_an_earlier_value(values, cut):
    table = hours([np.nan if value is None else value for value in values])

    whole = impute(table).head(cut)
    only_the_past = impute(table.head(cut))

    pd.testing.assert_frame_equal(whole, only_the_past)


@given(values=gappy)
def test_a_live_window_gives_the_same_values_as_the_whole_history(values):
    table = hours([np.nan if value is None else value for value in values])
    begin = max(0, len(table) - 30)
    window = table.iloc[max(0, begin - LOOKBACK_HOURS) :].reset_index(drop=True)

    from_history = impute(table).iloc[begin:].reset_index(drop=True)
    from_window = impute(window).iloc[-len(from_history) :].reset_index(drop=True)

    pd.testing.assert_frame_equal(from_history, from_window)
