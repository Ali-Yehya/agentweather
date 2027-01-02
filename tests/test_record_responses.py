"""Saved answers never hold a key."""

import json
import logging
import sys

import httpx
import record_responses as rr

KEY = "not-a-real-key"


def test_a_key_in_an_answer_is_hidden_before_it_is_saved(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)
    answer = {"list": [1, 2], "self": f"https://x.test/?appid={KEY}", "note": f"for {KEY}"}

    rr.save_answer(tmp_path / "answer.json", answer)

    saved = (tmp_path / "answer.json").read_text(encoding="utf-8")
    assert KEY not in saved
    assert json.loads(saved)["list"] == [1, 2]


def test_the_whole_command_saves_and_prints_no_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)
    monkeypatch.setattr(rr, "load_env_file", lambda: None)
    monkeypatch.setattr(rr, "FOLDER", tmp_path)
    echo = httpx.MockTransport(lambda request: httpx.Response(200, json={"u": str(request.url)}))
    client = httpx.Client(transport=echo)
    monkeypatch.setattr(rr.httpx, "Client", lambda: client)
    factory, hook = logging.getLogRecordFactory(), sys.excepthook
    try:
        rr.main()
        record = logging.getLogger("x").makeRecord("x", 20, "f", 1, f"?appid={KEY}", (), None)
    finally:
        logging.setLogRecordFactory(factory)
        sys.excepthook = hook

    saved = {path.name: path.read_text(encoding="utf-8") for path in tmp_path.iterdir()}
    assert len(saved) == 5
    assert "appid=[key-hidden]" in saved["openweather_pollution.json"]
    assert KEY not in "".join(saved.values()) + capsys.readouterr().out + record.getMessage()
