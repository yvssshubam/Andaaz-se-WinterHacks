"""The card: her words always, grams only when the range is within 10 percent of its middle."""

import dataclasses
from fractions import Fraction

import pytest
from andaaz.card import CardAmount, card_amount, fits_the_card
from andaaz.checker import CheckSettings, check_recipe
from andaaz.checker.grams import check_cards
from andaaz.contracts import Fill, SizeState, UtensilSize
from andaaz.grams import GramRange, GramsEngine, NoGrams, Why
from andaaz.kitchen_set import KitchenVessel, LinkState, VesselLink, WeighedFood
from andaaz.lines import build_lines
from andaaz.sizes import UtensilLink, size_text
from andaaz.state import work_out
from andaaz.text import match_key
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe

STATED = "एक कटोरी मतलब 200 एमएल"
RICE_FOOD = frozenset({match_key("चावल")})


def worked_out(add, link=None, said=STATED, **settings):
    parts = labelled_recipe(*([said] if said else []), "कुकर गरम करो", add)
    chosen = CheckSettings(**settings)
    view = RecipeView(parts, chosen)
    engine = GramsEngine(view, work_out(view), check_recipe(parts, settings=chosen).questions)
    line = [line for line in build_lines(parts) if line.amount][-1]
    return engine, line, engine.for_line(line, link)


def card(*args, **more):
    return card_amount(*worked_out(*args, **more))


def measured(low, high):
    size = UtensilSize(SizeState.APPROXIMATE, Fraction(low), Fraction(high), "ml", "ar_capture")
    return UtensilLink("katori", size, confirmed=True)


@pytest.mark.parametrize("low, high, fits", [
    (90, 110, True), (100, 122, True), (900, 1101, False), (100, 123, False), (1, 10, False),
    (130, 270, False),
])
def test_grams_fit_only_within_ten_percent_of_the_middle(low, high, fits):
    assert fits_the_card(GramRange(Fraction(low), Fraction(high), "x")) is fits


def test_the_rule_reads_the_range_before_rounding():
    tight = GramRange(Fraction(91), Fraction(111), "x")  # shown as 90 to 120
    assert tight.shown == (90, 120)
    assert fits_the_card(tight)


@pytest.mark.parametrize("add, words", [
    ("दो समतल कटोरी चावल डालो", "level"), ("दो कटोरी भर के चावल डालो", "heaped"),
    ("दो कटोरी चावल डालो", None),
])
def test_a_wide_range_shows_her_words_and_how_to_get_grams(add, words):
    shown = card(add)
    assert shown.grams is None
    assert shown.hint == "Weigh one katori of rice once to get grams."
    assert "दो" in shown.words and "कटोरी" in shown.words
    assert shown.words.endswith(f", {words}") if words else "," not in shown.words


def test_water_in_a_measured_katori_shows_grams():
    assert card("दो कटोरी पानी डालो", measured(170, 190), said=None) == \
        CardAmount("दो कटोरी", grams="about 330 to 390 g")


def test_the_middle_is_never_on_the_card():
    _, _, result = worked_out("दो समतल कटोरी चावल डालो")
    middle = str(int((result.low + result.high) / 2))
    shown = card("दो समतल कटोरी चावल डालो")
    assert middle not in f"{shown.words} {shown.hint}"


@pytest.mark.parametrize("add", ["एक चुटकी चावल डालो", "एक मुट्ठी चावल डालो", "200 ग्राम चावल डालो"])
def test_no_hint_where_a_katori_would_not_help(add):
    shown = card(add)
    assert shown.grams is shown.hint is None
    assert shown.words


# Weighed by her: 5 percent each way, and only level to level (approved 2026-12-19)

def weighed_link(food=RICE_FOOD, fill=Fill.LEVEL, state=LinkState.CONFIRMED):
    size = UtensilSize(SizeState.APPROXIMATE, Fraction(170), Fraction(190), "ml", "ar_capture")
    vessel = KitchenVessel("V1", "katori", (), size,
                           weighed=(WeighedFood(RICE_FOOD, Fraction(160), fill),))
    return VesselLink(state, vessel).for_grams(food)


def test_a_weighed_katori_is_a_range_for_that_food_only():
    link = weighed_link()
    assert (link.size.low, link.size.high) == (152, 168)
    assert size_text(link.size).endswith("weighed by her")
    assert weighed_link(food=frozenset({match_key("आटा")})).size.measure == "ml"
    assert weighed_link(food=None).size.measure == "ml"
    with pytest.raises(ValueError, match="weighed food only"):
        dataclasses.replace(link, food=None)
    for low, high in ((160, 160), (153, 167)):
        with pytest.raises(ValueError):
            UtensilSize(SizeState.APPROXIMATE, Fraction(low), Fraction(high), "gram",
                        "weighed_by_her")


def test_weighed_level_and_a_level_line_shows_grams():
    shown = card("दो समतल कटोरी चावल डालो", weighed_link(), said=None)
    assert shown.grams == "about 300 to 340 g"


def test_weighed_level_and_a_heaped_line_shows_no_grams():
    add = "दो कटोरी भर के चावल डालो"
    _, _, result = worked_out(add, weighed_link(), said=None)
    assert (result.low, result.high) == (2 * 152 * Fraction(12, 10), 2 * 168 * 2)
    assert card(add, weighed_link(), said=None).grams is None


def test_weighed_level_and_no_fill_word_waits_for_her_answer():
    add = "दो कटोरी चावल डालो"
    _, _, result = worked_out(add, weighed_link(), said=None)
    assert (result.low, result.high) == (2 * 152, 2 * 168 * 2)
    assert card(add, weighed_link(), said=None) == CardAmount("दो कटोरी")
    level = card(add, weighed_link(), said=None, fill_answers={"katori": Fill.LEVEL})
    assert level.grams == "about 300 to 340 g"
    heaped = card(add, weighed_link(), said=None, fill_answers={"katori": Fill.HEAPED})
    assert heaped.grams is None


@pytest.mark.parametrize("fill", [Fill.HEAPED, Fill.UNKNOWN, Fill.HALF])
@pytest.mark.parametrize("add", ["दो समतल कटोरी चावल डालो", "दो कटोरी भर के चावल डालो",
                                 "दो कटोरी चावल डालो"])
def test_a_katori_not_weighed_level_shows_no_grams(fill, add):
    """Not even for the same fill, or after "same as your katori": two heaps differ."""
    assert card(add, weighed_link(fill=fill), said=None).grams is None
    assert card(add, weighed_link(fill=fill), said=None, same_fill_answers={"P1S2": True}).grams is None


def test_weighed_water_needs_no_fill_word():
    water = frozenset({match_key("पानी")})
    vessel = KitchenVessel("V1", "katori", (), UtensilSize(),
                           weighed=(WeighedFood(water, Fraction(200)),))
    link = VesselLink(LinkState.CONFIRMED, vessel).for_grams(water)
    assert card("एक कटोरी पानी डालो", link, said=None).grams == "about 190 to 210 g"


def test_an_unconfirmed_weighed_katori_gives_nothing():
    link = weighed_link(state=LinkState.ASSUMED)
    _, _, result = worked_out("दो समतल कटोरी चावल डालो", link, said=None)
    assert result == NoGrams(Why.UTENSIL)


def test_the_checker_passes_a_true_card():
    engine, line, result = worked_out("दो कटोरी चावल डालो")
    shown = card_amount(engine, line, result)
    assert check_cards(engine, [line], {line.line_number: shown}) == []
