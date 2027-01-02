"""Terminal screenshots show real output, and are refused if they would show something private."""

import sys

import capture_terminal as ct
import pytest

KEYS = [("GROQ_API_KEY", "not-a-real-key"), ("AQICN_TOKEN", ""), ("OPENWEATHER_API_KEY", None)]


@pytest.mark.parametrize(
    "text",
    [
        "sent not-a-real-key to server",
        "sent not-a-re\nal-key to server",
        "sent not-a-\x1b[31mreal\x1b[0m-key to server",
    ],
    ids=["plain", "split by a line wrap", "split by a colour code"],
)
def test_a_key_in_the_text_is_refused_by_name(text):
    with pytest.raises(SystemExit, match="GROQ_API_KEY") as refusal:
        ct.refuse_private(text, KEYS)

    assert "not-a-real-key" not in str(refusal.value)


def test_the_database_password_is_refused_even_without_the_rest_of_its_address(tmp_path):
    planted = "not-a-real-key"
    (tmp_path / ".env.example").write_text("DATABASE_URL=\n")
    (tmp_path / ".env").write_text(f"DATABASE_URL=postgresql://owner:{planted}@db.test/main\n")

    with pytest.raises(SystemExit, match="DATABASE_URL"):
        ct.refuse_private(f"login failed with {planted}", ct.known_keys(tmp_path))


def test_ordinary_text_is_allowed():
    ct.refuse_private("10 passed", KEYS)


def test_keys_are_taken_from_the_env_file_and_from_the_environment(monkeypatch, tmp_path):
    (tmp_path / ".env.example").write_text("GROQ_API_KEY=\n")
    (tmp_path / ".env").write_text("GROQ_API_KEY=from-file\n")
    monkeypatch.setenv("GROQ_API_KEY", "from-environment")

    known = ct.known_keys(tmp_path)

    assert ("GROQ_API_KEY", "from-file") in known
    assert ("GROQ_API_KEY", "from-environment") in known


@pytest.mark.parametrize("where", ["command", "output"])
def test_nothing_is_printed_or_saved_when_a_key_would_show(monkeypatch, capsys, where):
    # The key is split in the source so that only the output, or only the command, holds it.
    code = "print('not-a-' + 'real-key')" if where == "output" else "'not-a-real-key'"
    monkeypatch.setattr(ct, "known_keys", lambda root: KEYS)
    monkeypatch.setattr(ct, "save_image", lambda *args: pytest.fail("an image was saved"))
    monkeypatch.setattr(sys, "argv", ["capture_terminal.py", "x.png", sys.executable, "-c", code])

    with pytest.raises(SystemExit, match="GROQ_API_KEY"):
        ct.main()

    assert "not-a-real-key" not in capsys.readouterr().out


def test_a_browser_that_saves_nothing_is_an_error_and_keeps_the_old_image(monkeypatch, tmp_path):
    target = tmp_path / "old.png"
    target.write_bytes(b"old image")
    monkeypatch.setattr(ct.shutil, "which", lambda name: "browser")
    monkeypatch.setattr(ct.subprocess, "run", lambda *args, **options: None)

    with pytest.raises(SystemExit, match="no image"):
        ct.save_image("<code>x</code>", target)

    assert target.read_bytes() == b"old image"


def test_the_page_holds_the_command_the_output_and_the_time():
    page = ct.to_html("uv run pytest", "\x1b[32m10 passed\x1b[0m <b>", 0, "2027-01-01 17:00 PKT")

    assert "uv run pytest" in page
    assert "10 passed" in page
    assert "&lt;b&gt;" in page
    assert "exit code 0" in page
    assert "2027-01-01 17:00 PKT" in page
