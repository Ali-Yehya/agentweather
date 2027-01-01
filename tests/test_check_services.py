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


class FakeTable:
    """Like the real table, it gets an id when it is registered, before any data is written."""

    def __init__(self, lose_rows=0, insert_error=None, read_error=None, delete_error=None):
        self.lose_rows = lose_rows
        self.insert_error, self.read_error = insert_error, read_error
        self.delete_error = delete_error
        self.id, self.deleted = None, False

    def insert(self, frame, wait):
        self.id, self.frame = 7, frame
        if self.insert_error:
            raise self.insert_error

    def read(self):
        if self.read_error:
            raise self.read_error
        # The real store gives no promise about row order.
        return self.frame.iloc[self.lose_rows :].iloc[::-1]

    def delete(self):
        if self.delete_error:
            raise self.delete_error
        self.deleted = True


class FakeModel:
    def __init__(self, fail_on_upload=False, never_appears=False):
        self.fail_on_upload, self.never_appears = fail_on_upload, never_appears
        self.id, self.deleted = None, False

    def save(self, folder):
        if self.fail_on_upload:
            raise RuntimeError("upload broke")
        self.id = "service_check_1"
        if self.never_appears:
            # What the real 5.2.5 client does when it gives up waiting for the model.
            raise AttributeError("'NoneType' object has no attribute 'get_url'")
        return self

    def delete(self):
        if self.id is None:
            raise AttributeError("nothing to delete")
        self.deleted = True


class FakeProject:
    """Only the few calls the check makes. It prints a project link, as the real client does."""

    def __init__(self, table=None, model=None):
        self.table, self.model = table, model
        self.python = self

    def get_feature_store(self):
        print("explore it here https://example.test/p/12345")
        return self

    get_model_registry = get_feature_store

    def create_feature_group(self, **options):
        self.options = options
        return self.table

    def create_model(self, **options):
        return self.model


@pytest.fixture
def delta_available(monkeypatch):
    monkeypatch.setattr(cs, "CAN_WRITE_DELTA", True)


def test_feature_store_check_writes_reads_and_cleans_up(delta_available):
    project = FakeProject(table=FakeTable())

    detail = cs.check_feature_store(project)

    assert "10 rows" in detail
    assert project.table.deleted
    assert project.options["time_travel_format"] == "DELTA"
    assert project.options["online_enabled"] is False


def test_feature_store_check_notices_lost_rows(delta_available):
    project = FakeProject(table=FakeTable(lose_rows=2))

    with pytest.raises(cs.CheckFailed, match="differ"):
        cs.check_feature_store(project)

    assert project.table.deleted


def test_test_table_is_deleted_even_when_reading_breaks(delta_available):
    project = FakeProject(table=FakeTable(read_error=RuntimeError("read broke")))

    assert not cs.run_check("Feature Store", lambda: cs.check_feature_store(project)).ok
    assert project.table.deleted


def test_a_failed_write_is_reported_and_its_empty_table_is_deleted(delta_available):
    project = FakeProject(table=FakeTable(insert_error=ConnectionError("no storage")))

    result = cs.run_check("Feature Store", lambda: cs.check_feature_store(project))

    assert "ConnectionError" in result.detail
    assert project.table.deleted


def test_a_failed_delete_does_not_hide_the_first_error(delta_available):
    table = FakeTable(insert_error=ConnectionError(), delete_error=PermissionError())

    result = cs.run_check("Feature Store", lambda: cs.check_feature_store(FakeProject(table)))

    assert "ConnectionError" in result.detail
    assert "could not be deleted: PermissionError" in result.detail


def test_a_table_left_behind_is_a_failure_even_when_all_else_worked(delta_available):
    table = FakeTable(delete_error=PermissionError())

    with pytest.raises(cs.CheckFailed, match="could not be deleted"):
        cs.check_feature_store(FakeProject(table))


def test_feature_store_check_explains_why_windows_cannot_write(monkeypatch):
    monkeypatch.setattr(cs, "CAN_WRITE_DELTA", False)

    with pytest.raises(cs.CheckFailed, match="WSL"):
        cs.check_feature_store(FakeProject())


def test_registry_check_saves_and_cleans_up():
    project = FakeProject(model=FakeModel())

    assert "saved" in cs.check_registry(project)
    assert project.model.deleted


def test_a_model_that_was_never_saved_is_not_deleted():
    project = FakeProject(model=FakeModel(fail_on_upload=True))

    assert not cs.run_check("Registry", lambda: cs.check_registry(project)).ok
    assert not project.model.deleted


def test_a_model_that_never_shows_up_in_the_registry_is_reported_and_deleted():
    project = FakeProject(model=FakeModel(never_appears=True))

    with pytest.raises(cs.CheckFailed, match="did not appear"):
        cs.check_registry(project)

    assert project.model.deleted


def test_hopsworks_login_checks_the_server_certificate(monkeypatch):
    import hopsworks

    used = {}
    monkeypatch.setenv("HOPSWORKS_API_KEY", PLANTED_KEY)
    monkeypatch.setenv("HOPSWORKS_PROJECT", "example")
    monkeypatch.setattr(hopsworks, "login", lambda **options: used.update(options))

    cs.connect_hopsworks()

    # The client's own default is False, which would send our key to any server that answers.
    assert used["hostname_verification"] is True


def test_project_link_printed_by_the_client_is_hidden(capsys):
    cs.run_all({"Registry": lambda: cs.check_registry(FakeProject(model=FakeModel()))})

    printed = capsys.readouterr()
    assert "12345" not in printed.out + printed.err
