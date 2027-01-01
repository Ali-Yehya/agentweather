"""Save real answers from the data sources, for the tests to use.

Run:  uv run python scripts/record_responses.py

Keys are removed before anything is saved. AQICN is left out on purpose: its terms don't allow
stored readings to be passed on, and this repo is public.
"""

import json
from pathlib import Path

import httpx
import pandas as pd

from agentweather.config import ROOT, ConfigError, load_city, load_env_file, require_settings
from agentweather.guardrails.redact import hide_keys_in_logs, redact
from agentweather.sources import openmeteo, openweather
from agentweather.sources.fetch import get_json

FOLDER = ROOT / "tests" / "fixtures"
START, END = pd.Timestamp("2027-01-01T05:00Z"), pd.Timestamp("2027-01-01T10:00Z")
OLD_START, OLD_END = pd.Timestamp("2022-08-05T00:00Z"), pd.Timestamp("2022-08-05T05:00Z")


def save_answer(path: Path, answer: dict) -> None:
    text = redact(json.dumps(answer, indent=1, ensure_ascii=False))
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    hide_keys_in_logs()
    load_env_file()
    city = load_city()
    requests = {
        "openmeteo_weather": openmeteo.weather_request(city, START, END, past=False),
        "openmeteo_weather_2022": openmeteo.weather_request(city, OLD_START, OLD_END, past=True),
        "openmeteo_air_quality": openmeteo.air_quality_request(city, START, END),
    }
    try:
        key = require_settings("OPENWEATHER_API_KEY")["OPENWEATHER_API_KEY"]
        requests["openweather_pollution"] = openweather.pollution_request(city, key, START, END)
        requests["openweather_current"] = openweather.current_request(city, key)
    except ConfigError as error:
        print(f"OpenWeather left out. {error}")

    FOLDER.mkdir(parents=True, exist_ok=True)
    with httpx.Client() as client:
        for name, (url, params) in requests.items():
            save_answer(FOLDER / f"{name}.json", get_json(client, name, url, params))
            print(f"saved {name}.json")


if __name__ == "__main__":
    main()
