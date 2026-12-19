"""Labeller "rules_plus_model": the rules stay, the model only suggests, and code decides.
Every model answer here is hand-written (model_fakes.py)."""

import pytest
from andaaz import labeller, labeller_model, labeller_rules
from andaaz.checker import CheckSettings, label_and_check, read_answer
from andaaz.lines import build_lines
from checker_helpers import segment
from model_fakes import client_with, refusal, reply

# S2 has two verbs, so the rules leave it; S4 is talk; S5 says not to
SAID = ("कढ़ाई में दो चम्मच तेल डालो", "आधा चम्मच राई डाल के चम्मच चलाओ", "ये मेरी माँ का तरीका है",
        "ज़्यादा मत डालिए")


def segments_of(*sentences):
    return [segment(sentence, number) for number, sentence in enumerate(sentences, start=1)]


def line(segment_id, kind, action=(), items=(), cue=(), sense="none"):
    return {"line": segment_id, "kind": kind, "action": list(action), "cue": list(cue), "sense": sense,
            "items": [{"ingredient": list(i), "amount": list(a)} for i, a in items]}


def run(sentences, *lines, replies=None):
    segments = segments_of(*sentences)
    client = client_with(*(replies or [reply({"lines": list(lines)})]))
    return labeller_model.label_segments(segments, client), client


def unplaced_by_rules(*sentences):
    return [row["segment_id"] for row in labeller_rules.label_segments(segments_of(*sentences))["unplaced"]]


def test_only_the_lines_the_rules_left_are_sent_with_one_line_around_them():
    answer, client = run(SAID, line("S3", "chatter"))
    (request,) = client.fake_send.requests
    question = request["messages"][1]["content"]
    assert unplaced_by_rules(*SAID) == ["S2", "S3", "S4"]
    assert "S1 |" not in question and question.startswith("before: कढ़ाई में दो चम्मच तेल डालो\nS2 | 1:आधा")
    assert "S3" in answer["placed_by_model"]


def test_the_labels_of_the_rules_are_never_changed():
    answer, _ = run(SAID, line("S1", "chatter"), line("S3", "chatter"))
    rules = labeller_rules.label_segments(segments_of(*SAID))
    assert [label for label in answer["labels"] if label["segment_id"] == "S1"] == rules["labels"]


def test_a_placed_line_gets_its_amount_from_the_parser_and_passes_the_checker():
    sentences = ("कढ़ाई गरम करो", "इसमें पौने दो कटोरी वाली चावल छोड़ दीजिए")
    segments = segments_of(*sentences)
    assert unplaced_by_rules(*sentences) == ["S2"]
    answer, _ = run(sentences, line("S2", "add", action=[7, 8], items=[([6], [2, 3, 4])]))
    assert answer["placed_by_model"] == ["S2"] and answer["ask_about"] == []
    checked = label_and_check(segments, lambda _: answer)
    found = [row for row in build_lines([checked.part]) if row.ingredient == "चावल"]
    assert [(str(row.amount.low), row.amount_text) for row in found] == [("7/4", "पौने दो कटोरी")]


# ---- what the model may not decide ----

@pytest.mark.parametrize("sentence, suggestion, reason", [
    ("ज़्यादा नमक मत डालिए", line("S2", "add", [4], [([2], [])]), "she_says_not"),
    ("नहीं नहीं तीन कटोरी पानी और चावल", line("S2", "add", [1], [([5], [3, 4])]), "she_corrects_something"),
    ("जीरा डालना भूल गई मैं तो", line("S2", "add", [2], [([1], [])]), "she_forgot_something"),
    ("इतना नमक और हल्दी डाल के मिलाओ", line("S2", "add", [5], [([2], [])]), "amount_by_gesture"),
    ("शायद हल्दी भी डाल के मिलाओ", line("S2", "add", [4], [([2], [])]), "she_is_not_sure"),
    ("बाद में धनिया डाल के मिलाओ", line("S2", "add", [4], [([3], [])]), "another_time"),
    ("एक चुटकी हींग की खुशबू बहुत अच्छी", line("S2", "chatter"), "chatter_with_an_ingredient"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "chatter"), "chatter_with_an_ingredient"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "cook", [7]), "adds_something"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "add", [1], [([3], [1, 2])]), "no_verb_in_her_words"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "add", [4], []), "nothing_is_added"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "add", [44], [([3], [1, 2])]), "points_outside_the_line"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "cue", cue=[4, 5], sense="look"), "cue_and_another_action"),
    ("आधा चम्मच राई डाल के चम्मच चलाओ", line("S2", "cue"), "cue_without_words"),
])
def test_a_suggestion_code_does_not_allow_becomes_a_question_and_is_never_stored(sentence, suggestion, reason):
    sentences = ("कढ़ाई गरम करो", sentence)
    answer, _ = run(sentences, suggestion)
    problem, raw = labeller_model.expand(segments_of(*sentences)[1], suggestion)
    if reason != "cue_without_words":
        assert (problem, raw) == (reason, None)
    else:
        assert raw is None
    if "S2" in unplaced_by_rules(*sentences):
        assert answer["placed_by_model"] == [] and "S2" in answer["ask_about"]


def test_talk_about_the_past_may_be_put_away_as_talk():
    answer, _ = run(("कढ़ाई गरम करो", "तो ये था हमारे घर का सादा"), line("S2", "chatter"))
    assert answer["placed_by_model"] == ["S2"] and answer["ask_about"] == []


def test_a_number_the_model_forgets_fails_the_checker_and_is_asked():
    """ "Aadha chammach rai" with the amount left out: nothing is stored, and she is asked."""
    sentences = ("कढ़ाई गरम करो", "आधा चम्मच राई डाल के चम्मच चलाओ")
    answer, _ = run(sentences, line("S2", "add", [4], [([3], [])]))
    (row,) = answer["unplaced"]
    assert row["model"].startswith("failed_") and answer["ask_about"] == ["S2"]
    checked = label_and_check(segments_of(*sentences), lambda _: answer,
                              CheckSettings(ask_about=frozenset({"P1S2"})))
    assert [q.rule for q in checked.questions] == ["labeller_unsure"]
    assert sentences[1] in checked.questions[0].message
    assert not [found for found in build_lines([checked.part]) if found.ingredient]


def test_an_amount_given_to_the_wrong_words_is_refused():
    sentences = ("कढ़ाई गरम करो", "आधा चम्मच राई डाल के चम्मच चलाओ")
    answer, _ = run(sentences, line("S2", "add", [4], [([2], [1])]))
    assert answer["placed_by_model"] == []


def test_lines_it_was_not_asked_about_and_double_answers_are_ignored():
    answer, _ = run(SAID, line("S1", "chatter"), line("S9", "chatter"),
                    line("S3", "chatter"), line("S3", "cook", [5]))
    assert answer["placed_by_model"] == []


def test_a_cue_it_finds_is_tied_to_its_step_only_when_that_is_certain():
    sentences = ("कढ़ाई में प्याज डालो", "जब तक एकदम गुलाबी रंग", "मिर्च डालो")
    suggestion = line("S2", "cue", cue=[3, 4, 5], sense="look")
    assert unplaced_by_rules(*sentences) == ["S2"]
    answer, _ = run(sentences, suggestion)
    (label,) = [row for row in answer["labels"] if row["segment_id"] == "S2"]
    assert (label["type"], label["linked_segment"]) == ("done_when_cue", "S1")
    salt_first = ("कढ़ाई में नमक डालो", *sentences[1:])
    answer, _ = run(salt_first, suggestion)
    assert [row["linked_segment"] for row in answer["labels"] if row["segment_id"] == "S2"] == [None]


# ---- a recipe never fails because of the model ----

@pytest.mark.parametrize("failure, status", [
    (refusal(429, retry_after="5000"), "unavailable"),
    (refusal(401), "unavailable"),
    (OSError("no network"), "unavailable"),
    (reply("not json"), "partly"),
    (reply({"lines": [{"line": "S2"}]}), "partly"),
])
def test_without_a_usable_answer_the_rules_stand_and_uncertain_lines_are_asked(failure, status):
    answer, _ = run(SAID, replies=[failure])
    rules = labeller_rules.label_segments(segments_of(*SAID))
    assert answer["labels"] == rules["labels"] and answer["placed_by_model"] == []
    assert answer["labeller_status"] == f"rules_plus_model:model_{status}"
    assert "S2" in answer["ask_about"]  # an amount of mustard seeds nobody placed
    assert "S3" not in answer["ask_about"]  # "this is my mother's way" is only listed
    assert {row["segment_id"] for row in answer["unplaced"]} == {"S2", "S3", "S4"}


def test_even_a_client_that_cannot_be_made_does_not_fail_the_part(monkeypatch):
    monkeypatch.setenv("LABELLER", "rules_plus_model")
    monkeypatch.setenv("MODEL_PROVIDER", "nobody")
    answer = labeller.label_segments(segments_of(*SAID))
    assert answer["labeller_status"].endswith("unavailable") and len(answer["labels"]) == 1


def test_when_the_limit_comes_half_way_the_first_batch_still_counts():
    sentences = ["कढ़ाई गरम करो", *["ये मेरी माँ का तरीका है"] * 25]
    first = reply({"lines": [line("S2", "chatter")]})
    answer, client = run(sentences, replies=[first, refusal(429, retry_after="9999")])
    assert len(client.fake_send.requests) == 2 and answer["placed_by_model"] == ["S2"]
    assert answer["labeller_status"].endswith("model_partly")


def test_a_part_the_rules_read_completely_asks_nothing():
    answer, client = run(("कढ़ाई गरम करो",))
    assert client.fake_send.requests == [] and answer["ask_about"] == []


def test_every_request_is_small_enough_for_the_minute_limit():
    """8,000 tokens a minute, answer included. Hindi is counted at two characters a token."""
    segments = segments_of(*[" ".join(["लंबावाक्य"] * 12)] * 60)
    prompt = len(labeller_model.model_client.read_prompt("place_lines")) / 2
    for batch in labeller_model.batches(segments, {s.segment_id for s in segments}):
        question = len(labeller_model.question_text(segments, batch)) / 2
        assert prompt + question + labeller_model.MAX_OUTPUT_TOKENS < 8000


def test_the_rules_alone_stay_the_default_and_ask_no_model(monkeypatch):
    monkeypatch.delenv("LABELLER", raising=False)
    monkeypatch.setattr(labeller_model, "label_segments", lambda *_: pytest.fail("the model was asked"))
    assert labeller.label_segments(segments_of(*SAID))["labeller"] == "rules"
    monkeypatch.setenv("LABELLER", "rules_plus_model")
    # The checker's one retry never asks a second time
    assert labeller.label_segments(segments_of(*SAID), "errors")["labeller"] == "rules"


def test_the_prompts_example_is_itself_accepted_by_the_code():
    import json
    import re

    text = labeller_model.model_client.read_prompt("place_lines")
    (example,) = re.findall(r'^(\{"lines": \[\n.*?\n\]\})', text, re.DOTALL | re.MULTILINE)
    sentences = {"S4": "इसमें आधा चम्मच राई छोड़ दीजिए", "S5": "ये मेरी माँ का तरीका है"}
    for row in json.loads(example)["lines"]:
        problem, raw = labeller_model.expand(segment(sentences[row["line"]], int(row["line"][1:])), row)
        assert problem is None
        assert read_answer({"labels": [raw]}, 1)[1] == []
