"""OpenWeather: pollutant concentrations with history, and current weather to fill live gaps.

Its own air quality index runs from 1 to 5 and can't be mixed with the US AQI, so it is left out.
"""

import httpx
import pandas as pd

from agentweather.config import City
from agentweather.sources.fetch import SourceError, get_json, keep_range, to_table

POLLUTION_URL = "https://api.openweathermap.org/data/2.5/air_pollution/history"
CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
KMH_PER_MS = 3.6

# Our column: their name. All are in micrograms per cubic metre.
POLLUTANTS = {
    "pm2_5_ugm3": "pm2_5",
    "pm10_ugm3": "pm10",
    "no2_ugm3": "no2",
    "o3_ugm3": "o3",
    "so2_ugm3": "so2",
    "co_ugm3": "co",
}


def pollution_request(city: City, key: str, start: pd.Timestamp, end: pd.Timestamp):
    place = {"lat": city.latitude, "lon": city.longitude, "appid": key}
    return POLLUTION_URL, place | {"start": int(start.timestamp()), "end": int(end.timestamp())}


def current_request(city: City, key: str):
    return CURRENT_URL, {
        "lat": city.latitude,
        "lon": city.longitude,
        "units": "metric",
        "appid": key,
    }


def fetch_pollution(
    client: httpx.Client, city: City, key: str, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    """Hourly pollutants from start to end, both included. History begins on 27 November 2020."""
    source = "OpenWeather pollution"
    url, params = pollution_request(city, key, start, end)
    answer = get_json(client, source, url, params)
    try:
        rows = [(row["dt"], row["components"]) for row in answer["list"]]
        columns = {
            ours: [parts.get(theirs) for _, parts in rows] for ours, theirs in POLLUTANTS.items()
        }
    except (KeyError, TypeError, AttributeError):
        raise SourceError(source, "the answer does not have the expected parts") from None
    table = to_table(source, [time for time, _ in rows], columns, unit="s")
    return keep_range(source, table, start, end)


def fetch_current(client: httpx.Client, city: City, key: str) -> pd.DataFrame:
    """The weather now, as one row for the hour it was measured in."""
    source = "OpenWeather current"
    url, params = current_request(city, key)
    answer = get_json(client, source, url, params)
    try:
        main, wind = answer["main"], answer["wind"]
        speed = wind.get("speed")
        columns = {
            "temperature_c": [main.get("temp")],
            "humidity_pct": [main.get("humidity")],
            # Rain is left out of the answer when there is none.
            "precipitation_mm": [answer.get("rain", {}).get("1h", 0)],
            "wind_speed_kmh": [None if speed is None else speed * KMH_PER_MS],
            "wind_direction_deg": [wind.get("deg")],
            "pressure_hpa": [main.get("pressure")],
            "cloud_cover_pct": [answer.get("clouds", {}).get("all")],
        }
        table = to_table(source, [answer["dt"]], columns, unit="s")
    except (KeyError, TypeError, AttributeError):
        raise SourceError(source, "the answer does not have the expected parts") from None
    # Rounding down keeps a reading from 10:40 out of 11:00, which has not happened yet.
    table["event_time"] = table["event_time"].dt.floor("h")
    return table
