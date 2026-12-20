"""Which of her katoris is it, by palm ratio: the rules, and what it does to a recipe. The readings here
are made by hand; test_palm.py and palm_kitchens.py make them from drawn hands."""

import math
from dataclasses import replace
from fractions import Fraction

import boto3
import pytest
from agent_fakes import toolbox
from andaaz.agent.tools import ToolRefused
from andaaz.contracts import Fill
from andaaz.cook_memory import (
    CookMemory,
    Learned,
    learn,
    read_memory,
    vessel_from_item,
    vessel_to_item,
)
from andaaz.kitchen_set import ANOTHER_ONE, LinkState, WeighedFood
from andaaz.palm import PalmRatio, Range
from andaaz.palm_match import KnownKatori, Matched, guess_by_order, match
from andaaz.utensil_links import Held, taught
from moto import mock_aws
from palm_kitchens import HELD, WRONG, cook, hold, verdict
from test_kitchen_set import BIG, SMALL

RICE = "कुकर में दो कटोरी चावल डालो"
RICE_LINE = 1001


def ratio(palms, error=0.14, shape_doubt=0.04, usual_grip=True):
    return PalmRatio(Range(palms * math.exp(-error), palms * math.exp(error)), shape_doubt, usual_grip)


def known(name, *palms, width=None):
    return KnownKatori(name, tuple(map(ratio, palms)), width and Range(width * 0.95, width * 1.05))


BADI, CHOTI = known("badi", 1.6), known("choti", 1.1)


# The rules

@pytest.mark.parametrize("palms, result, picked, could_be", [
    (1.6, Matched.SURE, "badi", ("badi",)),
    (1.12, Matched.SURE, "choti", ("choti",)),
    (1.45, Matched.UNSURE, "badi", ("badi",)),  # only just fits: it may be one she never set up
    (1.22, Matched.UNSURE, "choti", ("choti",)),
    (2.2, Matched.NO_MATCH, None, ()),
    (1.33, Matched.NO_MATCH, None, ()),  # between the two, and neither
    (0.7, Matched.NO_MATCH, None, ()),
])
def test_sure_unsure_and_no_match(palms, result, picked, could_be):
    found = match([ratio(palms)], [BADI, CHOTI])
    assert (found.result, found.vessel_id, found.could_be) == (result, picked, could_be)


def test_two_katoris_of_nearly_one_size_are_never_told_apart():
    """T8."""
    found = match([ratio(1.6)], [BADI, known("other", 1.75)])
    assert found.result is Matched.UNSURE and set(found.could_be) == {"badi", "other"}


def test_one_never_seen_in_her_hand_cannot_be_ruled_out():
    found = match([ratio(1.6)], [BADI, known("new")])
    assert found.result is Matched.UNSURE and found.vessel_id == "badi"
    assert match([ratio(1.6)], [known("badi"), known("choti")]).vessel_id is None


def test_with_ar_sizes_one_seen_katori_is_enough():
    """Her palm width, learned once: badi is 12 cm and 1.5 palms, so an 8 cm one is 1.0."""
    kitchen = [known("badi", 1.5, width=12.0), known("choti", width=8.0)]
    assert match([ratio(1.0)], kitchen).vessel_id == "choti"
    assert match([ratio(1.0)], kitchen).result is Matched.SURE
    assert match([ratio(1.0)], [kitchen[0], known("choti")]).result is Matched.UNSURE  # size unknown


def test_without_the_usual_grip_more_is_left_open():
    in_palm = ratio(1.6, usual_grip=False)
    assert match([ratio(1.6)], [BADI, known("choti", 1.22)]).result is Matched.SURE
    assert match([in_palm], [BADI, known("choti", 1.22)]).result is Matched.UNSURE


def test_every_clip_with_the_name_must_say_the_same():
    assert match([ratio(1.6), ratio(1.65)], [BADI, CHOTI]).result is Matched.SURE
    both = match([ratio(1.6), ratio(1.1)], [BADI, CHOTI])
    assert both.result is Matched.UNSURE and both.vessel_id is None
    assert match([ratio(1.6), ratio(1.45)], [BADI, CHOTI]).result is Matched.UNSURE


def test_one_wrong_tap_long_ago_makes_it_unsure_not_wrong():
    """choti was once confirmed as badi."""
    mixed = known("badi", 1.6, 1.1)
    for palms in (1.1, 1.6):
        assert match([ratio(palms)], [mixed, CHOTI]).result is not Matched.SURE


def test_the_first_video_only_pre_fills_by_order():
    kitchen = [known("badi", width=12.0), known("choti", width=8.5)]
    assert guess_by_order([ratio(1.1), ratio(1.55)], kitchen) == ["choti", "badi"]
    assert guess_by_order([ratio(1.1), ratio(1.15)], kitchen) == [None, None]  # the same one twice?
    assert guess_by_order([ratio(1.1)], kitchen) == [None]
    assert guess_by_order([ratio(1.1), ratio(1.55)], [kitchen[0], known("choti")]) == [None, None]


# In a recipe

def remembered(*palms, kitchen=(BIG, SMALL)):
    """Each utensil of her set was seen in her hand once before."""
    earlier = Learned(palms=tuple((vessel.vessel_id, ratio(p)) for vessel, p in
                                  zip(kitchen, palms, strict=True)))
    return CookMemory(kitchen=kitchen, learned={"monday": earlier})


def recipe(*palms, said=(RICE,), memory=None, **fields):
    held = tuple(Held(RICE_LINE + at, ratio(p)) for at, p in enumerate(palms) if p)
    return toolbox(*said, memory=memory or remembered(1.6, 1.1), held=held, **fields)


def link_of(box, at=0):
    return box.draft.utensils[at].link


def asked(box):
    return [q for q in box.open_questions if q.kind == "which_utensil"]


def test_sure_links_without_asking_and_gives_no_grams():
    """Even with a size that would give them: one katori of this very food, weighed by her."""
    weighed = replace(BIG, weighed=(WeighedFood(frozenset({"चावल"}), Fraction(190), Fill.LEVEL),))
    box = recipe(1.62, memory=remembered(1.6, 1.1, kitchen=(weighed, SMALL)))
    assert (link_of(box).state, link_of(box).vessel.vessel_id) == (LinkState.BY_PALM, "V1")
    assert asked(box) == [] and box.draft.grams == {} and not link_of(box).confirmed
    assert box.call("compare_to_kitchen_set", {"name": "कटोरी", "palm_ratio": None}) == {
        "utensil": "V1", "link": "by_palm", "counts_for_grams": False, "her_hand": "sure",
        "could_be": ["V1"]}


def test_unsure_asks_once_with_the_nearest_pre_filled():
    box = recipe(1.45)
    (question,) = asked(box)
    assert question.prefilled == "V1" and not question.blocking
    assert question.choices == ("V1", "V2", ANOTHER_ONE)
    assert "badi katori" in question.text and "दो कटोरी" in question.text
    assert question.clip_start is not None and box.draft.grams == {}
    box.call("apply_answer", {"question": question.key, "tapped": "V2", "typed": None, "skipped": False})
    assert link_of(box).state is LinkState.CONFIRMED and box.draft.grams  # her tap, not the guess


def test_no_match_asks_and_pre_fills_nothing():
    box = recipe(2.3)
    (question,) = asked(box)
    assert question.prefilled is None and question.choices[-1] == ANOTHER_ONE
    box.call("apply_answer", {"question": question.key, "tapped": ANOTHER_ONE, "typed": None,
                              "skipped": False})
    assert link_of(box).state is LinkState.ANOTHER and link_of(box).vessel is None
    assert asked(box) == [] and box.draft.grams == {}


def test_her_only_katori_is_assumed_until_her_hand_rules_it_out():
    memory = remembered(1.6, kitchen=(BIG,))
    assert link_of(recipe(None, memory=memory)).state is LinkState.ASSUMED
    assert link_of(recipe(1.6, memory=memory)).state is LinkState.BY_PALM
    assert link_of(recipe(1.45, memory=memory)).state is LinkState.ASSUMED
    assert len(asked(recipe(1.0, memory=memory))) == 1


def test_a_name_her_hand_contradicts_is_asked_and_never_called_a_mistake():
    said = ("कुकर में दो badi katori चावल डालो",)
    agrees, unsure, differs = (recipe(palms, said=said) for palms in (1.6, 1.45, 1.1))
    assert link_of(agrees).state is link_of(unsure).state is LinkState.AUTOMATIC and agrees.draft.grams
    (question,) = asked(differs)
    assert differs.draft.grams == {} and question.prefilled is None
    assert question.text.startswith("One thing to make sure of.")


def test_her_tap_here_always_wins():
    """Her hand rules badi out, and she says it was badi. She knows."""
    box = recipe(1.1, said=("कुकर में दो badi katori चावल डालो",))
    (question,) = asked(box)
    box.call("apply_answer", {"question": question.key, "tapped": "V1", "typed": None, "skipped": False})
    assert (link_of(box).state, link_of(box).vessel.vessel_id) == (LinkState.CONFIRMED, "V1")
    assert asked(box) == []


def test_a_second_katori_by_the_same_name_is_never_linked_by_one_clip():
    said = (RICE, "दूसरी कटोरी से एक कटोरी दाल डालो")
    assert link_of(recipe(1.6, None, said=said)).state is LinkState.ASK


def test_nothing_changes_without_a_kitchen_set_or_a_measurement():
    assert link_of(recipe(1.6, memory=CookMemory())).state is LinkState.ASK
    assert asked(recipe(1.6, memory=CookMemory())) == []
    (question,) = asked(recipe(None))
    assert question.choices == ("V1", "V2") and question.text == '"दो कटोरी": which utensil did you measure with?'


def test_the_tool_takes_one_more_clip_for_a_name_of_this_recipe():
    box = recipe(None)
    clip = {"low": 1.4, "high": 1.83, "shape_doubt": 0.04, "usual_grip": True}
    found = box.call("compare_to_kitchen_set", {"name": "कटोरी", "palm_ratio": clip})
    assert found["link"] == "by_palm" and found["utensil"] == "V1" and not found["counts_for_grams"]
    assert link_of(box).state is LinkState.ASK  # looking changes nothing
    with pytest.raises(ToolRefused):
        box.call("compare_to_kitchen_set", {"name": "गिलास", "palm_ratio": clip})


# What is remembered

def test_only_a_katori_she_named_or_tapped_teaches():
    sure = recipe(1.6)
    assert taught(sure.draft.utensils, sure.now.held) == ()
    named = recipe(1.6, said=("कुकर में दो badi katori चावल डालो",))
    assert taught(named.draft.utensils, named.now.held) == (("V1", named.now.held[0].ratio),)
    differs = recipe(1.1, said=("कुकर में दो badi katori चावल डालो",))
    assert taught(differs.draft.utensils, differs.now.held) == ()


def test_palms_and_widths_are_saved_and_read_back():
    wide = replace(BIG, width_cm=Range(11.4, 12.7))
    assert vessel_from_item(vessel_to_item("c1", wide)) == wide
    before = {**vessel_to_item("c1", wide)}
    del before["width_cm"]  # saved before S15
    assert vessel_from_item(before).width_cm is None
    learned = Learned(palms=(("V1", ratio(1.6)),))
    with mock_aws():
        table = boto3.resource("dynamodb", "ap-southeast-2").create_table(
            TableName="t", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("pk", "sk")])
        learn(table, "c1", "monday", learned, "2026-12-20")
        memory = read_memory(table, "c1")
    assert memory.learned["monday"] == learned
    assert memory.palms("friday") == {"V1": [ratio(1.6)]} and memory.palms("monday") == {}


# Made-up kitchen sets, drawn and measured the whole way

@pytest.mark.parametrize("apart", [0.30, 0.20, 0.10, 0.05])
def test_no_wrong_pick_from_a_drawn_kitchen_set(apart):
    found = []
    for seed in range(5):
        hers = cook(apart, seed)
        for pose in HELD:
            truth, reading = hold(hers, seed, pose)
            found += [verdict(reading, hers.seen, truth), verdict(reading, hers.sized, truth)]
    assert WRONG not in found
    assert apart < 0.3 or "right" in found
