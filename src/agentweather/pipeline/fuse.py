"""Join the sources into exactly one row per hour."""

import pandas as pd

from agentweather.sources.openmeteo import WEATHER
from agentweather.sources.openweather import POLLUTANTS as OPENWEATHER_POLLUTANTS

WEATHER_COLUMNS = list(WEATHER)
POLLUTANTS = list(OPENWEATHER_POLLUTANTS)


def fuse(
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    weather: pd.DataFrame | None,
    air_quality: pd.DataFrame | None,
    pollution: pd.DataFrame | None,
    current: pd.DataFrame | None,
) -> pd.DataFrame:
    """One sorted row for every hour from start to end, whatever the sources left out or repeated.

    weather and air_quality come from Open-Meteo, pollution and current from OpenWeather. A source
    that is down is None. Its columns are then missing values, so the table always looks the same.
    """
    hours = pd.date_range(start, end, freq="h", name="event_time")
    weather = _one_row_per_hour(weather, WEATHER_COLUMNS, hours)
    air_quality = _one_row_per_hour(air_quality, ["aqi", "uv_index", *POLLUTANTS], hours)
    pollution = _one_row_per_hour(pollution, POLLUTANTS, hours)
    current = _one_row_per_hour(current, WEATHER_COLUMNS, hours)

    fused = pd.DataFrame(index=hours)
    for column in WEATHER_COLUMNS:
        fused[column] = weather[column].fillna(current[column])
    fused["aqi"] = air_quality["aqi"]
    fused["uv_index"] = air_quality["uv_index"]
    for column in POLLUTANTS:
        ours, theirs = air_quality[column], pollution[column]
        fused[column] = ((ours + theirs) / 2).fillna(ours).fillna(theirs)
        fused[f"{column}_openmeteo"] = ours
        fused[f"{column}_openweather"] = theirs
    for column in WEATHER_COLUMNS:
        filled = weather[column].isna() & current[column].notna()
        fused[f"{column}_from_openweather"] = filled
    return fused.reset_index()


def _one_row_per_hour(
    table: pd.DataFrame | None, columns: list[str], hours: pd.DatetimeIndex
) -> pd.DataFrame:
    if table is None:
        return pd.DataFrame(index=hours, columns=columns, dtype=float)
    # For a repeated hour, last() takes the last value that is not missing, column by column.
    return table.groupby("event_time")[columns].last().reindex(hours)
