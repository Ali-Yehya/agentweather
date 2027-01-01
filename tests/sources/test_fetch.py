"""One careful way to ask a source for data: it either gives a JSON object or a clear error."""

import httpx
import pytest

from agentweather.sources import fetch
from agentweather.sources.fetch import SourceError, get_json

URL = "https://api.example.test/data"
KEY = "not-a-real-key"


@pytest.fixture
def waits(monkeypatch):
    """Record the pauses between attempts instead of really waiting."""
    pauses = []
    monkeypatch.setattr(fetch, "sleep", pauses.append)
    return pauses


def client_for(*answers):
    """Give these answers in turn. An exception is raised, anything else is returned."""
    calls = []

    def handler(request):
        calls.append(request)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer.status_code, headers=answer.headers, content=answer.content)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.calls = calls
    return client


def ok(**options):
    return httpx.Response(200, json={"hours": 3}, **options)


def test_a_good_answer_comes_back_as_a_dict(waits):
    assert get_json(client_for(ok()), "Example", URL, {"lat": 1}) == {"hours": 3}
    assert waits == []


def test_plain_http_is_refused_before_anything_is_sent():
    client = client_for(ok())

    with pytest.raises(SourceError, match="https"):
        get_json(client, "Example", "http://api.example.test/data", {"appid": KEY})

    assert client.calls == []


def test_a_redirect_is_not_followed(waits):
    client = client_for(httpx.Response(302, headers={"location": "http://elsewhere.test"}))

    with pytest.raises(SourceError, match="HTTP 302"):
        get_json(client, "Example", URL, {})

    assert len(client.calls) == 1


def test_every_request_has_a_timeout():
    client = client_for(ok())
    client.timeout = None

    get_json(client, "Example", URL, {})

    assert all(client.calls[0].extensions["timeout"].values())


@pytest.mark.parametrize(
    "first",
    [
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("down"),
        httpx.Response(429),
        httpx.Response(503),
    ],
    ids=["timeout", "no connection", "rate limited", "server error"],
)
def test_a_short_problem_is_tried_again(waits, first):
    assert get_json(client_for(first, ok()), "Example", URL, {}) == {"hours": 3}
    assert len(waits) == 1


@pytest.mark.parametrize(
    ("answer", "text"),
    [(httpx.ReadTimeout("slow"), "ReadTimeout"), (httpx.Response(429), "HTTP 429")],
)
def test_a_lasting_problem_stops_after_three_tries(waits, answer, text):
    client = client_for(answer)

    with pytest.raises(SourceError, match=text):
        get_json(client, "Example", URL, {})

    assert len(client.calls) == 3
    assert len(waits) == 2


def test_the_wait_a_server_asks_for_is_respected(waits):
    get_json(
        client_for(httpx.Response(429, headers={"retry-after": "7"}), ok()), "Example", URL, {}
    )

    assert waits == [7]


def test_a_very_long_wait_is_not_worth_it(waits):
    client = client_for(httpx.Response(429, headers={"retry-after": "3600"}))

    with pytest.raises(SourceError, match="HTTP 429"):
        get_json(client, "Example", URL, {})

    assert waits == []


def test_our_own_mistake_is_not_repeated_and_the_reason_is_shown(waits):
    client = client_for(httpx.Response(400, json={"reason": "unknown\nvariable"}))

    with pytest.raises(SourceError, match="HTTP 400.*unknown.*variable"):
        get_json(client, "Example", URL, {})

    assert len(client.calls) == 1


def test_an_answer_that_is_too_large_is_dropped(waits, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)

    with pytest.raises(SourceError, match="larger than"):
        get_json(client_for(httpx.Response(200, content=b"x" * 1001)), "Example", URL, {})


@pytest.mark.parametrize(
    "body",
    [b"", b"<html>busy</html>", b"[1, 2]", b'{"hours": ', b"\xff\xfe", b"[" * 200_000],
    ids=["empty", "a web page", "a list", "cut off", "not text", "nested too deep"],
)
def test_an_answer_that_is_not_a_json_object_is_refused(waits, body):
    with pytest.raises(SourceError, match="not a JSON object"):
        get_json(client_for(httpx.Response(200, content=body)), "Example", URL, {})


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError(f"cannot reach {URL}?appid={KEY}"),
        httpx.Response(401, text=f"bad key: appid={KEY}"),
        httpx.Response(500, text=f"token={KEY}"),
    ],
)
def test_no_error_ever_shows_the_key(waits, answer):
    with pytest.raises(SourceError) as error:
        get_json(client_for(answer), "Example", URL, {"appid": KEY})

    assert KEY not in str(error.value)
    assert "Example" in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None
