"""S10 step 4: phases and steps from her labelled lines. Plain code, checked by rules of its own."""

import json
from dataclasses import replace

import pytest
from andaaz.checker.phases import check_phases
from andaaz.contracts import Phase, PhaseKind, VesselRole
from andaaz.lines import build_lines
from andaaz.phases import Waiting, plan
from andaaz.state import work_out
from andaaz.view import CheckSettings, RecipeView
from checker_helpers import TESTS, labelled_recipe, part_of, parts_from, raw_labels


def worked_out(parts, settings=None):
    view = RecipeView(parts, settings)
    state, lines = work_out(view), build_lines(parts, settings)
    return view, state, lines, plan(view, state, lines)


def planned(parts, settings=None):
    """The plan, after the checker has agreed with it."""
    view, state, lines, the_plan = worked_out(parts, settings)
    assert check_phases(view, state, lines, the_plan) == []
    return the_plan


def fixture(name):
    return parts_from(name, raw_labels(name))


def said(the_plan):
    """Her sentences, grouped the way the card would show them."""
    return [[list(step.sentences) for step in the_plan.steps if step.phase == phase.phase_number]
            for phase in the_plan.phases]


# ---- several pans: the dal, its tadka and the cashew garnish ----

def test_the_dal_and_tadka_come_out_in_an_order_that_can_be_cooked():
    the_plan = planned(fixture("labels_dal_tadka"))
    assert [(phase.pan_words, phase.role) for phase in the_plan.phases] == [
        ("cooker", VesselRole.MAIN), ("chhoti kadhai", VesselRole.TADKA), ("tawa", VesselRole.GARNISH),
        ("cooker", VesselRole.MAIN)]
    assert said(the_plan) == [
        [["cooker mein dal paani haldi namak"]],
        [["chhoti kadhai mein ghee jeera"], ["isme lehsun daalo"]],
        [["tawa pe kaju bhoon lete hain garnish ke liye"]],
        [["ab tadka dal mein daal do"], ["upar se kaju daal ke serve karo"]],
    ]


def test_the_pan_she_used_while_another_was_still_going_is_meanwhile():
    the_plan = planned(fixture("labels_dal_tadka"))
    assert [phase.meanwhile_with for phase in the_plan.phases] == [None, None, 2, None]


def test_cues_stay_with_their_step():
    the_plan = planned(fixture("labels_dal_tadka"))
    assert {step.step_number: step.cue_segments for step in the_plan.steps if step.cue_segments} == {
        1: ("P1S2",), 3: ("P1S6",)}


def test_no_phase_or_step_gets_a_made_up_name():
    the_plan = planned(fixture("labels_dal_tadka"))
    assert all(phase.title is None for phase in the_plan.phases)
    assert all(step.title is None for step in the_plan.steps)
    (first, *_) = planned(labelled_recipe("प्याज डालो")).phases
    assert first.pan_words is None  # she never named the pan, so nobody does


# ---- one pan: split by stage ----

def test_one_pan_is_split_when_she_says_it_is_done_and_moves_on():
    the_plan = planned(labelled_recipe(
        "कढ़ाई में दो चम्मच तेल डालो", "मसाला डालो", "सुनहरा होने तक", "हाँ अब हो गया", "सब्जी डालो"))
    assert said(the_plan) == [[["कढ़ाई में दो चम्मच तेल डालो", "मसाला डालो"]], [["सब्जी डालो"]]]
    assert [phase.boundary_unclear for phase in the_plan.phases] == [False, False]
    assert the_plan.said_done == ("P1S4",)  # not an action, and not lost either


def test_the_boundary_is_marked_unclear_when_she_only_moved_on():
    the_plan = planned(labelled_recipe("कढ़ाई में प्याज डालो", "सुनहरा होने तक", "टमाटर डालो"))
    assert [phase.boundary_unclear for phase in the_plan.phases] == [False, True]


def test_stirring_after_the_cue_is_not_a_new_stage():
    the_plan = planned(labelled_recipe("कढ़ाई में प्याज डालो", "सुनहरा होने तक", "अच्छे से मिलाओ"))
    assert len(the_plan.phases) == 1


# ---- the Ingredients phase ----

def test_her_list_and_her_prep_make_the_ingredients_phase():
    the_plan = planned(fixture("labels_part01"))
    first = the_plan.phases[0]
    assert first.kind is PhaseKind.INGREDIENTS and first.pan is None
    assert said(the_plan)[0] == [["चावल रातभर भिगोए थे"], ["तब तक टमाटर काट लेते हैं"]]
    assert [step.meanwhile for step in the_plan.steps[:2]] == [False, True]


def test_a_recipe_without_prep_has_no_ingredients_phase():
    assert planned(labelled_recipe("कढ़ाई में प्याज डालो")).phases[0].kind is PhaseKind.COOKING


# ---- steps ----

def test_adds_in_a_row_become_one_step_up_to_four_ingredients():
    the_plan = planned(labelled_recipe(
        "कढ़ाई में प्याज डालो", "टमाटर डालो", "हल्दी डालो", "धनिया डालो", "जीरा डालो"))
    assert [len(step.sentences) for step in the_plan.steps] == [4, 1]


@pytest.mark.parametrize("sentences, steps", [
    pytest.param(("कढ़ाई में जीरा डालो", "अब इसको ऐसे वाला", "प्याज डालो"), 2, id="a_line_nobody_understood"),
    pytest.param(("कढ़ाई में जीरा डालो", "थोड़ी देर पकाओ", "प्याज डालो"), 3, id="cooking_in_between"),
    pytest.param(("कढ़ाई में प्याज डालो", "सुनहरा होने तक", "टमाटर डालो"), 2, id="a_cue_in_between"),
    pytest.param(("कढ़ाई में प्याज डालो", "पसंद हो तो मिर्च डालो"), 2, id="an_add_she_leaves_open"),
])
def test_adds_are_not_joined_over_something_that_matters(sentences, steps):
    assert len(planned(labelled_recipe(*sentences)).steps) == steps


def test_steps_point_at_lines_and_show_her_final_amount():
    the_plan = planned(fixture("labels_two_parts"))
    salt = next(step for step in the_plan.steps if step.sentences == ("namak ek chammach daalo",))
    assert salt.line_numbers == (2002,)  # "nahi nahi dhai chammach", said in part 2
    assert not any(hasattr(salt, name) for name in ("amount", "amounts", "grams"))


def test_a_forgotten_item_waits_until_its_place_is_known_and_then_moves():
    forgot = {"type": "step", "time_tag": "forgot_says_where", "time_tag_words": [3, 4, 5],
              "action_words": [4, 5], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}]}
    add = {"type": "step", "time_tag": "now", "vessel_event": "add", "vessel": "A", "action_words": [2],
           "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}]}
    parts = [part_of(("tel daalo", add), ("pyaaz daalo", add), ("jeera to pehle daalna tha", forgot))]
    assert planned(parts).waiting == (Waiting("P1S3", "place_unknown"),)
    agreed = CheckSettings(second_opinions={"P1S3": "yes"})
    moved = planned(parts, agreed)
    assert moved.waiting == ()
    assert [step.moved_here for step in moved.steps if step.moved_here] == [("P1S3",)]


def test_the_live_recording_gives_a_plan_that_passes():
    pytest.importorskip("test_live_run1", exc_type=ImportError)
    from test_live_run1 import Run

    the_plan = planned([Run().checked.part])
    assert len(the_plan.steps) > 20 and all(step.sentences for step in the_plan.steps)


# ---- planted errors: the checker must catch each, whoever made it ----

CASES = json.loads((TESTS / "eval/planted_errors/phases.json").read_text(encoding="utf-8"))


def planted(the_plan, plant):
    steps, phases = list(the_plan.steps), list(the_plan.phases)

    def renumbered(rows):
        return tuple(replace(step, step_number=n) for n, step in enumerate(rows, start=1))

    if "drop_step" in plant:
        steps = [step for step in steps if step.step_number != plant["drop_step"]]
    if "repeat_step" in plant:
        steps.insert(plant["repeat_step"], steps[plant["repeat_step"] - 1])
    if "order" in plant:
        steps = [replace(steps[n - 1], phase=1) for n in plant["order"]]
        phases = phases[:1]
    if "merge" in plant:
        one, two = (steps[n - 1] for n in plant["merge"])
        joined = replace(one, segment_ids=one.segment_ids + two.segment_ids,
                         sentences=one.sentences + two.sentences,
                         line_numbers=one.line_numbers + two.line_numbers)
        steps = [joined, *(step for step in steps if step not in (one, two))]
    if "move_cues" in plant:
        source, target = (steps[n - 1] for n in plant["move_cues"])
        steps[plant["move_cues"][1] - 1] = replace(target, cue_segments=source.cue_segments)
        steps[plant["move_cues"][0] - 1] = replace(source, cue_segments=())
    if "step" in plant:
        fields = {name: tuple(value) if isinstance(value, list) else value for name, value in plant["set"].items()}
        steps[plant["step"] - 1] = replace(steps[plant["step"] - 1], **fields)
    if "phase" in plant:
        phases[plant["phase"] - 1] = replace(phases[plant["phase"] - 1], **plant["set"])
    if "add_phase" in plant:
        phases.append(Phase(len(phases) + 1, PhaseKind.COOKING))
    return replace(the_plan, steps=renumbered(steps), phases=tuple(phases),
                   said_done=tuple(plant.get("said_done", the_plan.said_done)))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_planted_phase_errors(case):
    view, state, lines, the_plan = worked_out(fixture(case["recipe"]))
    assert check_phases(view, state, lines, the_plan) == []
    caught = {issue.rule for issue in check_phases(view, state, lines, planted(the_plan, case["plant"]))}
    assert set(case["expect"]) <= caught
