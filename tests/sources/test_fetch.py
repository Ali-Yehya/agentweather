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

    assert set(client.calls[0].extensions["timeout"].values()) == {20}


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
    assert waits == [2, 4]


def test_the_wait_a_server_asks_for_is_respected(waits):
    get_json(
        client_for(httpx.Response(429, headers={"retry-after": "7"}), ok()), "Example", URL, {}
    )

    assert waits == [7]


def test_a_very_long_wait_is_not_worth_it(waits):
    client = client_for(httpx.Response(429, headers={"retry-after": "31"}))

    with pytest.raises(SourceError, match="HTTP 429"):
        get_json(client, "Example", URL, {})

    assert waits == []


def test_our_own_mistake_is_not_repeated_and_the_reason_is_shown(waits):
    client = client_for(httpx.Response(400, json={"reason": "unknown\nvariable"}))

    with pytest.raises(SourceError, match="HTTP 400.*unknown.*variable"):
        get_json(client, "Example", URL, {})

    assert len(client.calls) == 1


def streaming(part, count, **options):
    """A client whose answer comes in parts, and a list that shows how many were really sent."""
    sent = []

    def parts():
        for _ in range(count):
            sent.append(part)
            yield part

    answer = httpx.Response(200, content=parts(), **options)
    return httpx.Client(transport=httpx.MockTransport(lambda request: answer)), sent


def test_reading_stops_soon_after_the_size_limit():
    client, sent = streaming(b"x" * 1_000_000, 50)

    with pytest.raises(SourceError, match="larger than"):
        get_json(client, "Example", URL, {})

    assert len(sent) == 6


def test_an_answer_that_drips_in_slowly_is_given_up(monkeypatch):
    clock = iter(range(0, 10_000, 19))  # every part takes 19 seconds, just under the timeout
    monkeypatch.setattr(fetch, "monotonic", lambda: next(clock))
    client, sent = streaming(b" ", 500)

    with pytest.raises(SourceError, match="took too long"):
        get_json(client, "Example", URL, {})

    assert len(sent) < 10


def test_compressed_answers_are_refused_because_they_can_hide_their_size():
    client, sent = streaming(b"x", 1, headers={"content-encoding": "gzip"})

    with pytest.raises(SourceError, match="compressed"):
        get_json(client, "Example", URL, {})

    assert sent == []


def test_we_ask_for_an_answer_that_is_not_compressed(waits):
    client = client_for(ok())

    get_json(client, "Example", URL, {})

    assert client.calls[0].headers["accept-encoding"] == "identity"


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


def test_a_key_is_hidden_even_where_a_long_message_is_cut(monkeypatch):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)

    for length in range(150, 205):
        answer = httpx.Response(401, json={"message": "x" * length + " " + KEY})
        with pytest.raises(SourceError) as error:
            get_json(client_for(answer), "Example", URL, {})

        assert "not-a" not in str(error.value)
        assert len(str(error.value)) < 250


def test_an_error_shows_the_words_of_the_service_but_never_its_data(waits):
    body = {"status": "error", "data": {"aqi": 987}, "other": 987}

    with pytest.raises(SourceError, match="HTTP 500") as error:
        get_json(client_for(httpx.Response(500, json=body)), "Example", URL, {})

    assert "987" not in str(error.value)
