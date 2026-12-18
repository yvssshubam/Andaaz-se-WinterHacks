"""Done moments (S07): the doc's edge cases, and the pulao."""

import dataclasses

import pytest
from andaaz.checker.vessels import check_done_moments
from andaaz.checker.view import RecipeView
from andaaz.done_moment import classify
from andaaz.state import work_out
from andaaz.text import match_key
from checker_helpers import part_of, parts_from, raw_labels

MASALA = ("kadhai mein masala daalo", {
    "type": "step", "time_tag": "now", "vessel_event": "add", "vessel": "A",
    "vessel_words": [1, 2], "action_words": [4],
    "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}]})
CUE = ("jab tak tel na chhode bhuno", {
    "type": "done_when_cue", "cue_sense": "look", "cue_words": [1, 2, 3, 4, 5],
    "action_words": [6], "linked_segment": "S1"})


def unlabelled(words):
    return (words, None)


def add(words, ingredient=1, **fields):
    return (words, {"type": "step", "time_tag": "now", "vessel_event": "add",
                    "items": [{"ingredient_words": [ingredient], "amount_words": [],
                               "prep_words": []}], **fields})


def moments(*rows):
    state = work_out(RecipeView([part_of(MASALA, CUE, *rows)]))
    return state, state.done_moments


@pytest.mark.parametrize("sentence, verdict", [
    ("haan tel chhod diya", "done"),
    ("हाँ अब हो गया", "done"),
    ("seeti aa gayi", "done"),
    ("masala taiyaar hai", "done"),
    ("abhi nahi hua", "not_yet"),
    ("lagbhag ho gaya", "not_yet"),
    ("thoda aur bhuno", "not_yet"),
    ("chalo masala dekhte hain", "check"),
    ("jeera bhi tha skip ho gaya", None),  # forgot, not done
    ("pyaaz kat gaya", None),
    ("paani daalo", None),
])
def test_what_a_line_says_about_the_pan(sentence, verdict):
    assert classify([match_key(word) for word in sentence.split()]) == verdict


def test_the_doc_example_visits_then_done():
    _, (moment,) = moments(
        add("tab tak pyaaz kaat lete hain", 3, time_tag="meanwhile_prep", vessel_event="prep",
            time_tag_words=[1, 2]),
        unlabelled("abhi nahi hua"),
        unlabelled("haan tel chhod diya"),
        add("ab paani daalo", 2),
    )
    assert [(v.segment_id, v.verdict) for v in moment.visits] == [("P1S4", "not_yet"),
                                                                  ("P1S5", "done")]
    assert (moment.start_segment, moment.done_segment, moment.how) == ("P1S1", "P1S5",
                                                                       "confirmation")
    assert moment.duration == 40.0  # "in her recording", from the masala going in
    assert not moment.moved_on_early


def test_pyaaz_kat_gaya_belongs_to_the_meanwhile_task():
    _, (moment,) = moments(
        add("tab tak pyaaz kaat lete hain", 3, time_tag="meanwhile_prep", vessel_event="prep",
            time_tag_words=[1, 2]),
        unlabelled("pyaaz kat gaya"),
        unlabelled("pyaaz ho gaya"),  # pyaaz is on the side, so this is the chopping
        unlabelled("haan tel chhod diya"),
    )
    assert (moment.done_segment, moment.how) == ("P1S6", "confirmation")
    assert [v.segment_id for v in moment.visits] == ["P1S6"]


def test_lagbhag_and_thoda_aur_are_not_yet():
    _, (moment,) = moments(
        unlabelled("lagbhag ho gaya"),
        ("thoda aur bhuno", {"type": "step", "time_tag": "now", "action_words": [3]}),
        unlabelled("haan ab ho gaya"),
    )
    assert [v.verdict for v in moment.visits] == ["not_yet", "not_yet", "done"]
    assert moment.done_segment == "P1S5"  # the last real confirmation


def test_a_cue_explained_after_it_is_done_has_no_time():
    _, (moment,) = moments(unlabelled("ho gaya"))
    assert (moment.how, moment.explained_after, moment.duration) == ("confirmation", True, None)


def test_she_moves_on_before_the_cue_is_met():
    state, (moment,) = moments(unlabelled("abhi nahi hua"), add("paani daalo"))
    assert (moment.how, moment.done_segment, moment.moved_on_early) == ("next_action", "P1S4",
                                                                        True)
    assert [(f.kind, f.level) for f in state.done_findings] == [("moved_on_early", "note")]


def test_recording_ends_before_she_comes_back():
    state, (moment,) = moments()
    assert (moment.how, moment.done_segment, moment.shown, moment.duration) == (
        "end_of_video", None, False, None)
    (question,) = state.done_findings
    assert (question.kind, question.blocking) == ("done_not_shown", False)


def test_another_pans_lines_never_close_the_cue():
    _, (moment,) = moments(
        add("tawa pe kaju daalo", 3, vessel="B", vessel_words=[1, 2]),
        ("tawa pe kaju ho gaya", {
            "type": "step", "time_tag": "now", "vessel": "B", "vessel_words": [1, 2],
            "action_words": [4, 5],
            "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}]}),
    )
    assert (moment.pan, moment.how) == ("A", "end_of_video")


def test_with_two_cues_open_an_unnamed_confirmation_has_no_anchor():
    _, found = moments(
        add("tawa pe kaju daalo", 3, vessel="B", vessel_words=[1, 2]),
        ("halka bhoora hone tak", {"type": "done_when_cue", "cue_sense": "look",
                                   "cue_words": [1, 2, 3, 4], "linked_segment": "S3"}),
        unlabelled("ho gaya"),
    )
    assert {(m.cue_segment, m.how) for m in found} == {("P1S2", "end_of_video"),
                                                       ("P1S4", "end_of_video")}


def test_no_duration_across_a_gap_between_parts():
    parts = [part_of(MASALA, CUE), part_of(unlabelled("haan tel chhod diya"), part_number=2)]
    (moment,) = work_out(RecipeView(parts)).done_moments
    assert (moment.done_segment, moment.how, moment.duration, moment.explained_after) == (
        "P2S1", "confirmation", None, False)


# The pulao

def test_pulao_done_moments():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    state = work_out(RecipeView(parts))
    golden, whistles = state.done_moments
    view = RecipeView(parts)
    assert (golden.cue_segment, golden.start_segment, golden.done_segment, golden.how) == (
        "P1S7", "P1S6", "P1S10", "next_action")  # "चलो अब डाल देते हैं" on the same cooker
    assert golden.duration == pytest.approx(view.segments["P1S10"].start
                                            - view.segments["P1S6"].start)
    assert (whistles.cue_segment, whistles.done_segment, whistles.how) == (
        "P1S18", "P1S20", "confirmation")  # "हाँ अब हो गया"
    assert (whistles.explained_after, whistles.duration) == (True, None)  # 5 s after the step
    assert check_done_moments(view, state.kitchen, state.done_moments) == []


def test_planted_done_moment_errors_are_caught():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    view = RecipeView(parts)
    state = work_out(view)
    golden, whistles = state.done_moments
    timed = dataclasses.replace(whistles, duration=3.6)
    assert {i.rule for i in check_done_moments(view, state.kitchen, [timed])} == {
        "duration_in_one_part"}
    early = dataclasses.replace(golden, done_segment="P1S4")
    assert {i.rule for i in check_done_moments(view, state.kitchen, [early])} == {
        "done_on_its_pan"}
