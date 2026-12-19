import dataclasses
import random

import pytest
from andaaz.checker import (
    CheckSettings,
    LabelledPart,
    check_part,
    check_recipe,
    join_only_added_links,
    label_and_check,
)
from andaaz.checker.extensions import NOT_BUILT
from andaaz.checker.view import RecipeView
from checker_helpers import (
    clean_segments,
    correct_lines,
    found,
    full_label,
    part_of,
    parts_from,
    raw_labels,
)

CLEAN = ["labels_part01", "labels_two_parts"]


def item(ingredient, amount=(), prep=()):
    return {"ingredient_words": list(ingredient), "amount_words": list(amount),
            "prep_words": list(prep)}


def add(*items):
    return {"type": "ingredient_amount", "vessel_event": "add", "items": list(items)}


def salt(**settings):
    """A normal salt line whose number Transcribe was unsure about."""
    part = part_of(("namak do chammach", add(item([1], [2, 3]))), confidence=0.3)
    return check_part(part, CheckSettings(**settings))


# No false failures

@pytest.mark.parametrize("recipe", CLEAN)
def test_clean_recipes_have_no_failures(recipe):
    parts = parts_from(recipe, raw_labels(recipe))
    report = check_recipe(parts, correct_lines(parts))
    assert report.failures == ()
    for part in parts:
        assert check_part(part).failures == () or part.part_number > 1


def test_the_fixture_labels_match_the_segments():
    from checker_helpers import read_json
    from test_segmenter import plain

    rows = read_json("fixtures/labels_part01.json")["parts"][0]
    segments = clean_segments("labels_part01")[1]
    assert [plain(row["words"]) for row in rows] == [plain(s.text) for s in segments]


def test_the_pulao_asks_exactly_these_questions():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    report = check_recipe(parts)
    assert {(issue.rule, issue.segment_id, issue.blocking) for issue in report.questions} == {
        ("misheard_amount", "P1S13", True),  # 35 katori: a suspected misheard amount always blocks
        ("low_confidence_amount", "P1S15", True),  # dedh at 0.01, and it is a correction
        ("sensitive_amount", "P1S11", True),  # ek chutki hing: always sensitive (S08, D1)
        # S07, with no second opinion given: the move is asked about
        ("move_needs_answer", "P1S9", True),  # jeera to pehle daalna tha
        ("prep_never_added", "P1S8", False),  # tamatar cut, never added
        ("promise_kept", "P1S19", False),  # baad mein dhaniya
        ("recap_only", "P1S26", False),  # matar only in the recap
        # S08: no fill word. Once for her spoon, once for her katori
        ("fill_not_said", "P1S4", False),
        ("fill_not_said", "P1S12", False),
    }
    assert found(issue for issue in report.notes if issue.rule == "low_confidence_amount") == {
        ("low_confidence_amount", "P1S12"), ("low_confidence_amount", "P1S16"),
    }
    assert report.failures == ()


# Heard right

def test_low_confidence_alone_is_a_note_not_a_question():
    report = salt()
    assert report.questions == ()
    assert found(report.notes) == {("low_confidence_amount", "P1S1")}


def test_low_confidence_on_a_careful_line_is_a_question():
    report = salt(careful_segments=frozenset({"P1S1"}))
    assert found(report.questions) == {("low_confidence_amount", "P1S1")}


def test_the_confidence_threshold_can_be_changed():
    assert salt(low_confidence=0.2).issues == ()
    assert salt(low_confidence=0.9).notes != ()


def test_a_suggestion_only_pre_fills_the_question():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    (question,) = [i for i in check_recipe(parts).questions if i.rule == "misheard_amount"]
    assert question.suggested_words == "साढ़े तीन"
    water = next(line for line in correct_lines(parts) if line.segment_id == "P1S13")
    assert (water.amount.low, water.amount.high) == (None, None)
    assert water.amount_text == "35 कटोरी"


def test_the_clip_for_35_starts_before_the_gap_that_holds_the_real_words():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    (question,) = [i for i in check_recipe(parts).questions if i.rule == "misheard_amount"]
    assert (question.clip_start, question.clip_end) == (22.02, 24.0)


def test_an_unclear_do_is_a_question():
    part = part_of(("daal do chammach ghee", add(item([4], [2, 3]))))
    assert found(check_part(part).questions) == {("unclear_amount", "P1S1")}


def test_an_unsure_label_is_a_question():
    part = part_of(("thoda aur", {"type": "step", "unsure": True}))
    assert found(check_part(part).questions) == {("labeller_unsure", "P1S1")}


# Amounts, ingredients and corrections

@pytest.mark.parametrize("sentence, fields", [
    ("namak daalo", {**add(item([1])), "action_words": [2], "flags": ["verb_elided"]}),
    ("namak do chammach", {"type": "ingredient_amount", "items": [item([1], [2, 3])],
                           "flags": ["verb_elided"]}),
    ("galne tak pakao", {"type": "done_when_cue", "cue_sense": "look", "cue_words": [1, 2],
                         "flags": ["cue_sense_guessed"]}),
], ids=["verb_said", "not_an_add", "guess_not_marked_unsure"])
def test_a_flag_cannot_hide_a_claim(sentence, fields):
    assert ("label_is_complete", "P1S1") in found(check_part(part_of((sentence, fields))).failures)


def test_honest_flags_pass():
    part = part_of(
        ("namak do chammach", {**add(item([1], [2, 3])), "flags": ["verb_elided"]}),
        ("galne tak pakao", {"type": "done_when_cue", "cue_sense": "look", "cue_words": [1, 2],
                             "action_words": [3], "unsure": True,
                             "flags": ["cue_sense_guessed"]}),
    )
    assert check_part(part).failures == ()


def test_honest_prep_words_and_an_optional_add_pass():
    part = part_of(
        ("कटे टमाटर डालो", {**add(item([2], prep=[1])), "type": "step", "action_words": [3]}),
        ("एक कटोरी उबले चावल डालो", {**add(item([4], [1, 2], prep=[3])), "action_words": [5]}),
        ("बारीक कटा हुआ प्याज डालो", {**add(item([4], prep=[2, 3])), "type": "step",
                                       "action_words": [5]}),
        ("पसंद हो तो हरी मिर्च डालो", {**add(item([4, 5])), "cue_sense": "taste",
                                       "cue_words": [1, 2, 3], "action_words": [6],
                                       "flags": ["optional"]}),
    )
    assert check_part(part).failures == ()


@pytest.mark.parametrize("ingredient, prep, problem", [
    ([2, 3], [1, 2], "share a word"),  # covers the ingredient
    ([3], [1], "right before"),  # a gap between the prep words and the name
    ([3], [2], "not a participle"),  # "hari" (green) is not how it was prepared
])
def test_prep_words_must_be_her_participle_right_before_the_name(ingredient, prep, problem):
    part = part_of(("उबले हरी मिर्च डालो", {**add(item(ingredient, prep=prep)), "type": "step",
                                             "action_words": [4]}))
    messages = [issue.message for issue in check_part(part).failures
                if issue.rule == "prep_words_describe"]
    assert messages and problem in messages[0]


def test_one_amount_for_two_ingredients_is_a_question():
    words = "ek chammach namak aur mirch"
    part = part_of((words, add(item([3], [1, 2]), item([5], [1, 2]))))
    report = check_part(part)
    assert report.failures == ()
    assert found(report.questions) == {("amount_shared", "P1S1")}


@pytest.mark.parametrize("word", ["daal", "दाल", "paav", "कोको", "आलू"])
def test_foods_that_are_also_other_words_are_allowed(word):
    part = part_of((f"{word} daalo", {"type": "step", "items": [item([1])]}))
    assert check_part(part).failures == ()


def test_a_confirmed_alias_counts_as_her_word():
    part = part_of(("peeli wali daalo", {"type": "step", "items": [item([1, 2])]}))
    (line,) = correct_lines([part])
    line = dataclasses.replace(line, ingredient="haldi")
    assert found(check_recipe([part], [line]).failures) == {("ingredient_in_her_words", "P1S1")}
    confirmed = CheckSettings(aliases={"peeli wali": "haldi"})
    assert check_recipe([part], [line], settings=confirmed).failures == ()


def correction(first, second, linked="S1", **fields):
    return {"type": "correction", "linked_segment": linked, "items": [item(first, second)], **fields}


def test_a_shorter_name_still_finds_its_ingredient():
    part = part_of(
        ("do teen hari mirch", add(item([3, 4], [1, 2]))),
        ("namak ek chammach", add(item([1], [2, 3]))),
        ("sorry mirch chaar", correction([2], [3])),
    )
    assert check_part(part).failures == ()


def test_the_exact_name_wins_over_a_shorter_one():
    part = part_of(
        ("kala namak ek chutki", add(item([1, 2], [3, 4]))),
        ("namak do chammach", add(item([1], [2, 3]))),
        ("sorry namak dedh chammach", correction([2], [3, 4])),
    )
    assert found(check_part(part).failures) == {("correction_target", "P1S3")}


def test_a_correction_of_a_line_with_two_amounts_is_a_question():
    part = part_of(
        ("ek katori chawal do katori paani", add(item([3], [1, 2]), item([6], [4, 5]))),
        ("sorry dedh katori", correction([], [2, 3])),
    )
    report = check_part(part)
    assert report.failures == ()
    assert found(report.questions) == {("correction_target", "P1S2")}


def test_a_broken_label_does_not_blame_the_correction_after_it():
    broken = add(item([1], [3, 9]))
    part = part_of(("namak do chammach", broken), ("sorry dedh chammach", correction([], [2, 3])))
    assert found(check_part(part).failures) == {("positions_exist", "P1S1")}
    assert ("correction_target", "P1S2") in found(check_recipe([part]).questions)


def test_missing_links_wait_for_the_join_then_become_questions():
    parts = [part_of(
        ("khushboo aane tak", {"type": "done_when_cue", "cue_sense": "smell", "cue_words": [1, 2]}),
        ("sorry dedh chammach", correction([], [2, 3], linked=None)),
        part_number=2,
    )]
    assert check_part(parts[0]).issues == ()
    assert found(check_recipe(parts).questions) == {
        ("cue_has_a_step", "P2S1"), ("correction_target", "P2S2"),
    }


# The join

def test_a_join_that_only_adds_links_passes():
    after = raw_labels("labels_two_parts")
    before = {
        full_id: {**label, "linked_segment": None}
        if (label["linked_segment"] or "").startswith("P") else label
        for full_id, label in after.items()
    }
    assert before != after
    assert join_only_added_links(
        parts_from("labels_two_parts", before), parts_from("labels_two_parts", after)
    ) == []


def test_the_join_may_not_change_her_words():
    parts = parts_from("labels_two_parts", raw_labels("labels_two_parts"))
    shorter = [dataclasses.replace(parts[0], segments=parts[0].segments[:-1]), parts[1]]
    assert [issue.rule for issue in join_only_added_links(parts, shorter)] == ["join_only_links"]


# Retry once, then hold back

class FakeLabeller:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.errors_received = []

    def __call__(self, error_text):
        self.errors_received.append(error_text)
        return self.answers.pop(0)


SEGMENTS = part_of(("namak do chammach", None), ("ab pakao", None)).segments
GOOD_SALT = full_label("S1", add(item([1], [2, 3])))
BAD_SALT = full_label("S1", add(item([1], [])))
GOOD_STEP = full_label("S2", {"type": "step", "action_words": [2]})


def test_a_good_answer_is_not_retried():
    labeller = FakeLabeller({"labels": [GOOD_SALT, GOOD_STEP]})
    checked = label_and_check(SEGMENTS, labeller)
    assert labeller.errors_received == [None]
    assert (len(checked.part.labels), checked.not_understood, checked.retried) == (2, (), False)


def test_a_failure_is_retried_once_with_the_exact_error():
    labeller = FakeLabeller({"labels": [BAD_SALT, GOOD_STEP]}, {"labels": [GOOD_SALT, GOOD_STEP]})
    checked = label_and_check(SEGMENTS, labeller)
    assert labeller.errors_received[1].endswith(
        "P1S1 [number_is_used]: words [2, 3] are a number that no item or cue points at."
    )
    assert checked.retried and checked.not_understood == ()


def test_only_the_line_that_still_fails_is_held_back():
    labeller = FakeLabeller(*[{"labels": [BAD_SALT, GOOD_STEP]}] * 2)
    checked = label_and_check(SEGMENTS, labeller)
    assert len(labeller.errors_received) == 2
    assert [label.segment_id for label in checked.part.labels] == ["S2"]
    (entry,) = checked.not_understood
    assert (entry.segment_id, entry.her_words) == ("P1S1", "namak do chammach")
    assert (entry.start, entry.reasons) == (SEGMENTS[0].start, ("number_is_used",))


def test_a_worse_second_answer_is_not_used():
    labeller = FakeLabeller({"labels": [BAD_SALT, GOOD_STEP]}, "sorry, I cannot do that")
    checked = label_and_check(SEGMENTS, labeller)
    assert [label.segment_id for label in checked.part.labels] == ["S2"]


@pytest.mark.parametrize("answer", [None, "text", {}, {"labels": "none"}, {"labels": [None, 3]}])
def test_an_unreadable_answer_loses_no_sentence(answer):
    checked = label_and_check(SEGMENTS, FakeLabeller(answer, answer))
    assert checked.part.labels == ()
    assert [entry.her_words for entry in checked.not_understood] == [
        "namak do chammach", "ab pakao",
    ]


def test_held_back_lines_are_not_reported_twice():
    labeller = FakeLabeller(*[{"labels": [BAD_SALT, GOOD_STEP]}] * 2)
    checked = label_and_check(SEGMENTS, labeller)
    held_back = [entry.segment_id for entry in checked.not_understood]
    lines = correct_lines([checked.part])
    assert check_recipe([checked.part], lines, held_back).failures == ()
    assert found(check_recipe([checked.part], lines).failures) == {("one_label_each", "P1S1")}


def test_no_label_can_crash_the_checker_or_slip_through():
    """Random but well-formed answers: every segment ends up labelled or held back."""
    chance = random.Random(3)
    names = ("labels_part01", "labels_two_parts")
    pool = [label for name in names for label in raw_labels(name).values()]
    segments = clean_segments("labels_part01")[1]
    for _ in range(150):
        answers = []
        for _ in range(2):
            labels = []
            for number in range(1, len(segments) + 1):
                label = {field: chance.choice(pool)[field] for field in pool[0]}
                label["segment_id"] = f"S{chance.choice([number, number, number, 1, 99])}"
                labels.append(label)
            answers.append({"labels": labels})
        checked = label_and_check(segments, FakeLabeller(*answers))
        kept = [checked.part.full_id(label.segment_id) for label in checked.part.labels]
        held_back = [entry.segment_id for entry in checked.not_understood]
        assert sorted(kept + held_back) == sorted(segment.full_id for segment in segments)
        check_recipe([checked.part], correct_lines([checked.part]), held_back)


# Not built yet

def test_every_report_says_what_was_not_checked():
    report = check_part(LabelledPart(1, SEGMENTS, ()))
    assert report.not_checked == ("pictures",)


@pytest.mark.parametrize("area", NOT_BUILT)
@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="built in S13")
def test_rule_areas_still_to_build(area):
    list(NOT_BUILT[area](RecipeView([])))
