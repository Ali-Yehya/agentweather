"""The service check reports real failures, and never prints a key while doing it."""

import json
import logging
from datetime import UTC, datetime, timedelta

import certifi
import check_services as cs
import httpx
import psycopg
import pytest

from agentweather.config import load_city

CITY = load_city()
PLANTED_KEY = "not-a-real-key"


def client_returning(status=200, body=None, headers=None):
    def handler(request):
        return httpx.Response(status, json=body, headers=headers)

    return httpx.Client(transport=httpx.MockTransport(handler))


def aqicn_body(reading_time, aqi=151):
    return {
        "status": "ok",
        "data": {"aqi": aqi, "time": {"iso": reading_time.isoformat()}, "city": {"name": "x"}},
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


def test_aqicn_recent_reading_passes_without_publishing_the_reading():
    client = client_returning(200, aqicn_body(datetime.now(UTC) - timedelta(hours=1)))

    detail = cs.check_aqicn(client, PLANTED_KEY)

    assert "1.0 hours old" in detail
    assert "151" not in detail  # the log is public, and AQICN's terms forbid passing data on


def test_aqicn_station_without_a_value_is_a_failure():
    client = client_returning(200, aqicn_body(datetime.now(UTC), aqi="-"))

    with pytest.raises(cs.CheckFailed, match="no AQI value"):
        cs.check_aqicn(client, PLANTED_KEY)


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


@pytest.fixture
def database(monkeypatch, postgres):
    """Point the check at the throwaway database, and give the test its own connection to it."""
    monkeypatch.setattr(cs, "connect_database", lambda: psycopg.connect(postgres, autocommit=True))
    with psycopg.connect(postgres, autocommit=True) as connection:
        yield connection


def tables_left(connection):
    found = connection.execute("SELECT tablename FROM pg_tables WHERE tablename = 'service_check'")
    return found.fetchall()


def test_database_check_names_the_version(database):
    assert "PostgreSQL 1" in cs.check_database()


def test_feature_store_check_writes_twice_and_leaves_nothing_behind(database):
    assert "10 rows twice" in cs.check_feature_store()
    assert tables_left(database) == []


def test_feature_store_check_notices_when_a_repeated_write_does_not_win(database, monkeypatch):
    monkeypatch.setattr(
        cs, "WRITE_ROW", "INSERT INTO service_check VALUES (%s, %s) ON CONFLICT DO NOTHING"
    )

    with pytest.raises(cs.CheckFailed, match="differ"):
        cs.check_feature_store()

    assert tables_left(database) == []


def test_registry_check_saves_a_file_and_leaves_nothing_behind(database):
    assert "same file came back" in cs.check_registry()
    assert tables_left(database) == []


def test_registry_check_notices_a_file_that_changed(database, monkeypatch):
    monkeypatch.setattr(cs, "READ_MODEL", "SELECT file || 'x'::bytea, sha256 FROM service_check")

    with pytest.raises(cs.CheckFailed, match="changed"):
        cs.check_registry()


@pytest.mark.parametrize("check", ["check_feature_store", "check_registry"])
def test_a_check_that_breaks_half_way_leaves_nothing_behind(database, monkeypatch, check):
    monkeypatch.setattr(cs, "WRITE_ROW", "INSERT INTO no_such_table VALUES (%s, %s)")
    monkeypatch.setattr(cs, "READ_MODEL", "SELECT nothing FROM service_check")

    assert not cs.run_check("Example", getattr(cs, check)).ok
    assert tables_left(database) == []


def test_the_connection_checks_the_server_certificate(monkeypatch):
    used = {}
    # The address Neon gives out only asks for encryption, which any server can offer.
    monkeypatch.setenv("DATABASE_URL", "postgresql://db.test/main?sslmode=require")
    monkeypatch.setattr(psycopg, "connect", lambda address, **options: used.update(options))

    cs.connect_database()

    assert used["sslmode"] == "verify-full"
    assert used["sslrootcert"] == certifi.where()


def test_a_failed_connection_never_prints_the_address(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", f"postgresql://owner:{PLANTED_KEY}@127.0.0.1:1/main")

    exit_code = cs.run_all({"Database": cs.check_database})

    printed = capsys.readouterr()
    assert exit_code == 1
    assert "OperationalError" in printed.out
    assert PLANTED_KEY not in printed.out + printed.err
    assert "owner" not in printed.out + printed.err
