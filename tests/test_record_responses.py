"""Saved answers never hold a key."""

import json

import record_responses as rr

KEY = "not-a-real-key"


def test_a_key_in_an_answer_is_hidden_before_it_is_saved(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENWEATHER_API_KEY", KEY)
    answer = {"list": [1, 2], "self": f"https://x.test/?appid={KEY}", "note": f"for {KEY}"}

    rr.save_answer(tmp_path / "answer.json", answer)

    saved = (tmp_path / "answer.json").read_text(encoding="utf-8")
    assert KEY not in saved
    assert json.loads(saved)["list"] == [1, 2]
