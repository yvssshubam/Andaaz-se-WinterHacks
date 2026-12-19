"""Vessel links: confirmed links carry over to later recipes; sensitive answers do not."""

from fractions import Fraction

import pytest
from andaaz.checker import CheckSettings, check_recipe
from andaaz.contracts import SizeState, UtensilSize
from andaaz.grams import GramRange, GramsEngine, Why
from andaaz.kitchen_set import (
    AUTOMATIC_AFTER,
    Confirmation,
    KitchenVessel,
    LinkState,
    link_vessel,
    name_key,
)
from andaaz.lines import build_lines
from andaaz.state import work_out
from andaaz.view import RecipeView, SavedAnswer
from checker_helpers import labelled_recipe


def measured(low, high):
    return UtensilSize(SizeState.APPROXIMATE, Fraction(low), Fraction(high), "ml", "ar_capture")


BIG = KitchenVessel("V1", "katori", ("badi katori", "dal wali katori"), measured(170, 190))
SMALL = KitchenVessel("V2", "katori", ("choti katori",), measured(90, 110))
SPOON = KitchenVessel("V3", "spoon", (), measured(4, 6))
RICE = ("कुकर गरम करो", "दो कटोरी चावल डालो")


BOTH = frozenset({"V1", "V2"})


def tap(recipe, vessel, name="katori", offered=BOTH):
    return Confirmation(recipe, name, vessel, frozenset(offered))


def taps(*vessels, name="katori", offered=BOTH):
    """One tap per earlier recipe, oldest first."""
    return [tap(f"old{n}", vessel, name, offered) for n, vessel in enumerate(vessels)]


def link(name, kitchen, confirmations=(), sentences=RICE, unit="katori"):
    view = RecipeView(labelled_recipe(*sentences))
    return link_vessel(view, "today", name, unit, kitchen, confirmations)


def state(*args, **more):
    found = link(*args, **more)
    return found.state, found.vessel.vessel_id if found.vessel else None


def grams(sentences, found, **settings):
    parts = labelled_recipe(*sentences)
    chosen = CheckSettings(**settings)
    view = RecipeView(parts, chosen)
    engine = GramsEngine(view, work_out(view), check_recipe(parts, settings=chosen).questions)
    line = [line for line in build_lines(parts) if line.amount][-1]
    return engine.for_line(line, found.for_grams())


# The design's table

def test_her_own_name_for_it_links_automatically():
    assert state("badi katori", [BIG, SMALL]) == (LinkState.AUTOMATIC, "V1")
    assert state("बड़ी कटोरी", [BIG, SMALL]) == (LinkState.AUTOMATIC, "V1")
    assert state("dal wali katori", [BIG, SMALL]) == (LinkState.AUTOMATIC, "V1")


def test_her_only_katori_is_assumed_and_gives_no_grams():
    found = link("katori", [BIG, SPOON])
    assert (found.state, found.confirmed) == (LinkState.ASSUMED, False)
    assert grams(RICE, found).reason is Why.UTENSIL


def test_several_katoris_or_none_are_asked_about():
    assert state("katori", [BIG, SMALL]) == (LinkState.ASK, None)
    assert state("katori", [SPOON]) == (LinkState.ASK, None)


# Links she confirmed in earlier recipes

def test_a_link_confirmed_earlier_counts_and_gives_grams():
    found = link("katori", [BIG, SPOON], taps("V1"))
    assert (found.state, found.confirmed) == (LinkState.CONFIRMED_EARLIER, True)
    assert isinstance(grams(RICE, found), GramRange)


def test_after_enough_confirmations_the_link_is_automatic_even_with_several_katoris():
    kitchen = [BIG, SMALL]
    for times in range(1, AUTOMATIC_AFTER):
        assert state("katori", kitchen, taps(*["V1"] * times)) == (LinkState.ASK, "V1")
    found = link("katori", kitchen, taps(*["V1"] * AUTOMATIC_AFTER))
    assert found.state is LinkState.AUTOMATIC
    assert isinstance(grams(RICE, found), GramRange)


def test_a_pre_filled_question_gives_no_grams():
    assert grams(RICE, link("katori", [BIG, SMALL], taps("V1"))).reason is Why.UTENSIL


def test_five_lines_of_one_recipe_are_one_confirmation():
    same = [tap("old", "V1")] * 5
    assert state("katori", [BIG, SMALL], same) == (LinkState.ASK, "V1")


def test_her_tap_today_wins():
    today = [*taps("V1", "V1", "V1"), tap("today", "V2")]
    assert state("katori", [BIG, SMALL], today) == (LinkState.CONFIRMED, "V2")


def test_three_matching_confirmations_are_automatic():
    assert state("katori", [BIG, SMALL], taps("V1", "V1", "V1")) == (LinkState.AUTOMATIC, "V1")


@pytest.mark.parametrize("vessels", [
    ("V2", "V1", "V1"), ("V1", "V2", "V1"), ("V1", "V1", "V2"),
    ("V2", "V1", "V1", "V1"), ("V1", "V1", "V1", "V2"), ("V2", *["V1"] * 10),
])
def test_one_different_confirmation_means_always_a_pre_filled_question(vessels):
    found = link("katori", [BIG, SMALL], taps(*vessels))
    assert (found.state, found.vessel.vessel_id) == (LinkState.ASK, vessels[-1])
    assert grams(RICE, found).reason is Why.UTENSIL


def test_a_mis_tap_fixed_in_the_same_recipe_does_not_count():
    fixed = [tap("older", "V2"), tap("older", "V1")]
    assert state("katori", [BIG, SMALL], [*fixed, *taps("V1", "V1", "V1")]) == (
        LinkState.AUTOMATIC, "V1")
    assert state("katori", [BIG, SMALL], [*fixed, *taps("V1", "V1")]) == (
        LinkState.AUTOMATIC, "V1")  # the fixed recipe is one of the three


def test_a_final_pick_that_differs_still_counts():
    changed_to_other = [tap("older", "V1"), tap("older", "V2")]
    assert state("katori", [BIG, SMALL], [*changed_to_other, *taps("V1", "V1", "V1")]) == (
        LinkState.ASK, "V1")


# A utensil added to her set later

def test_a_second_katori_ends_the_automatic_link():
    alone = taps("V1", "V1", "V1", offered={"V1"})
    assert state("katori", [BIG], alone) == (LinkState.AUTOMATIC, "V1")
    found = link("katori", [BIG, SMALL], alone)
    assert (found.state, found.vessel.vessel_id) == (LinkState.ASK, "V1")
    assert grams(RICE, found).reason is Why.UTENSIL
    tapped = link("katori", [BIG, SMALL], [*alone, tap("today", "V1")])
    assert isinstance(grams(RICE, tapped), GramRange)


def test_after_a_second_katori_three_new_confirmations_are_needed():
    alone = taps("V1", "V1", "V1", offered={"V1"})
    new = [tap(f"new{n}", "V1") for n in range(3)]
    assert state("katori", [BIG, SMALL], [*alone, *new[:2]]) == (LinkState.ASK, "V1")
    assert state("katori", [BIG, SMALL], [*alone, *new]) == (LinkState.AUTOMATIC, "V1")


def test_a_name_that_is_in_no_vessel_is_asked_again_too():
    alone = taps("V1", "V1", "V1", name="purani katori", offered={"V1"})
    assert state("purani katori", [BIG], alone) == (LinkState.AUTOMATIC, "V1")
    assert state("purani katori", [BIG, SMALL], alone) == (LinkState.ASK, "V1")


def test_adding_a_spoon_does_not_touch_the_katori():
    alone = taps("V1", "V1", "V1", offered={"V1"})
    assert state("katori", [BIG, SPOON], alone) == (LinkState.AUTOMATIC, "V1")


@pytest.mark.parametrize("times, expected, gives_grams", [
    (0, LinkState.ASSUMED, False),
    (1, LinkState.CONFIRMED_EARLIER, True),
    (2, LinkState.CONFIRMED_EARLIER, True),
    (3, LinkState.AUTOMATIC, True),
])
def test_a_set_with_a_single_katori(times, expected, gives_grams):
    found = link("katori", [BIG, SPOON], taps(*["V1"] * times))
    assert (found.state, found.vessel.vessel_id) == (expected, "V1")
    assert isinstance(grams(RICE, found), GramRange) is gives_grams


def test_a_single_katori_left_after_she_removed_another_is_still_asked_about():
    assert state("katori", [BIG], taps("V2", "V1", "V1", "V1")) == (LinkState.ASK, "V1")


@pytest.mark.parametrize("extra", ["दूसरी कटोरी दाल डालो", "एक छोटी कटोरी दाल डालो"])
def test_another_katori_in_this_recipe_is_never_quietly_the_same_one(extra):
    found = state("katori", [BIG], taps("V1", "V1", "V1"), sentences=(*RICE, extra))
    assert found == (LinkState.ASK, "V1")


def test_taps_for_another_name_or_a_vessel_she_removed_do_not_count():
    assert state("katori", [BIG, SMALL], taps("V1", "V1", "V1", name="purani katori")) == (
        LinkState.ASK, None)
    assert state("katori", [BIG, SMALL], taps("V9", "V9", "V9")) == (LinkState.ASK, None)


def test_the_size_belongs_to_the_vessel():
    """Sizing V1 later gives grams to every recipe linked to it."""
    unsized = KitchenVessel("V1", "katori")
    assert grams(RICE, link("katori", [unsized], taps("V1"))).reason is Why.SIZE_UNKNOWN
    assert isinstance(grams(RICE, link("katori", [BIG], taps("V1"))), GramRange)


def test_her_own_words_still_count_beside_an_assumed_link():
    sentences = ("एक कटोरी चावल मतलब 200 ग्राम", *RICE)
    assert grams(sentences, link("katori", [BIG], sentences=sentences)).shown == (140, 1040)


def test_names_compare_across_scripts():
    assert name_key("choti katori") == name_key("छोटी कटोरी") != name_key("katori")


# Saved sensitive and misheard answers never allow grams, whatever the vessel link

SPOON_TAPS = taps("V3", "V3", "V3", name="chammach", offered={"V3"})
SWEET = ("बर्तन में दूध डालो", "चीनी डालो", "एक चम्मच नमक डालो")


def test_a_saved_sensitive_answer_never_allows_grams_even_with_an_automatic_link():
    found = link("chammach", [SPOON], SPOON_TAPS, sentences=SWEET, unit="spoon")
    assert found.state is LinkState.AUTOMATIC
    saved = SavedAnswer("नमक", "sweet", "एक चम्मच", "haan, itna hi")
    assert grams(SWEET, found, saved_sensitive=(saved,)).reason is Why.SENSITIVE
    answered = grams(SWEET, found, sensitive_answers={"नमक": "haan, itna hi"})
    assert isinstance(answered, GramRange)


def test_a_saved_answer_never_settles_a_misheard_amount():
    sentences = ("कुकर गरम करो", "35 चम्मच हींग डालो")
    found = link("chammach", [SPOON], SPOON_TAPS, sentences=sentences, unit="spoon")
    saved = (SavedAnswer("हींग", "other", "35 चम्मच", "haan, itna hi"),)
    assert grams(sentences, found, saved_sensitive=saved).reason is Why.AMOUNT_UNCLEAR
    asked = check_recipe(labelled_recipe(*sentences), settings=CheckSettings(saved_sensitive=saved))
    assert [(q.rule, q.blocking) for q in asked.questions] == [("misheard_amount", True)]
