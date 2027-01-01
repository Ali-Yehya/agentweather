"""The service check reports real failures, and never prints a key while doing it."""

import json
import logging
from datetime import UTC, datetime, timedelta

import check_services as cs
import httpx
import pytest

from agentweather.config import load_city

CITY = load_city()
PLANTED_KEY = "not-a-real-key"


def client_returning(status=200, body=None, headers=None):
    def handler(request):
        return httpx.Response(status, json=body, headers=headers)

    return httpx.Client(transport=httpx.MockTransport(handler))


def aqicn_body(reading_time):
    return {
        "status": "ok",
        "data": {"aqi": 151, "time": {"iso": reading_time.isoformat()}, "city": {"name": "x"}},
    }


def test_openweather_reports_both_endpoints():
    def handler(request):
        if request.url.path.endswith("air_pollution"):
            return httpx.Response(200, json={"list": [{"components": {"pm2_5": 41.5}}]})
        return httpx.Response(200, json={"main": {"temp": 19.2}})

    client = httpx.Client(transport=httpx.MockTransport(handler))

    detail = cs.check_openweather(client, CITY, PLANTED_KEY)

    assert "19.2" in detail
    assert "41.5" in detail


def test_aqicn_error_sent_with_http_200_is_still_a_failure():
    client = client_returning(200, {"status": "error", "data": "Invalid key"})

    with pytest.raises(cs.CheckFailed, match="status 'error'"):
        cs.check_aqicn(client, PLANTED_KEY)


def test_aqicn_station_that_stopped_reporting_is_a_failure():
    client = client_returning(200, aqicn_body(datetime.now(UTC) - timedelta(hours=30)))

    with pytest.raises(cs.CheckFailed, match="30 hours old"):
        cs.check_aqicn(client, PLANTED_KEY)


def test_aqicn_recent_reading_passes():
    client = client_returning(200, aqicn_body(datetime.now(UTC) - timedelta(hours=1)))

    assert "AQI 151" in cs.check_aqicn(client, PLANTED_KEY)


def groq_client(content="ok", finish_reason="stop"):
    def handler(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "model-b"}, {"id": cs.GROQ_MODEL}]})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]},
            headers={"x-ratelimit-limit-requests": "100", "x-ratelimit-limit-tokens": "8000"},
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_groq_reports_models_and_the_limits_from_the_headers():
    detail = cs.check_groq(groq_client(), PLANTED_KEY)

    assert "model-b" in detail
    assert cs.GROQ_MODEL in detail
    assert "100 requests/day" in detail
    assert "8000 tokens/minute" in detail


def test_groq_empty_answer_is_a_failure():
    with pytest.raises(cs.CheckFailed, match="empty answer.*length"):
        cs.check_groq(groq_client(content="", finish_reason="length"), PLANTED_KEY)


def test_http_error_is_reported_by_status_code():
    with pytest.raises(cs.CheckFailed, match="HTTP 401"):
        cs.check_openweather(client_returning(401, {"cod": 401}), CITY, PLANTED_KEY)


def test_a_failed_request_never_prints_the_key(capsys, caplog):
    def handler(request):
        raise httpx.ConnectError(f"cannot reach {request.url}", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    caplog.set_level(logging.DEBUG)

    result = cs.run_check("OpenWeather", lambda: cs.check_openweather(client, CITY, PLANTED_KEY))

    printed = capsys.readouterr()
    assert not result.ok
    assert "ConnectError" in result.detail
    assert PLANTED_KEY not in printed.out + printed.err + caplog.text + repr(result)


def test_a_successful_request_never_logs_the_key(caplog):
    caplog.set_level(logging.INFO)
    client = client_returning(200, aqicn_body(datetime.now(UTC)))

    cs.check_aqicn(client, PLANTED_KEY)

    assert PLANTED_KEY not in caplog.text


def test_an_unexpected_error_shows_its_type_but_not_its_text():
    def broken():
        raise ValueError(f"bad value {PLANTED_KEY}")

    result = cs.run_check("Example", broken)

    assert not result.ok
    assert "ValueError" in result.detail
    assert PLANTED_KEY not in result.detail


def test_one_broken_service_does_not_stop_the_others(capsys):
    def broken():
        raise cs.CheckFailed("HTTP 500")

    exit_code = cs.run_all({"First": broken, "Second": lambda: "fine"})

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "FAIL" in output
    assert "fine" in output


def test_exit_code_is_zero_when_every_service_works():
    assert cs.run_all({"Only": lambda: "fine"}) == 0


def test_open_meteo_without_the_hours_we_need_is_a_failure():
    body = json.loads('{"hourly": {"time": [], "us_aqi": [], "temperature_2m": []}}')

    with pytest.raises(cs.CheckFailed, match="no hourly values"):
        cs.check_open_meteo(client_returning(200, body), CITY)
