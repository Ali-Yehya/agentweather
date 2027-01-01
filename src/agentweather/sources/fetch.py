"""The one way this project asks a data source for something.

HTTPS only, always with a timeout, never more than MAX_BYTES, and never a key in an error message.
"""

import json
from time import sleep

import httpx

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
