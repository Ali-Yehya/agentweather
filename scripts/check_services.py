"""Make one real call to every service the project depends on, and time it.

Run:  uv run python scripts/check_services.py

OpenWeather and AQICN take their key in the URL, and httpx puts the full URL in its error messages
and its log lines. So this script never prints an exception's text, only its type or status code.

The Feature Store check writes a Delta table, which the Hopsworks client can do only on Linux.
On Windows, run it in WSL or through the "Service check" workflow on GitHub.
"""

import contextlib
import functools
import importlib.util
import io
import logging
import os
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd

from agentweather.config import City, ConfigError, load_city, load_env_file, require_settings

AQICN_STATION = "A401143"  # University of Karachi
GROQ_MODEL = "openai/gpt-oss-20b"
STALE_AFTER_HOURS = 24
HOPSWORKS_HOST = "eu-west.cloud.hopsworks.ai"
TEST_NAME = "service_check"
CAN_WRITE_DELTA = importlib.util.find_spec("deltalake") is not None

logging.getLogger("httpx").setLevel(logging.WARNING)


class CheckFailed(Exception):
    """A service did not do what we need. The text is written by us and is safe to print."""


@dataclass(frozen=True)
class Result:
    service: str
    ok: bool
    seconds: float
    detail: str


def request_json(client: httpx.Client, method: str, url: str, **kwargs) -> httpx.Response:
    try:
        response = client.request(method, url, **kwargs)
    except httpx.HTTPError as error:
        raise CheckFailed(f"request failed: {type(error).__name__}") from None
    if response.status_code != 200:
        raise CheckFailed(f"HTTP {response.status_code}")
    return response


def check_open_meteo(client: httpx.Client, city: City) -> str:
    place = {"latitude": city.latitude, "longitude": city.longitude, "forecast_days": 1}
    calls = {
        "temperature_2m": "https://api.open-meteo.com/v1/forecast",
        "us_aqi": "https://air-quality-api.open-meteo.com/v1/air-quality",
    }
    found = []
    for variable, url in calls.items():
        body = request_json(client, "GET", url, params={**place, "hourly": variable}).json()
        values = [value for value in body["hourly"][variable] if value is not None]
        if not values:
            raise CheckFailed(f"no hourly values for {variable}")
        found.append(f"{variable} for {len(values)} hours")
    return ", ".join(found)


def check_openweather(client: httpx.Client, city: City, key: str) -> str:
    base = "https://api.openweathermap.org/data/2.5"
    params = {"lat": city.latitude, "lon": city.longitude, "appid": key, "units": "metric"}
    weather = request_json(client, "GET", f"{base}/weather", params=params).json()
    pollution = request_json(client, "GET", f"{base}/air_pollution", params=params).json()
    temperature = weather["main"]["temp"]
    pm25 = pollution["list"][0]["components"]["pm2_5"]
    return f"temperature {temperature} °C, PM2.5 {pm25} µg/m³"


def check_aqicn(client: httpx.Client, token: str) -> str:
    url = f"https://api.waqi.info/feed/{AQICN_STATION}/"
    body = request_json(client, "GET", url, params={"token": token}).json()
    # AQICN answers HTTP 200 even for a bad token, so the status field is what counts.
    if body.get("status") != "ok":
        raise CheckFailed(f"status {body.get('status')!r} (bad token or unknown station)")
    if not isinstance(body["data"]["aqi"], int | float):  # AQICN sends "-" when it has no value
        raise CheckFailed(f"station {AQICN_STATION} has no AQI value")
    reading_time = datetime.fromisoformat(body["data"]["time"]["iso"])
    hours_old = (datetime.now(UTC) - reading_time).total_seconds() / 3600
    if hours_old > STALE_AFTER_HOURS:
        raise CheckFailed(f"station {AQICN_STATION}: last reading is {hours_old:.0f} hours old")
    # The value itself stays out of our public logs: AQICN's terms forbid passing its data on.
    return f"station {AQICN_STATION} has an AQI value, {hours_old:.1f} hours old"


def check_groq(client: httpx.Client, key: str) -> str:
    base = "https://api.groq.com/openai/v1"
    headers = {"Authorization": f"Bearer {key}"}
    models = request_json(client, "GET", f"{base}/models", headers=headers).json()["data"]
    answer = request_json(
        client,
        "POST",
        f"{base}/chat/completions",
        headers=headers,
        json={
            "model": GROQ_MODEL,
            "messages": [{"role": "user", "content": "Reply with the single word: ready"}],
            # These models think before they answer, and the thinking uses the same token budget.
            "reasoning_effort": "low",
            "max_completion_tokens": 256,
        },
    )
    choice = answer.json()["choices"][0]
    if not choice["message"]["content"]:
        raise CheckFailed(f"{GROQ_MODEL} gave an empty answer ({choice['finish_reason']})")
    per_day = answer.headers.get("x-ratelimit-limit-requests", "unknown")
    per_minute = answer.headers.get("x-ratelimit-limit-tokens", "unknown")
    names = ", ".join(sorted(model["id"] for model in models))
    limits = f"{per_day} requests/day, {per_minute} tokens/minute"
    return f"{GROQ_MODEL} answered; {limits}; models: {names}"


def connect_hopsworks():
    import hopsworks  # slow to import, so only when it is needed

    values = require_settings("HOPSWORKS_API_KEY", "HOPSWORKS_PROJECT")
    return hopsworks.login(
        host=os.environ.get("HOPSWORKS_HOST", "").strip() or HOPSWORKS_HOST,
        project=values["HOPSWORKS_PROJECT"],
        api_key_value=values["HOPSWORKS_API_KEY"],
        engine="python",
        hostname_verification=True,  # the default, False, skips the server's certificate check
    )


@contextlib.contextmanager
def deleted_afterwards(item):
    """Always delete a test table or model, without letting a failed delete hide the first error."""
    first_error = None
    try:
        yield
    except Exception as error:
        first_error = error
    if item.id is not None:  # it has an id only once Hopsworks has registered it
        try:
            item.delete()
        except Exception as error:
            before = f"{describe(first_error)}; " if first_error else ""
            problem = f"'{TEST_NAME}' could not be deleted: {type(error).__name__}"
            raise CheckFailed(before + problem) from None
    if first_error:
        raise first_error


def check_registry(project) -> str:
    """Save a tiny model, then delete it."""
    registry = project.get_model_registry()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        Path(folder, "model.txt").write_text("a tiny test model", encoding="utf-8")
        model = registry.python.create_model(name=TEST_NAME, description="Deleted after the check")
        with deleted_afterwards(model):
            start = time.perf_counter()
            try:
                model.save(folder)
            except AttributeError:
                if model.id is None:
                    raise
                # Client 5.2.5 crashes like this when it gives up waiting for the saved model.
                raise CheckFailed(
                    "the model was saved but did not appear in the registry"
                ) from None
            seconds = time.perf_counter() - start
    return f"saved a test model in {seconds:.1f} s, then deleted it"


def check_feature_store(project) -> str:
    """Write 10 rows to a test table, read them back, then delete the table."""
    if not CAN_WRITE_DELTA:
        raise CheckFailed(
            "Delta tables can't be written from Windows. Run this in WSL or on GitHub"
        )
    rows = pd.DataFrame(
        {
            "id": range(10),
            "event_time": pd.date_range("2027-01-01", periods=10, freq="h", tz="UTC"),
            "value": [n / 10 for n in range(10)],
        }
    )
    table = project.get_feature_store().create_feature_group(
        name=TEST_NAME,
        description="Deleted after the check",
        primary_key=["id"],
        event_time="event_time",
        online_enabled=False,
        time_travel_format="DELTA",
        stream=False,  # write directly, without Kafka or a Spark job
        statistics_config=False,
    )
    with deleted_afterwards(table):
        start = time.perf_counter()
        table.insert(rows, wait=True)
        written = time.perf_counter()
        stored = table.read().sort_values("id")
        finished = time.perf_counter()
    if stored["id"].tolist() != rows["id"].tolist() or (
        stored["value"].tolist() != rows["value"].tolist()
    ):
        raise CheckFailed("the rows read back differ from the rows written")
    return f"wrote 10 rows in {written - start:.1f} s, read them in {finished - written:.1f} s"


def describe(error: Exception) -> str:
    """Our own messages are safe to print. Anything else may carry a key in its text."""
    if isinstance(error, CheckFailed | ConfigError):
        return str(error)
    return f"unexpected {type(error).__name__}"


def run_check(service: str, check: Callable[[], str]) -> Result:
    start = time.perf_counter()
    try:
        # The Hopsworks client prints links that contain our project number.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ok, detail = True, check()
    except Exception as error:
        ok, detail = False, describe(error)
    return Result(service, ok, time.perf_counter() - start, detail)


def run_all(checks: dict[str, Callable[[], str]]) -> int:
    results = []
    for service, check in checks.items():
        result = run_check(service, check)
        results.append(result)
        print(
            f"{'PASS' if result.ok else 'FAIL'}  {service:<13} {result.seconds:6.1f} s  "
            f"{result.detail}",
            flush=True,
        )
    passed = sum(result.ok for result in results)
    print(f"{passed} of {len(results)} services passed")
    return 0 if passed == len(results) else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    load_env_file()
    city = load_city()

    def setting(name: str) -> str:
        return require_settings(name)[name]

    project = functools.cache(connect_hopsworks)

    with httpx.Client(timeout=20) as client:
        return run_all(
            {
                "Open-Meteo": lambda: check_open_meteo(client, city),
                "OpenWeather": lambda: check_openweather(
                    client, city, setting("OPENWEATHER_API_KEY")
                ),
                "AQICN": lambda: check_aqicn(client, setting("AQICN_TOKEN")),
                "Groq": lambda: check_groq(client, setting("GROQ_API_KEY")),
                "Hopsworks": lambda: project() and "connected to the project",
                "Registry": lambda: check_registry(project()),
                "Feature Store": lambda: check_feature_store(project()),
            }
        )


if __name__ == "__main__":
    raise SystemExit(main())
