"""Her answers: what each kind changes in the recipe, and what it never changes."""

from dataclasses import replace

import pytest
from agent_fakes import HING, HOW_LONG, JEERA, ONION, toolbox
from andaaz import answers, cook_memory
from andaaz.checker.time_tags import check_timeline
from andaaz.checker.vessels import check_kitchen
from andaaz.contracts import Fill
from andaaz.cook_memory import CookMemory, Learned
from andaaz.kitchen_set import Confirmation, LinkState
from andaaz.lines import amount_for_card
from andaaz.state import work_out
from andaaz.timeline import Place
from andaaz.view import CheckSettings, FillPick, RecipeView, SavedAnswer
from checker_helpers import labelled_recipe, parts_from, raw_labels
from finish_helpers import NOW, make_table
from moto import mock_aws
from test_kitchen_set import BIG, SMALL

SAID_IT, NOT_THIS = "haan, yahi kaha tha", "nahi, kuchh aur kaha tha"


def question(box, kind):
    return next(q for q in (*box.draft.questions, *box.draft.tips) if q.kind == kind)


def give(box, kind, tapped=None, typed=None, skipped=False):
    key = question(box, kind).key
    box.call("apply_answer", {"question": key, "tapped": tapped, "typed": typed, "skipped": skipped})
    return key


def kinds(box):
    return [q.kind for q in box.draft.questions]


def line_with(box, word):
    return next(line for line in box.draft.lines if line.ingredient == word)


# Amounts

def test_no_to_a_heard_amount_is_kept_by_a_skip_and_ends_with_the_amount_she_types():
    box = toolbox("कुकर गरम करो", "35 कटोरी चावल डालो")
    key = give(box, "misheard_amount", tapped=NOT_THIS)
    asked = question(box, "misheard_amount")
    assert asked.key == key and asked.choices == () and asked.blocking  # now: how much was it?
    give(box, "misheard_amount", skipped=True)
    assert box.now.answers[key].value == NOT_THIS and box.now.answers[key].skipped
    assert amount_for_card(line_with(box, "चावल")) == "amount unclear"
    give(box, "misheard_amount", typed="साढ़े तीन कटोरी")
    assert "misheard_amount" not in kinds(box)
    assert amount_for_card(line_with(box, "चावल")) == "साढ़े तीन कटोरी"
    assert line_with(box, "चावल").amount_text == "35 कटोरी"  # her recording never changes


def test_a_pinch_is_confirmed_by_ingredient():
    box = toolbox()
    give(box, "sensitive_amount", tapped="poori chutki")
    assert "sensitive_amount" not in kinds(box)


# Steps

def test_her_step_moves_the_ingredient_once():
    box = toolbox()
    give(box, "forgot_where", tapped="P1S1")
    (placement,) = [p for p in work_out(box.draft.view).timeline.placements if p.segment_id == "P1S6"]
    assert (placement.place, placement.after_segment, placement.counted) == (Place.MOVED, "P1S1", True)
    shown = [number for step in box.draft.plan.steps for number in step.line_numbers]
    assert shown.count(line_with(box, "जीरा").line_number) == 1


def test_right_here_is_the_step_just_before_her_line():
    box = toolbox("कढ़ाई में तेल गरम करो", "प्याज डालो", "टमाटर डालो", "अरे जीरा तो पहले डालना था")
    give(box, "move_needs_answer", tapped="P1S4")
    (moved,) = [step for step in box.draft.plan.steps if step.moved_here]
    assert "P1S3" in moved.segment_ids


@pytest.mark.parametrize("kind, sentences, tapped", [
    ("when_added", ("तेल गरम करो", "प्याज डालो", "जीरा पहले डाला था"), "P1S1"),
    ("recap_only", ("तेल गरम करो", "प्याज डालो", "तो हमने तेल प्याज और राई डाली थी"), "P1S2"),
])
def test_when_it_went_in(kind, sentences, tapped):
    box = toolbox(*sentences)
    give(box, kind, tapped=tapped)
    assert kind not in kinds(box)
    (moved,) = [step for step in box.draft.plan.steps if step.moved_here]
    assert tapped in moved.segment_ids


def test_a_move_without_her_answer_still_fails_the_checker():
    """The new way to move an ingredient opens no door for anything else."""
    box = toolbox()
    give(box, "forgot_where", tapped="P1S1")
    state = work_out(box.draft.view)
    without = RecipeView(box.draft.view.parts, replace(box.draft.view.settings, her_answers={}))
    assert "move_backed" in {issue.rule for issue in check_timeline(without, state.timeline)}
    assert check_timeline(box.draft.view, state.timeline) == []


# Pans

class Video:
    def which_pan(self, segment_id, candidates):
        return "C" if segment_id == "P1S5" else None


def test_her_pan_is_confirmed_and_only_hers_counts():
    parts = parts_from("labels_dal_tadka", raw_labels("labels_dal_tadka"))
    asked = work_out(RecipeView(parts), video=Video())
    (finding,) = [f for f in asked.findings if f.kind == "which_pan"]
    key = "|".join(("which_pan", finding.segment_id, finding.ingredient or ""))
    view = RecipeView(parts, CheckSettings(her_answers={key: "B"}))
    state = work_out(view, video=Video())
    assert state.kitchen.confirmed_pan("P1S5") == "B"
    assert "which_pan" not in {finding.kind for finding in state.findings}
    assert not [issue for issue in check_kitchen(view, state.kitchen) if issue.segment_id == "P1S5"]
    assert "assignment_has_evidence" in {
        issue.rule for issue in check_kitchen(RecipeView(parts), state.kitchen)}


# Words code cannot turn into a value

def test_a_typed_answer_stays_as_her_words_and_changes_nothing_else():
    box = toolbox()
    before = box.draft.plan
    key = give(box, "forgot_where", typed="jab tel garam ho jaye")
    assert box.draft.view.settings.her_answers[key] == "jab tel garam ho jaye"
    assert "forgot_where" not in kinds(box) and box.draft.plan == before


def test_a_line_settled_only_in_her_words_gets_no_grams():
    """ "Ek katori chawal matlab 200 gram" gives grams. An open "each, or together?" answered in a
    sentence leaves the amount unsettled, so there are none."""
    sentences = ("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो")
    box = toolbox(*sentences)
    number = line_with(box, "चावल").line_number
    assert number in box.draft.grams
    key = "amount_shared|P1S2|"
    box.now = replace(box.now, answers={key: answers.HerAnswer(key, "amount_shared", "sab milakar", True, place="P1S2")})
    assert number not in box.now.build().grams


def test_her_tip_is_her_tip_and_no_time_or_amount():
    box = toolbox()
    before = box.draft
    give(box, "tip_how_long", typed="das minute")
    assert box.draft.cooks_tips == {HOW_LONG: "das minute"}
    assert box.draft.durations == before.durations and box.draft.lines == before.lines
    assert HOW_LONG not in [tip.key for tip in box.open_tips]


def test_servings_must_be_a_number_of_people():
    box = toolbox("ये तीन चार लोगों के लिए है", "कुकर में दाल डालो")
    with pytest.raises(answers.NotAnAnswer):
        answers.answer(question(box, "servings_not_clear"), typed="sab ke liye")
    give(box, "servings_not_clear", typed="4")
    assert box.draft.servings.low == 4


def test_answers_survive_saving():
    box = toolbox()
    give(box, "forgot_where", typed="jab tel garam ho jaye")
    give(box, "sensitive_amount", tapped="poori chutki")
    assert answers.from_saved(answers.to_saved(box.now.answers)) == box.now.answers


# Tips

@pytest.mark.parametrize("sentences, tips", [
    (("प्याज डालो", "सुनहरा होने तक भूनो", "टमाटर डालो"), ["tip_how_long"]),
    (("प्याज डालो", "सुनहरा होने तक दस मिनट भूनो", "टमाटर डालो"), []),  # she said how long
    (("प्याज डालो", "सुनहरा होने तक भूनो"), []),  # that line has a question already
    (("नमक स्वाद अनुसार डालो",), ["tip_how_much"]),
    (("नमक स्वाद अनुसार डालो", "एक चम्मच नमक डालो"), []),  # she said how much
    (("नमक स्वाद अनुसार डालो", "नमक स्वाद अनुसार डालो"), ["tip_how_much"]),
])
def test_tips_are_two_fixed_kinds(sentences, tips):
    assert [tip.kind for tip in toolbox("कुकर गरम करो", *sentences).draft.tips] == tips


def test_the_approved_wording():
    box = toolbox(*ONION, "दो कटोरी दाल डालो", memory=CookMemory(kitchen=(BIG, SMALL)))
    assert question(box, "tip_how_long").text == '"सुनहरा होने तक भूनो": how long does this usually take?'
    assert question(box, "tip_how_much").text == "नमक: how much do people usually add?"
    asked = question(box, "which_utensil")
    assert asked.text == '"दो कटोरी": which utensil did you measure with?'
    assert [(b.value, b.text) for b in asked.buttons] == [("V1", "badi katori"), ("V2", "choti katori")]


# Her utensils

DAL = ("कुकर में दो कटोरी दाल डालो", "एक कटोरी चावल डालो")


def test_one_answer_gives_grams_to_every_line_with_that_utensil():
    box = toolbox(*DAL, memory=CookMemory(kitchen=(BIG, SMALL)))
    assert box.draft.grams == {}
    give(box, "which_utensil", tapped="V2")
    assert set(box.draft.grams) == {line.line_number for line in box.draft.lines}
    assert "which_utensil" not in kinds(box)


def test_her_only_katori_is_assumed_and_gives_no_grams():
    box = toolbox(*DAL, memory=CookMemory(kitchen=(BIG,)))
    (group,) = box.draft.utensils
    assert group.link.state is LinkState.ASSUMED and box.draft.grams == {}
    assert "which_utensil" not in kinds(box)


@pytest.mark.parametrize("kitchen", [
    (), (replace(BIG, names=()), SMALL), (replace(BIG, names=("katori",)), replace(SMALL, names=("katori",)))])
def test_nothing_is_asked_when_there_is_nothing_to_pick_from(kitchen):
    box = toolbox(*DAL, memory=CookMemory(kitchen=kitchen))
    assert "which_utensil" not in kinds(box) and box.draft.grams == {}


def test_which_utensil_is_answered_with_a_tap_only():
    box = toolbox(*DAL, memory=CookMemory(kitchen=(BIG, SMALL)))
    with pytest.raises(answers.NotAnAnswer):
        answers.answer(question(box, "which_utensil"), typed="badi wali")


# What is remembered

def test_what_she_taught_is_saved_and_read_back():
    learned = Learned(
        sensitive=(SavedAnswer("हींग", "other", "एक चुटकी", "poori chutki"),),
        fills=(FillPick("r1", "katori", Fill.LEVEL),),
        utensils=(Confirmation("r1", "katori", "V1", frozenset({"V1", "V2"})),))
    with mock_aws():
        table = make_table()
        assert cook_memory.read_memory(table, "cook-1") == cook_memory.EMPTY
        table.put_item(Item=cook_memory.vessel_to_item("cook-1", BIG))
        table.put_item(Item={"pk": "COOK#cook-1", "sk": "DICT#safed", "means": "namak"})
        cook_memory.learn(table, "cook-1", "r2", Learned(), "2026-12-20T11:00:00")
        cook_memory.learn(table, "cook-1", "r1", Learned(), NOW.isoformat())
        cook_memory.learn(table, "cook-1", "r1", learned, NOW.isoformat())  # she changed an answer
        memory = cook_memory.read_memory(table, "cook-1")
    assert memory.kitchen == (BIG,) and memory.aliases == {"safed": "namak"}
    assert list(memory.learned) == ["r1", "r2"] and memory.learned["r1"] == learned


def test_only_taps_teach_and_they_save_the_question_next_time():
    box = toolbox()
    give(box, "sensitive_amount", tapped="poori chutki")
    give(box, "forgot_where", typed="jab tel garam ho jaye")
    learned = answers.learned_from(box.now.answers.values(), "r1", "other", box.draft.lines)
    assert learned == Learned(sensitive=(SavedAnswer("हींग", "other", "एक चुटकी", "poori chutki"),))
    later = toolbox(memory=CookMemory(learned={"r0": learned}))
    assert HING not in [q.key for q in later.draft.questions]
    same_recipe = toolbox(memory=CookMemory(learned={"r1": learned}))
    assert HING in [q.key for q in same_recipe.draft.questions]  # only what earlier recipes taught


def test_question_keys_do_not_change_when_the_numbers_do():
    box = toolbox()
    number = question(box, "forgot_where").question_number
    give(box, "sensitive_amount", tapped="poori chutki")
    assert question(box, "forgot_where").key == JEERA
    assert question(box, "forgot_where").question_number != number
    assert labelled_recipe(*ONION)  # the labels themselves are never touched
