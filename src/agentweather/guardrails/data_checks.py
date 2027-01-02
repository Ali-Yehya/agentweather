"""Set impossible values aside, so that they count as missing and are never silently used."""

import logging

import pandas as pd

log = logging.getLogger(__name__)

# Lowest and highest possible value. These are wide on purpose: a rare dust storm or heatwave must
# pass, and only what can't be true is caught. Karachi's highest values since 2022 are well inside.
LIMITS = {
    "aqi": (0, 1000),
    "sensor_aqi": (0, 1000),
    "temperature_c": (-20, 60),
    "precipitation_mm": (0, 300),
    "humidity_pct": (0, 100),
    "uv_index": (0, 20),
    "wind_speed_kmh": (0, 400),
    "wind_direction_deg": (0, 360),
    "pressure_hpa": (870, 1085),
    "cloud_cover_pct": (0, 100),
    "pm2_5_ugm3": (0, 2000),
    "pm10_ugm3": (0, 5000),
    "no2_ugm3": (0, 2000),
    "o3_ugm3": (0, 2000),
    "so2_ugm3": (0, 2000),
    "co_ugm3": (0, 50000),
}


def set_aside_impossible(source: str, table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the table with impossible values made missing, and a list of those values."""
    checked, rejected = table.copy(), []
    for column in table.columns.drop("event_time"):
        low, high = LIMITS[column]
        bad = table[column].notna() & ~table[column].between(low, high)
        if bad.any():
            # No values in the log, because AQICN's readings may not appear in public.
            log.warning(
                "%s: set aside %d impossible %s (outside %s to %s)",
                *(source, bad.sum(), column, low, high),
            )
            checked[column] = table[column].mask(bad)
            rejected.append(
                pd.DataFrame(
                    {
                        "source": source,
                        "event_time": table.loc[bad, "event_time"],
                        "column": column,
                        "value": table.loc[bad, column],
                    }
                )
            )
    if not rejected:
        return checked, pd.DataFrame(columns=["source", "event_time", "column", "value"])
    return checked, pd.concat(rejected, ignore_index=True)
