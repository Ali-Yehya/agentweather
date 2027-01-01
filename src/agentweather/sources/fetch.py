"""The one way this project asks a data source for something.

HTTPS only, always with a timeout, never more than MAX_BYTES, and never a key in an error message.
"""

import json
from time import sleep

import httpx
import pandas as pd

from agentweather.guardrails.redact import redact

TIMEOUT_SECONDS = 20
MAX_BYTES = 5_000_000  # a month of hourly data is well under 1 MB
ATTEMPTS = 3
LONGEST_WAIT_SECONDS = 30


class SourceError(RuntimeError):
    """A source gave us nothing usable. The message names the source and never holds a key."""

    def __init__(self, source: str, problem: str) -> None:
        super().__init__(redact(f"{source}: {' '.join(problem.split())}"))


def get_json(client: httpx.Client, source: str, url: str, params: dict) -> dict:
    """Return the JSON object at this address, or raise SourceError."""
    if not url.startswith("https://"):
        raise SourceError(source, "only https addresses are allowed")

    for attempt in range(1, ATTEMPTS + 1):
        wait = 2**attempt
        try:
            status, headers, body = _read(client, source, url, params)
        except httpx.HTTPError as error:
            # Its text can hold the full address, so only its type is used.
            problem = f"no answer ({type(error).__name__})"
        else:
            if status == 200:
                return _parse(source, body)
            problem = f"HTTP {status} {body[:200].decode('utf-8', errors='replace')}"
            if status != 429 and status < 500:
                break  # our request is wrong, and sending it again would not help
            if headers.get("retry-after", "").isdigit():
                wait = int(headers["retry-after"])
        if attempt == ATTEMPTS or wait > LONGEST_WAIT_SECONDS:
            break
        sleep(wait)
    raise SourceError(source, problem)


def _read(client: httpx.Client, source: str, url: str, params: dict):
    with client.stream(
        "GET", url, params=params, timeout=TIMEOUT_SECONDS, follow_redirects=False
    ) as response:
        body = b""
        for part in response.iter_bytes():
            body += part
            if len(body) > MAX_BYTES:
                raise SourceError(source, f"the answer is larger than {MAX_BYTES} bytes")
        return response.status_code, response.headers, body


def _parse(source: str, body: bytes) -> dict:
    try:
        answer = json.loads(body)
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        raise SourceError(source, "the answer is not a JSON object")
    return answer


def to_table(source: str, times: list, columns: dict[str, list], unit: str | None = None):
    """Build a table with UTC times and number columns, or raise SourceError.

    Times are ISO texts, or seconds since 1970 when unit is "s". None becomes a missing value.
    A time is rounded down to the hour it was measured in. Rounding up could put a reading from
    10:40 in the hour 11:00, which has not happened yet.
    """
    try:
        table = pd.DataFrame(columns, dtype=object).apply(pd.to_numeric).astype(float)
        times = pd.to_datetime(times, utc=True, unit=unit, format=None if unit else "ISO8601")
        table.insert(0, "event_time", times.floor("h"))
    except (ValueError, TypeError, OverflowError) as error:
        raise SourceError(source, f"unusable values ({type(error).__name__})") from None
    if table.empty or table["event_time"].isna().any():
        raise SourceError(source, "the answer has no hours, or an hour without a time")
    return table


def keep_range(source: str, table: pd.DataFrame, start, end) -> pd.DataFrame:
    """Keep the hours from start to end, both included."""
    kept = table[table["event_time"].between(start, end)].reset_index(drop=True)
    if kept.empty:
        raise SourceError(source, "the answer has none of the hours we asked for")
    return kept
