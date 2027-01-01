"""Fetch every source, join them into hours, and fill the gaps.

Run:  uv run python -m agentweather.pipeline.ingest

This prints the last 72 hours for our city. Nothing is stored yet.
"""

import logging
import sys
from dataclasses import dataclass

import httpx
import pandas as pd

from agentweather.config import City, ConfigError, load_city, load_env_file, require_settings
from agentweather.guardrails.data_checks import set_aside_impossible
from agentweather.guardrails.redact import hide_keys_in_logs
from agentweather.pipeline.fuse import WEATHER_COLUMNS, fuse
from agentweather.pipeline.impute import LOOKBACK_HOURS, METRICS, impute
from agentweather.sources import aqicn, openmeteo, openweather
from agentweather.sources.fetch import SourceError

# Every live run fetches this much again, so a late or skipped run repairs itself.
LIVE_HOURS = 72

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Run:
    hours: pd.DataFrame  # one row per hour: joined, checked and filled
    sources: dict[str, pd.DataFrame | None]  # what each source gave, or None if it was down
    problems: dict[str, str]  # why a source was down
    rejected: pd.DataFrame  # impossible values that were set aside


def run(
    client: httpx.Client, city: City, start: pd.Timestamp, end: pd.Timestamp, past: bool = False
) -> Run:
    """Build the hours from start to end, both included. Use past=True for the backfill."""
    start, end = (time.tz_convert("UTC").floor("h") for time in (start, end))
    if end > pd.Timestamp.now(tz="UTC"):
        raise ValueError("end is in the future, where the sources only have forecasts")
    # Filling a gap can need the day before, so fetch that too and drop it at the end.
    first = start - pd.Timedelta(hours=LOOKBACK_HOURS)

    def key(name: str) -> str:
        return require_settings(name)[name]

    fetchers = {
        "weather": lambda: openmeteo.fetch_weather(client, city, first, end, past),
        "air_quality": lambda: openmeteo.fetch_air_quality(client, city, first, end),
        "pollution": lambda: openweather.fetch_pollution(
            client, city, key("OPENWEATHER_API_KEY"), first, end
        ),
    }
    if not past:  # these two have no history
        fetchers["current"] = lambda: openweather.fetch_current(
            client, city, key("OPENWEATHER_API_KEY")
        )
        fetchers["sensor"] = lambda: aqicn.fetch_reading(client, key("AQICN_TOKEN"))

    sources, problems, rejected = {}, {}, []
    for name, fetch in fetchers.items():
        try:
            sources[name], bad = set_aside_impossible(name, fetch())
            rejected.append(bad)
        except (SourceError, ConfigError) as error:
            sources[name], problems[name] = None, str(error)
            log.warning("%s is down. %s", name, error)

    joined = fuse(
        first,
        end,
        weather=sources["weather"],
        air_quality=sources["air_quality"],
        pollution=sources["pollution"],
        current=sources.get("current"),
    )
    hours = impute(joined).iloc[LOOKBACK_HOURS:].reset_index(drop=True)
    found = [bad for bad in rejected if not bad.empty]
    return Run(hours, sources, problems, pd.concat(found) if found else pd.DataFrame())


def live_window(now: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    """The last 72 hours, ending with the hour we are in."""
    end = now.tz_convert("UTC").floor("h")
    return end - pd.Timedelta(hours=LIVE_HOURS - 1), end


def describe(result: Run, city: City) -> str:
    """The hours as text, with city time. Sensor values are left out: AQICN's terms forbid it."""
    hours = result.hours
    shown = pd.DataFrame(
        {
            f"{city.name} time": hours["event_time"]
            .dt.tz_convert(city.tz)
            .dt.strftime("%a %d %b %H:%M"),
            "AQI": hours["aqi"].round(0),
            "Temp °C": hours["temperature_c"],
            "Rain mm": hours["precipitation_mm"],
            "Humid %": hours["humidity_pct"],
            "UV": hours["uv_index"],
            "Wind km/h": hours["wind_speed_kmh"],
            "Wind °": hours["wind_direction_deg"],
            "PM2.5": hours["pm2_5_ugm3"],
            "Filled": [_filled(row) for _, row in hours.iterrows()],
        }
    )
    lines = [shown.to_string(index=False, na_rep="missing"), ""]
    for name, table in result.sources.items():
        if table is None:
            lines.append(f"{name}: down. {result.problems[name]}")
        else:
            lines.append(f"{name}: {len(table)} hour{'' if len(table) == 1 else 's'}")
    lines.append(f"impossible values set aside: {len(result.rejected)}")
    return "\n".join(lines)


def _filled(row: pd.Series) -> str:
    current = [name for name in WEATHER_COLUMNS if row[f"{name}_from_openweather"]]
    past = [name for name in METRICS if row[f"{name}_was_imputed"]]
    parts = [("OpenWeather", current), ("past", past)]
    return "; ".join(f"{origin}: {', '.join(names)}" for origin, names in parts if names) or "-"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    hide_keys_in_logs()
    load_env_file()
    city = load_city()
    with httpx.Client() as client:
        result = run(client, city, *live_window(pd.Timestamp.now(tz="UTC")))
    print(describe(result, city))


if __name__ == "__main__":
    main()
