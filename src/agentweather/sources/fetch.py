"""The one way this project asks a data source for something.

HTTPS only, always with time limits, never more than MAX_BYTES, and never a key in an error message.
"""

import json
from time import monotonic, sleep

import httpx
import pandas as pd

from agentweather.guardrails.redact import redact

TIMEOUT_SECONDS = 20  # without hearing anything
LONGEST_ANSWER_SECONDS = 60  # for the whole answer, in case it drips in
MAX_BYTES = 5_000_000  # a month of hourly data is well under 1 MB
ATTEMPTS = 3
LONGEST_WAIT_SECONDS = 30
LONGEST_MESSAGE = 200


class SourceError(RuntimeError):
    """A source gave us nothing usable. The message names the source and never holds a key."""

    def __init__(self, source: str, problem: str) -> None:
        # Keys go first. Cutting first could leave half a key, which redact would not recognise.
        safe = redact(" ".join(problem.split()))
        super().__init__(f"{source}: {safe[:LONGEST_MESSAGE]}")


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
            answer = _parse(body)
            if status == 200 and answer is None:
                raise SourceError(source, "the answer is not a JSON object")
            if status == 200:
                return answer
            problem = f"HTTP {status}, {reason_given(answer)}"
            if status != 429 and status < 500:
                break  # our request is wrong, and sending it again would not help
            if headers.get("retry-after", "").isdigit():
                wait = int(headers["retry-after"])
        if attempt == ATTEMPTS or wait > LONGEST_WAIT_SECONDS:
            break
        sleep(wait)
    raise SourceError(source, problem)


def reason_given(answer: dict | None) -> str:
    """What the service itself says about an error. Only text: data could be an AQICN reading."""
    for name in ("reason", "message", "data"):
        if answer and isinstance(answer.get(name), str):
            return answer[name]
    return "no reason given"


def _read(client: httpx.Client, source: str, url: str, params: dict):
    started = monotonic()
    with client.stream(
        "GET",
        url,
        params=params,
        headers={"accept-encoding": "identity"},
        timeout=TIMEOUT_SECONDS,
        follow_redirects=False,
    ) as response:
        # A few compressed bytes can unpack to gigabytes before we could count them.
        if "content-encoding" in response.headers:
            raise SourceError(source, "the answer is compressed, and we asked for plain text")
        body = b""
        for part in response.iter_bytes():
            body += part
            if len(body) > MAX_BYTES:
                raise SourceError(source, f"the answer is larger than {MAX_BYTES} bytes")
            if monotonic() - started > LONGEST_ANSWER_SECONDS:
                raise SourceError(source, "the answer took too long")
        return response.status_code, response.headers, body


def _parse(body: bytes) -> dict | None:
    try:
        answer = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return answer if isinstance(answer, dict) else None


def to_table(source: str, times: list, columns: dict[str, list], unit: str | None = None):
    """Build a table with UTC times and number columns, or raise SourceError.

    Times are ISO texts, or seconds since 1970 when unit is "s". None becomes a missing value.
    A time is rounded down to the hour it was measured in. Rounding up could put a reading from
    10:40 in the hour 11:00, which has not happened yet.
    """
    for values in (times, *columns.values()):
        # Pandas would silently repeat a single value for every hour.
        if not isinstance(values, list):
            raise SourceError(source, "a list of values is missing")
    for values in columns.values():
        # Pandas would silently read True as 1.
        if not all(value is None or type(value) in (int, float) for value in values):
            raise SourceError(source, "a value is not a number")
    try:
        table = pd.DataFrame(columns, dtype=float)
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
