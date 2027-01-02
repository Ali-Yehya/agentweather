"""Keys are removed from every text that can be logged, raised or saved."""

import logging
import subprocess
import sys

import pytest

from agentweather.guardrails.redact import HIDDEN, hide_keys_in_logs, redact

PLANTED = "not/a real+key"


@pytest.fixture
def planted_key(monkeypatch):
    monkeypatch.setenv("OPENWEATHER_API_KEY", PLANTED)


@pytest.fixture
def clean_logging():
    factory, hook = logging.getLogRecordFactory(), sys.excepthook
    yield
    logging.setLogRecordFactory(factory)
    sys.excepthook = hook


@pytest.mark.parametrize("written", [PLANTED, "not%2Fa%20real%2Bkey", "not%2Fa+real%2Bkey"])
def test_a_key_we_hold_is_hidden_plain_and_as_written_in_a_url(planted_key, written):
    assert redact(f"failed: https://x.test/data?q={written}&lat=1") == (
        f"failed: https://x.test/data?q={HIDDEN}&lat=1"
    )


@pytest.mark.parametrize(
    ("text", "safe"),
    [
        ("GET https://x.test/w?lat=1&appid=abc123&units=metric", f"appid={HIDDEN}&units=metric"),
        ("GET https://x.test/feed/?token=abc123", f"token={HIDDEN}"),
        ("{'Authorization': 'Bearer abc123'}", f"Bearer {HIDDEN}"),
        ("Authorization: ApiKey abc123", f"ApiKey {HIDDEN}"),
        ("bad key gsk_abc123 given", f"bad key {HIDDEN} given"),
        ("postgresql://owner:abc123@db.test/main", f"postgresql://{HIDDEN}@db.test/main"),
        ("login with npg_abc123 failed", f"login with {HIDDEN} failed"),
    ],
)
def test_a_key_we_do_not_hold_is_hidden_by_where_it_stands(text, safe):
    cleaned = redact(text)

    assert "abc123" not in cleaned
    assert safe in cleaned


@pytest.mark.parametrize("written", [f"{PLANTED} and {PLANTED}", "appid=abc123 then appid=abc123"])
def test_every_copy_of_a_key_is_hidden(planted_key, written):
    cleaned = redact(written)

    assert cleaned.count(HIDDEN) == 2
    assert PLANTED not in cleaned and "abc123" not in cleaned


def test_our_own_key_in_an_address_is_replaced_once(planted_key):
    assert redact(f"/w?appid={PLANTED}&units=metric") == f"/w?appid={HIDDEN}&units=metric"


@pytest.mark.parametrize("text", ["cannot open {address}", "wrong password {password} for owner"])
def test_the_database_address_and_its_password_alone_are_hidden(monkeypatch, text):
    planted = "not-a-real-key"
    address = f"postgresql://owner:{planted}@db.test/main"
    monkeypatch.setenv("DATABASE_URL", address)

    cleaned = redact(text.format(address=address, password=planted))

    assert HIDDEN in cleaned
    assert planted not in cleaned


def test_ordinary_text_is_left_alone():
    text = "Open-Meteo: 72 hours at https://x.test:443/a, 2 gaps, max tokens 8000, key event_time"

    assert redact(text) == text


def test_logs_from_any_library_are_cleaned(planted_key, clean_logging, caplog):
    hide_keys_in_logs()
    caplog.set_level(logging.DEBUG)

    logging.getLogger("some.library").info("GET %s", f"https://x.test/?q={PLANTED}")
    try:
        raise ValueError(f"cannot open {PLANTED}")
    except ValueError:
        logging.getLogger("another").exception("it broke")

    assert "GET https://x.test/" in caplog.text
    assert "ValueError" in caplog.text
    assert PLANTED not in caplog.text


def test_a_badly_written_log_line_does_not_stop_the_program(clean_logging, caplog):
    hide_keys_in_logs()

    logging.getLogger("some.library").warning("%d hours", "appid=abc123")

    assert "%d hours" in caplog.text
    assert "abc123" not in caplog.text


def test_an_error_that_stops_the_program_is_printed_without_the_key():
    code = (
        "from agentweather.guardrails.redact import hide_keys_in_logs\n"
        "hide_keys_in_logs()\n"
        "raise RuntimeError('no answer from https://x.test/?appid=' + 'abc' + '123')\n"
    )

    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)  # noqa: S603

    assert done.returncode == 1
    assert "RuntimeError" in done.stderr
    assert "abc123" not in done.stderr
