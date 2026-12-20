"""Servings: relative unless she stated a base, and never half a pinch."""

from fractions import Fraction

import pytest
from andaaz.numbers import read_amounts
from andaaz.servings import ADD_SLOWLY, ScaledAmount, base_servings, factor_for, scaled
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe


def base(*sentences, tapped=None):
    found = base_servings(RecipeView(labelled_recipe(*sentences)), tapped)
    return (int(found.low), found.unit) if found else None


def scale(words, factor, sensitive=False):
    (amount,) = read_amounts(words.split())
    return scaled(amount, words, Fraction(factor), sensitive)


@pytest.mark.parametrize("sentences, expected", [
    (["4 लोगों के लिए"], (4, "people")),
    (["दो कप के लिए"], (2, "cup")),
    (["दो कप चाय के लिए दूध डालो"], (2, "cup")),
    (["कुकर गरम करो"], None),
    (["4 लोगों के लिए", "6 लोगों के लिए"], None),  # two numbers: no base
    (["4 5 लोगों के लिए"], None),  # a range
    (["4 लोगों के लिए नहीं"], None),
    (["दो कप आटे के लिए एक चम्मच नमक"], None),  # a measure of flour
    (["4 लोगों को परोसो"], None),
])
def test_the_base_comes_only_from_her_words(sentences, expected):
    assert base(*sentences) == expected


def test_the_upload_tap_is_a_base_unless_her_words_differ():
    assert base("कुकर गरम करो", tapped=3) == (3, "people")
    assert base("4 लोगों के लिए", tapped=3) is None


def test_without_a_base_only_relative_scaling_is_allowed():
    with pytest.raises(ValueError, match="only relatively"):
        factor_for(None, 6)
    view = RecipeView(labelled_recipe("4 लोगों के लिए"))
    assert factor_for(base_servings(view), 6) == Fraction(3, 2)


def test_her_amounts_scale_exactly_and_her_words_stay():
    doubled = scale("paune do katori", 2)
    assert (doubled.low, doubled.high, doubled.unit) == (Fraction(7, 2), Fraction(7, 2), "katori")
    assert doubled.her_words == "paune do katori"
    assert scale("do teen", 2).high == 6


@pytest.mark.parametrize("words, factor, low, high", [
    ("ek chutki", 2, 2, 2), ("ek chutki", "3/2", 1, 2), ("do chutki", "3/4", 1, 2),
    ("ek mutthi", "5/2", 2, 3),
])
def test_pinches_and_handfuls_stay_whole(words, factor, low, high):
    result = scale(words, factor)
    assert (result.low, result.high, result.less_than_one) == (low, high, False)


@pytest.mark.parametrize("words, factor, low, high", [
    ("chhe kali lahsun", "1/4", 1, 2), ("chhe kali lahsun", "3/2", 9, 9), ("do sookhi lal mirch", "3/4", 1, 2),
])
def test_counts_round_to_whole_items(words, factor, low, high):
    result = scale(words, factor)
    assert (result.low, result.high) == (low, high)
    assert result.low.denominator == 1 and result.high.denominator == 1


def test_less_than_one_item_says_so_and_shows_no_number():
    result = scale("ek pyaaz", "1/2")
    assert (result.low, result.less_than_one) == (None, True)


@pytest.mark.parametrize("words", ["ek chutki", "ek mutthi"])
def test_half_a_pinch_is_never_shown(words):
    result = scale(words, "1/2")
    assert (result.low, result.less_than_one) == (None, True)
    with pytest.raises(ValueError, match="never shown as a fraction"):
        ScaledAmount(words, Fraction(1, 2), Fraction(1, 2), result.unit)


def test_every_sensitive_line_says_add_slowly_when_scaled():
    for words in ("ek chutki", "aadha chammach", "5 gram"):
        assert scale(words, 2, sensitive=True).note == ADD_SLOWLY
        assert scale(words, "1/2", sensitive=True).note == ADD_SLOWLY
    assert scale("ek chutki", 1, sensitive=True).note is None
    assert scaled(None, None, Fraction(2), sensitive=True).note == ADD_SLOWLY


@pytest.mark.parametrize("words", ["paanch minute", "teen seeti", "35 katori", "180 degree"])
def test_times_whistles_and_misheard_amounts_never_scale(words):
    result = scale(words, 2)
    assert (result.low, result.high) == (None, None)
    assert result.her_words == words
