"""Terminal screenshots show real output, and are refused if they would show a key."""

import capture_terminal as ct
import pytest


def test_a_key_from_the_env_file_in_the_output_is_refused():
    with pytest.raises(SystemExit, match="GROQ_API_KEY"):
        ct.refuse_secrets(
            "sent planted-groq-value to server", {"GROQ_API_KEY": "planted-groq-value"}
        )


def test_output_without_keys_is_allowed():
    ct.refuse_secrets("10 passed", {"GROQ_API_KEY": "planted-groq-value", "AQICN_TOKEN": ""})


def test_the_page_holds_the_command_the_output_and_the_time():
    page = ct.to_html("uv run pytest", "\x1b[32m10 passed\x1b[0m <b>", 0, "2027-01-01 17:00 PKT")

    assert "uv run pytest" in page
    assert "10 passed" in page
    assert "&lt;b&gt;" in page
    assert "exit code 0" in page
    assert "2027-01-01 17:00 PKT" in page
