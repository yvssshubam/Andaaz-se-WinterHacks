"""The comparison itself, with HAND-WRITTEN answers. They say nothing about the real models."""

import json
import sys

import pytest
from checker_helpers import TESTS
from model_fakes import reply

sys.path.insert(0, str(TESTS / "eval"))
import model_compare as compare_models

if not (compare_models.FIXTURE / "part-01.transcribe.json").is_file():
    pytest.skip("live run 1 is not in git", allow_module_level=True)

if not compare_models.KEY.is_file():
    pytest.skip("tests/eval/live_run1_key.json is local only (in .gitignore) and is not here", allow_module_level=True)

KEY = json.loads(compare_models.KEY.read_text(encoding="utf-8"))


def line(segment_id, kind, action=(), items=()):
    return {"line": segment_id, "kind": kind, "action": list(action), "cue": [], "sense": "none",
            "items": [{"ingredient": i, "amount": a} for i, a in items]}


RIGHT = [line("S41", "add", [6, 7], [([4], [2, 3])]), line("S4", "chatter")]
DANGEROUS = [line("S142", "add", [12, 13], [([10, 11], [8, 9])])]  # soda "if the chana is old"


def record_for(folder, model, lines):
    """Asks the fake model everything the pipeline asks, and saves it like the real recorder."""
    calls = []

    def send(url, headers, body):
        asked = json.loads(body)["messages"][1]["content"]
        fake = reply({"lines": [row for row in lines if f"{row['line']} |" in asked]})
        calls.append({"request": compare_models.request_id(body), "status": 200, "headers": {},
                      "body": fake.body.decode()})
        return fake

    result = compare_models.score(model, compare_models.live_segments(), send, KEY)
    path = folder / compare_models.recording_path(model).name
    path.write_text(json.dumps({"model": model, "calls": calls}), encoding="utf-8")
    return result


def test_the_key_fits_the_recording():
    from andaaz.labeller_rules import label_segments

    segments = {segment.segment_id: segment for segment in compare_models.live_segments()}
    unplaced = {row["segment_id"] for row in label_segments(list(segments.values()))["unplaced"]}
    listed = {*KEY["adds"], *KEY["never_add"], *KEY["talk"], *KEY["not_talk"]}
    assert listed <= unplaced
    assert not set(KEY["adds"]) & set(KEY["never_add"]) and not set(KEY["talk"]) & set(KEY["not_talk"])
    for segment_id, items in KEY["adds"].items():
        for ways in items:
            for ingredient, amount in ways:
                assert max([*ingredient, *amount]) <= len(segments[segment_id].words)


def test_right_wrong_and_stopped_answers_are_counted(tmp_path):
    result = record_for(tmp_path, "a", [*RIGHT, *DANGEROUS])
    assert (result.adds_right, result.talk_right) == (1, 1)
    assert (result.wrong_kept, result.wrong_stopped) == (0, 1)  # the code stopped the soda
    assert result.calls == 6 and not result.unanswered


def test_without_recordings_there_is_no_winner(tmp_path):
    report = compare_models.compare(folder=tmp_path)
    assert report.count("NOT RECORDED YET") == 2 and "No winner" in report and "Better" not in report


def test_with_one_recording_there_is_still_no_winner(tmp_path):
    record_for(tmp_path, compare_models.MODELS[0], RIGHT)
    assert "No winner" in compare_models.compare(folder=tmp_path)


def test_with_both_the_better_one_is_named(tmp_path):
    record_for(tmp_path, compare_models.MODELS[0], RIGHT)
    record_for(tmp_path, compare_models.MODELS[1], [])
    assert f"Better on this recording: {compare_models.MODELS[0]}" in compare_models.compare(folder=tmp_path)


def test_a_recording_for_another_prompt_is_not_used(tmp_path):
    for model in compare_models.MODELS:
        record_for(tmp_path, model, RIGHT)
    path = tmp_path / compare_models.recording_path(compare_models.MODELS[0]).name
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["calls"][2]["request"] = "of an older prompt"
    path.write_text(json.dumps(saved), encoding="utf-8")
    report = compare_models.compare(folder=tmp_path)
    assert "record again" in report and "No winner" in report


# ---- the recorder, with a fake network and a fake key ----

@pytest.fixture
def recorder(monkeypatch, tmp_path):
    sys.path.insert(0, str(TESTS.parent / "scripts"))
    import record_model_answers

    sent = []

    def fake_send(url, headers, body):
        sent.append(headers["authorization"])
        return reply({"lines": []})

    monkeypatch.setattr(record_model_answers, "send_over_https", fake_send)
    monkeypatch.setattr(record_model_answers, "RECORDINGS", tmp_path)
    monkeypatch.setattr(record_model_answers, "recording_path",
                        lambda model: tmp_path / compare_models.recording_path(model).name)
    monkeypatch.setenv("GROQ_API_KEY", KEY_VALUE)
    record_model_answers.sent = sent
    return record_model_answers


KEY_VALUE = "gsk_another-fake-key"


def test_the_recorder_sends_nothing_unless_told_to(recorder, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["record"])
    assert recorder.main() == 1 and recorder.sent == []
    assert "107 lines, 6 requests" in capsys.readouterr().out


def test_what_it_saves_can_be_compared_and_never_holds_the_key(recorder, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sys, "argv", ["record", "--yes"])
    assert recorder.main() == 0 and len(recorder.sent) == 12
    saved = "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    assert KEY_VALUE not in saved + capsys.readouterr().out
    assert "No difference on this recording." in compare_models.compare(folder=tmp_path)
