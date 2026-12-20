"""The script that tries the real translation model, with hand-written answers: nothing is sent here."""

import importlib.util
import json
from pathlib import Path

import pytest
from andaaz.draft import build_draft
from andaaz.model_client import ModelUnavailable
from andaaz.saved_parts import SavedRecipe
from checker_helpers import labelled_recipe
from model_fakes import KEY, refusal, reply

spec = importlib.util.spec_from_file_location(
    "record_translations", Path(__file__).parents[2] / "scripts" / "record_translations.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def a_draft():
    return build_draft(SavedRecipe(parts=labelled_recipe("paune do katori chawal daalo")))


def model_says(*sentences):
    """One sentence for each request, for step 1."""
    left = list(sentences)
    return lambda url, headers, body: reply({"steps": [{"step": 1, "sentence": left.pop(0)}], "guesses": []})


def test_both_tries_are_kept_with_the_reason_and_the_key_is_not(capsys):
    waits = []
    send = script.CountedSend(model_says("Add 2 katori rice.", "Add 1 3/4 katori rice."), waits.append)
    saved = script.record(a_draft(), lambda: KEY, send)
    first, second = saved["steps"][0]["given"]
    assert "number_not_said: 2" in first["failed"] and second["failed"] == ""
    assert saved["steps"][0]["by"] == "model" and waits == [script.SECONDS_BETWEEN]
    assert KEY not in json.dumps(saved)
    script.print_report(saved)
    assert "passed at once: 0 of 1; after one retry: 1 of 1 asked" in capsys.readouterr().out


def test_it_never_sends_more_than_it_promised():
    send = script.CountedSend(lambda *request: refusal(500), lambda seconds: None)
    for _ in range(script.MOST_SENDS):
        send("url", {}, json.dumps({"messages": [{}, {"content": '{"steps": []}'}]}).encode())
    with pytest.raises(ModelUnavailable):
        send("url", {}, b"{}")
    assert len(send.calls) == script.MOST_SENDS == 6


def test_a_model_that_is_down_is_reported_and_nothing_breaks():
    saved = script.record(a_draft(), lambda: KEY, script.CountedSend(lambda *request: refusal(403), lambda s: None))
    assert saved["status"] == "unavailable" and saved["steps"][0]["given"] == []


def test_an_earlier_run_is_never_written_over(tmp_path):
    assert script.new_file(tmp_path).name == "translations.json"
    (tmp_path / "translations.json").write_text("{}", encoding="utf-8")
    assert script.new_file(tmp_path).name == "translations_2.json"
