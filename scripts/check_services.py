"""Make one real call to every service the project depends on, and time it.

Run:  uv run python scripts/check_services.py

OpenWeather and AQICN take their key in the URL, and httpx puts the full URL in its error messages
and its log lines. So this script never prints an exception's text, only its type or status code.
"""

import logging
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from agentweather.config import City, ConfigError, load_city, load_env_file, require_settings

AQICN_STATION = "A401143"  # University of Karachi
GROQ_MODEL = "openai/gpt-oss-20b"
STALE_AFTER_HOURS = 24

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
    reading_time = datetime.fromisoformat(body["data"]["time"]["iso"])
    hours_old = (datetime.now(UTC) - reading_time).total_seconds() / 3600
    if hours_old > STALE_AFTER_HOURS:
        raise CheckFailed(f"station {AQICN_STATION}: last reading is {hours_old:.0f} hours old")
    return f"station {AQICN_STATION}: AQI {body['data']['aqi']}, {hours_old:.1f} hours old"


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


def run_check(service: str, check: Callable[[], str]) -> Result:
    start = time.perf_counter()
    try:
        ok, detail = True, check()
    except (CheckFailed, ConfigError) as error:
        ok, detail = False, str(error)
    except Exception as error:  # anything else may carry a key in its text
        ok, detail = False, f"unexpected {type(error).__name__}"
    return Result(service, ok, time.perf_counter() - start, detail)


def run_all(checks: dict[str, Callable[[], str]]) -> int:
    results = []
    for service, check in checks.items():
        result = run_check(service, check)
        results.append(result)
        print(
            f"{'PASS' if result.ok else 'FAIL'}  {service:<12} {result.seconds:6.1f} s  "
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

    with httpx.Client(timeout=20) as client:
        return run_all(
            {
                "Open-Meteo": lambda: check_open_meteo(client, city),
                "OpenWeather": lambda: check_openweather(
                    client, city, setting("OPENWEATHER_API_KEY")
                ),
                "AQICN": lambda: check_aqicn(client, setting("AQICN_TOKEN")),
                "Groq": lambda: check_groq(client, setting("GROQ_API_KEY")),
            }
        )


if __name__ == "__main__":
    raise SystemExit(main())
