"""The translation checker and its planted errors (S12d gate 1). Every planted error must be caught.

All sentences are hand-written. tests/eval/planted_errors/translation.json has her steps, clean
sentences that must pass, and one planted error for each way a translation can add or lose something.
"""

import pytest
from andaaz.checker.translation import (
    LONGEST_SENTENCE,
    check_sentence,
    proves,
    retry_reason,
)
from andaaz.contracts import Step
from andaaz.draft import build_draft
from andaaz.english import step_facts
from andaaz.lines import build_lines
from andaaz.saved_parts import SavedRecipe
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe, part_of, read_json

SUITE = read_json("eval/planted_errors/translation.json")
HING = {"type": "step", "vessel_event": "add", "items": [
    {"ingredient_words": [4], "amount_words": [2, 3], "prep_words": []}]}
# Labelled by hand: the rule labeller leaves the first three unplaced, though a later labeller, or her
# answer, can still make a step of them. The others need one exact label
LABELS = {
    "forbidden": [{"type": "step", "vessel_event": "add", "action_words": [3], "items": [
        {"ingredient_words": [1], "amount_words": [], "prep_words": []}]}],
    "lone_na": [{"type": "step", "vessel_event": "add", "action_words": [2, 3], "items": [
        {"ingredient_words": [1], "amount_words": [], "prep_words": []}]}],
    "shown": [{"type": "step", "vessel_event": "add", "action_words": [3], "items": [
        {"ingredient_words": [2], "amount_words": [], "prep_words": []}]}],
    "salt_once": [
        {"type": "step", "vessel_event": "add", "cue_sense": "taste", "cue_words": [2, 3], "items": [
            {"ingredient_words": [1], "amount_words": [], "prep_words": []}]},
        {"type": "step", "vessel_event": "add", "action_words": [6], "items": [
            {"ingredient_words": [5], "amount_words": [2, 3, 4], "prep_words": []}]}],
    "lightly": [{"type": "step", "vessel_event": "none", "action_words": [3], "items": []}],
    "ghee_or_oil": [{"type": "step", "vessel_event": "add", "action_words": [6], "items": [
        {"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []},
        {"ingredient_words": [5], "amount_words": [], "prep_words": []}]}],
    "pink_or_golden": [{"type": "done_when_cue", "cue_sense": "look", "action_words": [7],
                        "cue_words": [2, 4, 5, 6], "items": []}],
    "too_sour": [{"type": "step", "vessel_event": "add", "action_words": [9], "items": [
        {"ingredient_words": [8], "amount_words": [6, 7], "prep_words": []}]}],
    "no_verb": [{**HING, "flags": ["verb_elided"]}],
    "no_verb_not_marked": [HING],
    "no_verb_after_fry": [
        {"type": "step", "vessel_event": "add", "action_words": [2], "items": [
            {"ingredient_words": [1], "amount_words": [], "prep_words": []}]},
        {**HING, "flags": ["verb_elided"]}],
}


def facts_by_hand(*sentences_and_labels):
    part = part_of(*sentences_and_labels)
    lines = build_lines([part])
    ids = tuple(segment.full_id for segment in part.segments)
    return step_facts(RecipeView([part]), lines, Step(
        1, 1, ids, tuple(segment.text for segment in part.segments),
        tuple(line.line_number for line in lines)))


def facts_for(name):
    sentences = SUITE["steps"][name]
    if name in LABELS:
        return facts_by_hand(*zip(sentences, LABELS[name], strict=True))
    draft = build_draft(SavedRecipe(parts=labelled_recipe(*sentences)))
    assert len(draft.plan.steps) == 1
    return step_facts(draft.view, draft.lines, draft.plan.steps[0])


@pytest.mark.parametrize("case", [pytest.param(case, id=case["sentence"]) for case in SUITE["clean"]])
def test_a_true_sentence_passes(case):
    assert check_sentence(case["sentence"], facts_for(case["step"])) == []


@pytest.mark.parametrize("case", [pytest.param(case, id=case["name"]) for case in SUITE["planted"]])
def test_a_planted_translation_error_is_caught(case):
    """By the rule it was planted for, so that no case passes for some other reason."""
    assert case["rule"] in {failure.rule for failure in check_sentence(case["sentence"], facts_for(case["step"]))}


def test_a_no_stays_a_no():
    facts = facts_for("forbidden")
    assert proves("Do not add the turmeric.", facts)
    assert "dropped_negation" in {failure.rule for failure in check_sentence("Add the turmeric.", facts)}


def test_an_optional_add_stays_optional():
    facts = facts_for("optional")
    assert proves("If you like, add the cashews.", facts)
    assert "dropped_condition" in {failure.rule for failure in check_sentence("Add the cashews.", facts)}


def test_a_no_in_one_of_two_sentences_is_never_reworded():
    """It could end up on the other one: "add salt, not turmeric" for "add turmeric, not salt"."""
    facts = facts_by_hand(("haldi mat daalna", LABELS["forbidden"][0]), ("namak daal do", LABELS["lone_na"][0]))
    assert facts.only_her_words == "which_sentence"
    assert not proves("Do not add the turmeric, add the salt.", facts)


def test_the_retry_reason_names_the_rule_and_the_word():
    reason = retry_reason(check_sentence("Boil 5 spoons garlic", facts_for("garlic")))
    assert "number_not_said: 5" in reason and "verb_not_in_step: boil" in reason


def test_a_long_sentence_is_refused():
    sentence = "Add the garlic" + " and the garlic" * LONGEST_SENTENCE
    assert [failure.rule for failure in check_sentence(sentence, facts_for("garlic"))] == ["too_long"]


def test_only_the_mark_of_the_rule_labeller_lets_the_english_say_add():
    marked, unmarked = facts_for("no_verb"), facts_for("no_verb_not_marked")
    assert marked.lines[0].add_inferred and marked.verb_names == ("add",) and not marked.add_said
    assert unmarked.verb_names == ()
    assert marked.facts_hash != unmarked.facts_hash


def test_the_rule_labeller_itself_marks_the_line():
    draft = build_draft(SavedRecipe(parts=labelled_recipe("kadhai mein tel daalo", "phir ek chutki hing")))
    lines = [line for step in draft.plan.steps for line in step_facts(draft.view, draft.lines, step).lines]
    assert {line.name: line.add_inferred for line in lines} == {"oil": False, "asafoetida": True}


def test_a_food_she_names_twice_may_stand_twice():
    """ "Jeera daalo, jeera chatakne do"."""
    facts = facts_for("crackle")
    assert facts.named.count("cumin") == 2
    assert proves("Add 2 spoons cumin to the cumin and let it crackle.", facts)  # clumsy, and not this rule's to refuse
    assert not proves("Add 2 spoons cumin to the cumin and the cumin and let it crackle.", facts)


def test_a_choice_between_two_actions_stays_in_her_words():
    facts = facts_by_hand(("प्याज काट लो या पीस लो", {"type": "step", "vessel_event": "none", "action_words": [2, 5],
                                                     "items": []}))
    assert facts.only_her_words == "choice"


def test_three_choices_need_both_ors():
    label = {"type": "step", "vessel_event": "add", "action_words": [6], "items": [
        {"ingredient_words": [word], "amount_words": [], "prep_words": []} for word in (1, 3, 5)]}
    facts = facts_by_hand(("ghee ya tel ya paani daalo", label))
    assert proves("Add ghee or oil or water.", facts)
    assert not proves("Add ghee, oil or water.", facts)
    assert not proves("Add ghee or oil and water.", facts)


def test_a_mark_without_an_add_is_no_permission():
    facts = facts_by_hand(("phir ek chutki hing", {**HING, "vessel_event": "none", "flags": ["verb_elided"]}))
    assert facts.verb_names == ()
