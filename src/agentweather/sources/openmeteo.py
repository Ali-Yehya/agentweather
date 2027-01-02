"""Open-Meteo: our main source for weather, AQI, UV and pollutants. It needs no key.

The past and the live services give the same values, so a model is trained on the same kind of data
that it later sees. There is one exception: since 12 November 2024 the wind speed for Karachi is
almost 40% lower than before, probably because the weather model behind both was updated.
Air quality comes from a model, not from a sensor.
"""

import httpx
import pandas as pd

from agentweather.config import City
from agentweather.sources.fetch import SourceError, get_json, keep_range, to_table

LIVE_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
PAST_WEATHER_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Our column: (their name, the unit we expect)
WEATHER = {
    "temperature_c": ("temperature_2m", "°C"),
    "humidity_pct": ("relative_humidity_2m", "%"),
    "precipitation_mm": ("precipitation", "mm"),
    "wind_speed_kmh": ("wind_speed_10m", "km/h"),
    "wind_direction_deg": ("wind_direction_10m", "°"),
    "pressure_hpa": ("pressure_msl", "hPa"),
    "cloud_cover_pct": ("cloud_cover", "%"),
}
AIR_QUALITY = {
    "aqi": ("us_aqi", "USAQI"),
    "uv_index": ("uv_index", ""),
    "pm2_5_ugm3": ("pm2_5", "μg/m³"),
    "pm10_ugm3": ("pm10", "μg/m³"),
    "no2_ugm3": ("nitrogen_dioxide", "μg/m³"),
    "o3_ugm3": ("ozone", "μg/m³"),
    "so2_ugm3": ("sulphur_dioxide", "μg/m³"),
    "co_ugm3": ("carbon_monoxide", "μg/m³"),
}


def weather_request(city: City, start: pd.Timestamp, end: pd.Timestamp, past: bool):
    url = PAST_WEATHER_URL if past else LIVE_WEATHER_URL
    return url, _params(city, start, end, WEATHER)


def air_quality_request(city: City, start: pd.Timestamp, end: pd.Timestamp):
    return AIR_QUALITY_URL, _params(city, start, end, AIR_QUALITY)


def fetch_weather(
    client: httpx.Client, city: City, start: pd.Timestamp, end: pd.Timestamp, past: bool = False
) -> pd.DataFrame:
    """Hourly weather from start to end, both included. Use past=True for the backfill."""
    url, params = weather_request(city, start, end, past)
    answer = get_json(client, "Open-Meteo weather", url, params)
    return _read("Open-Meteo weather", answer, WEATHER, start, end)


def fetch_air_quality(
    client: httpx.Client, city: City, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    """Hourly AQI, UV and pollutants from start to end. One service covers past and live."""
    url, params = air_quality_request(city, start, end)
    answer = get_json(client, "Open-Meteo air quality", url, params)
    return _read("Open-Meteo air quality", answer, AIR_QUALITY, start, end)


def _params(city: City, start: pd.Timestamp, end: pd.Timestamp, variables: dict) -> dict:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end need a timezone")
    return {
        "latitude": city.latitude,
        "longitude": city.longitude,
        "hourly": ",".join(theirs for theirs, _ in variables.values()),
        "start_hour": start.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M"),
        "end_hour": end.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M"),
    }


def _read(source, answer: dict, variables: dict, start, end) -> pd.DataFrame:
    hourly, units = answer.get("hourly"), answer.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise SourceError(source, "the answer has no hourly part")
    if answer.get("utc_offset_seconds") != 0:
        raise SourceError(source, "the times are not in UTC")
    for theirs, unit in variables.values():
        if theirs not in hourly:
            raise SourceError(source, f"{theirs} is missing from the answer")
        if units.get(theirs) != unit:
            raise SourceError(source, f"{theirs} should be in {unit!r}, got {units.get(theirs)!r}")
    columns = {ours: hourly[theirs] for ours, (theirs, _) in variables.items()}
    table = to_table(source, hourly.get("time"), columns)
    # Later hours are somebody else's forecast, which must never reach our features.
    return keep_range(source, table, start, end)
