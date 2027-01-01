"""AQICN: the latest reading of a real sensor in Karachi, to compare with our modelled AQI.

It has no history, so it is never a model feature. Its terms don't allow stored readings to be
passed on, so its values stay out of this public repo, its logs and its images.
"""

import httpx
import pandas as pd

from agentweather.sources.fetch import SourceError, get_json, to_table

STATION = "A401143"  # University of Karachi
URL = f"https://api.waqi.info/feed/{STATION}/"
SOURCE = "AQICN"


def fetch_reading(client: httpx.Client, token: str) -> pd.DataFrame:
    """The latest sensor reading, as one row for the hour it was measured in."""
    answer = get_json(client, SOURCE, URL, {"token": token})
    # It answers HTTP 200 even for a bad token, so the status field is what counts.
    if answer.get("status") != "ok":
        reason = answer.get("data") or answer.get("message")
        raise SourceError(SOURCE, f"status {answer.get('status')!r}: {str(reason)[:200]}")
    try:
        aqi, time = answer["data"]["aqi"], pd.Timestamp(answer["data"]["time"]["iso"])
    except (KeyError, TypeError, ValueError):
        raise SourceError(SOURCE, "the answer does not have the expected parts") from None
    if not isinstance(aqi, int | float):  # it sends "-" when the station has no value
        raise SourceError(SOURCE, "the station has no AQI value")
    if time.tzinfo is None:
        raise SourceError(SOURCE, "the time has no timezone")
    table = to_table(SOURCE, [time.isoformat()], {"sensor_aqi": [aqi]})
    table["event_time"] = table["event_time"].dt.floor("h")
    return table
