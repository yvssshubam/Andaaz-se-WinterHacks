"""S10 step 3: links across parts, by strict rules and (when switched on) by a model whose every
link is checked. Model answers are hand-written."""

import dataclasses

import pytest
from andaaz.checker import LabelledPart, check_recipe, read_answer
from andaaz.checker.join_diff import join_only_added_links
from andaaz.join import Link, add_links, join, rule_links
from andaaz.labeller_rules import label_segments
from checker_helpers import parts_from, raw_labels, segment
from model_fakes import client_with, refusal, reply


def labelled(*parts, numbers=None):
    """Each part labelled on its own by the rules, as the pipeline does it."""
    made = []
    for part_number, sentences in zip(numbers or range(1, len(parts) + 1), parts, strict=True):
        segments = tuple(segment(sentence, n, part_number) for n, sentence in enumerate(sentences, start=1))
        labels, issues = read_answer(label_segments(segments), part_number)
        assert not issues
        made.append(LabelledPart(part_number, segments, tuple(labels)))
    return made


def links(*parts, numbers=None):
    return [(link.segment_id, link.linked_segment) for link in rule_links(labelled(*parts, numbers=numbers))]


ONIONS = ["कढ़ाई में दो चम्मच तेल डालो", "अब इसमें प्याज डालो"]


# ---- cues ----

def test_a_cue_at_the_start_of_a_part_belongs_to_the_last_step_of_the_part_before():
    """The done criterion: one cue across two parts, linked once, labelled once."""
    parts = labelled(ONIONS, ["सुनहरा होने तक", "टमाटर डालो"])
    result = join(parts)
    assert [(link.segment_id, link.linked_segment, link.by) for link in result.links] == [
        ("P2S1", "P1S2", "rules")]
    assert join_only_added_links(parts, result.parts) == []
    cues = [label for part in result.parts for label in part.labels if label.type == "done_when_cue"]
    assert [label.linked_segment for label in cues] == ["P1S2"]
    assert "cue_has_a_step" not in {q.rule for q in check_recipe(result.parts).questions}


def test_talk_at_the_start_of_the_part_does_not_matter():
    assert links(ONIONS, ["नमस्ते दोस्तों", "सुनहरा होने तक"]) == [("P2S2", "P1S2")]


@pytest.mark.parametrize("first, second", [
    pytest.param(ONIONS, ["टमाटर डालो", "अब इसको ऐसे वाला", "सुनहरा होने तक"], id="a_step_in_its_own_part"),
    pytest.param(ONIONS, ["अब इसको ऐसे वाला", "सुनहरा होने तक"], id="a_line_nobody_understood_before_it"),
    pytest.param([*ONIONS, "अब इसको ऐसे वाला"], ["सुनहरा होने तक"], id="and_at_the_end_of_the_part_before"),
    pytest.param([*ONIONS, "नमक डालो"], ["सुनहरा होने तक"], id="salt_does_not_turn_golden"),
    pytest.param([*ONIONS, "नमक दो चम्मच"], ["सुनहरा होने तक"], id="an_add_with_no_verb"),
    pytest.param([*ONIONS, "हाँ अब हो गया"], ["सुनहरा होने तक"], id="she_said_it_was_done"),
    pytest.param(ONIONS, ["जब जीरा चटकने लगे"], id="the_cue_names_something_else"),
    pytest.param(ONIONS, ["सुनहरा होने तक भुनो"], id="it_has_its_own_verb_so_it_is_a_step"),
])
def test_anything_unsure_stays_a_question(first, second):
    assert links(first, second) == []


def test_nothing_is_linked_across_a_part_she_went_on_without():
    assert links(ONIONS, ["सुनहरा होने तक"], numbers=[1, 3]) == []
    (question,) = [q for q in check_recipe(labelled(ONIONS, ["सुनहरा होने तक"], numbers=[1, 3])).questions
                   if q.rule == "cue_has_a_step"]
    assert question.segment_id == "P3S1"


# ---- corrections ----

RICE = ["कुकर में पौने दो कटोरी चावल डालो", "एक चम्मच नमक डालो"]


def test_a_correction_with_no_ingredient_replaces_the_last_amount_of_the_part_before():
    assert links(RICE, ["सॉरी नहीं नहीं डेढ़ चम्मच"]) == [("P2S1", "P1S2")]


def test_a_correction_that_names_the_ingredient_finds_its_line():
    assert links(RICE, ["सॉरी चावल दो कटोरी"]) == [("P2S1", "P1S1")]


@pytest.mark.parametrize("first, second", [
    pytest.param(["कुकर में दो चम्मच घी एक चम्मच जीरा डालो"], ["सॉरी नहीं नहीं डेढ़ चम्मच"], id="two_amounts_in_the_line"),
    pytest.param([*RICE, "चावल एक कटोरी डालो"], ["सॉरी चावल दो कटोरी"], id="two_lines_with_that_rice"),
    pytest.param(RICE, ["सॉरी हल्दी दो चम्मच"], id="never_said_before"),
    pytest.param([*RICE, "आधा चम्मच राई डाल के चम्मच चलाओ"], ["सॉरी नहीं नहीं डेढ़ चम्मच"], id="the_last_amount_was_not_understood"),
])
def test_an_unsure_correction_changes_nothing(first, second):
    assert links(first, second) == []


# ---- every link is checked, whoever made it ----

def test_a_link_that_fails_a_check_is_dropped_and_asked_about():
    parts = labelled(ONIONS, ["सुनहरा होने तक", "टमाटर डालो"])
    after, kept, dropped = add_links(parts, [Link("P2S1", "P2S2", "model"), Link("P2S1", "P9S9", "model")], ())
    assert after == tuple(parts) and kept == () and len(dropped) == 2
    assert "cue_has_a_step" in {q.rule for q in check_recipe(after).questions}


def test_an_existing_link_is_never_replaced():
    labels = raw_labels("labels_two_parts")
    parts = parts_from("labels_two_parts", labels)
    result = join(parts)
    assert result.parts == tuple(parts) and result.links == ()


# ---- with a model ----

UNSURE = labelled([*ONIONS, "नमक डालो"], ["सुनहरा होने तक", "टमाटर डालो"])


def link(segment_id="P2S1", target="P1S2", kind="cue", evidence=(1, 2, 3)):
    return {"segment_id": segment_id, "linked_segment": target, "kind": kind, "evidence_words": list(evidence)}


def join_with(monkeypatch, parts, *replies):
    monkeypatch.setenv("JOINER", "model")
    client = client_with(*replies)
    return join(parts, make_client=lambda: client), client


def test_the_model_may_link_what_the_rules_left_open(monkeypatch):
    result, client = join_with(monkeypatch, UNSURE, reply({"links": [link()]}))
    assert [(row.linked_segment, row.by) for row in result.links] == [("P1S2", "model")]
    assert result.model_status == "ok" and join_only_added_links(UNSURE, result.parts) == []
    question = client.fake_send.requests[0]["messages"][1]["content"]
    assert "P1S2 | 1:अब 2:इसमें 3:प्याज 4:डालो | step, now, add" in question
    assert "P2S1 | 1:सुनहरा 2:होने 3:तक | done_when_cue" in question and "P2S2" not in question


@pytest.mark.parametrize("bad", [
    pytest.param(link(target="P2S2"), id="a_later_line"),
    pytest.param(link(target="P7S1"), id="a_line_that_does_not_exist"),
    pytest.param(link(segment_id="P1S1"), id="a_line_that_was_not_open"),
    pytest.param(link(kind="correction"), id="the_wrong_kind"),
    pytest.param(link(kind="same_pan"), id="a_kind_nothing_uses_yet"),
    pytest.param(link(evidence=()), id="no_evidence"),
    pytest.param(link(evidence=(9,)), id="evidence_outside_the_line"),
])
def test_a_bad_model_link_is_thrown_away(monkeypatch, bad):
    result, _ = join_with(monkeypatch, UNSURE, reply({"links": [bad]}))
    assert result.parts == tuple(UNSURE)


def test_two_answers_for_one_line_are_no_answer(monkeypatch):
    result, _ = join_with(monkeypatch, UNSURE, reply({"links": [link(), link(target="P1S1")]}))
    assert result.links == ()


def test_a_model_correction_must_pass_the_same_check_as_any_other(monkeypatch):
    """Rice corrected with the salt's line: the checker refuses, and she is asked."""
    parts = labelled([*RICE, "चावल एक कटोरी डालो"], ["सॉरी चावल दो कटोरी"])
    wrong = link(target="P1S2", kind="correction", evidence=(3, 4))
    result, _ = join_with(monkeypatch, parts, reply({"links": [wrong]}))
    assert result.links == () and [row.by for row in result.dropped] == ["model"]
    assert "correction_target" in {q.rule for q in check_recipe(result.parts).questions}


@pytest.mark.parametrize("failure", [refusal(429, retry_after="9999"), refusal(500), reply("nonsense"),
                                     OSError("no network")])
def test_without_the_model_the_rules_stand(monkeypatch, failure):
    result, _ = join_with(monkeypatch, UNSURE, failure)
    assert result.model_status == "unavailable" and result.parts == tuple(UNSURE)


def test_the_model_is_not_asked_when_nothing_is_open_or_it_is_switched_off(monkeypatch):
    done = labelled(ONIONS, ["सुनहरा होने तक"])
    result, client = join_with(monkeypatch, done, reply({"links": []}))
    assert client.fake_send.requests == [] and result.model_status == "not_asked"
    monkeypatch.delenv("JOINER")
    assert join(UNSURE, make_client=lambda: pytest.fail("the model was asked")).model_status == "not_asked"


def test_an_unknown_joiner_setting_is_refused(monkeypatch):
    monkeypatch.setenv("JOINER", "magic")
    with pytest.raises(ValueError, match="JOINER"):
        join(UNSURE)


def test_only_links_ever_change():
    parts = labelled(ONIONS, ["सुनहरा होने तक"])
    for before, after in zip(parts, join(parts).parts, strict=True):
        assert before.segments == after.segments
        for old, new in zip(before.labels, after.labels, strict=True):
            assert dataclasses.replace(new, linked_segment=old.linked_segment) == old
