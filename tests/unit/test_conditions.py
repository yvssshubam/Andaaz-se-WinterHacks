"""Adds she makes only sometimes, squeezing, and words that are no ingredient (live run 1)."""

from dataclasses import replace
from fractions import Fraction

import pytest
from andaaz.checker.lines import check_lines
from andaaz.contracts import ReadingStatus, UnitKind
from andaaz.labeller_rules import label_segments
from andaaz.lines import build_lines, lines_for_card
from andaaz.numbers import read_amounts
from andaaz.servings import ScaledAmount, scaled
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe


def recipe(*sentences):
    return labelled_recipe("कुकर गरम करो", *sentences)


def names(parts):
    return [line.ingredient for line in build_lines(parts) if line.ingredient]


# A condition and its add, cut apart by a pause


@pytest.mark.parametrize("condition, add", [
    ("अगर दाल बहुत गाढ़ी लगे", "तो आधा गिलास पानी डालो"),
    ("दाल गाढ़ी लगे", "तो पानी डालो"),
    ("थोड़ा कम लग रहा है", "तो एक चुटकी नमक डालो"),
    ("पसंद हो", "तो हरी मिर्च डालो"),
    ("agar daal gaadhi lage", "to aadha glass paani daalo"),
])
def test_the_add_carries_the_condition_from_the_line_before(condition, add):
    (line,) = [x for x in lines_for_card(build_lines(recipe(condition, add))) if x.segment_id == "P1S3"]
    assert line.only_if == condition


@pytest.mark.parametrize("before, add", [
    ("जब घी गरम हो जाए", "तो दो चम्मच जीरा डालो"),  # a time, not a condition
    ("प्याज पक गया है", "तो टमाटर डालो"),
    ("अगर दाल गाढ़ी लगे", "दो चम्मच घी डालो"),  # no "to": nothing ties it to the condition
    ("दाल डालो", "तो पानी डालो"),
])
def test_other_lines_before_an_add_are_no_condition(before, add):
    assert [line.only_if for line in build_lines(recipe(before, add))
            if line.segment_id == "P1S3"] == [None]


def test_a_line_that_lost_or_made_up_a_condition_fails_the_check():
    parts = recipe("अगर दाल गाढ़ी लगे", "तो आधा गिलास पानी डालो")
    view, lines = RecipeView(parts), build_lines(parts)

    def failed(changed):
        return "her_condition_is_on_the_line" in {issue.rule for issue in check_lines(view, changed)}

    assert not failed(lines)
    assert failed([replace(line, only_if=None) for line in lines])
    assert failed([replace(line, only_if="अगर मन हो") for line in lines])


# Squeezing water out


@pytest.mark.parametrize("sentence", ["और उसका पानी निचोड़ दीजिए", "पानी निचोड़ दो", "paani nichod do"])
def test_squeezing_water_out_adds_nothing(sentence):
    parts = recipe("दाल डालो", sentence)
    (line,) = [line for line in build_lines(parts) if line.segment_id == "P1S3"]
    assert (line.vessel_event.value, line.ingredient) == ("none", None)
    assert line.her_words == sentence


def test_lemon_squeezed_over_the_dish_is_still_an_add():
    parts = recipe("दाल डालो", "नींबू निचोड़ दो")
    (line,) = [line for line in build_lines(parts) if line.segment_id == "P1S3"]
    assert (line.vessel_event.value, line.ingredient) == ("add", "नींबू")


# Words that are no ingredient


@pytest.mark.parametrize("sentence", ["दो बूँद तेल डालो", "दो बूंद तेल डालो", "do boond tel daalo"])
def test_a_drop_is_a_unit_and_never_grams(sentence):
    (reading,) = read_amounts(sentence.split())
    assert (reading.status, reading.low, reading.unit, reading.unit_kind) == (
        ReadingStatus.PARSED, 2, "drop", UnitKind.DROP)
    assert names(recipe(sentence)) == [sentence.split()[2]]


def test_boondi_is_a_food_and_not_a_drop():
    assert names(recipe("दो कटोरी बूंदी डालो")) == ["बूंदी"]


def test_a_drop_is_never_shown_as_a_fraction():
    (reading,) = read_amounts(["एक", "बूँद", "तेल"])
    assert scaled(reading, "एक बूँद", Fraction(1, 2)).less_than_one
    with pytest.raises(ValueError):
        ScaledAmount("एक बूँद", Fraction(1, 2), Fraction(1, 2), "drop")


@pytest.mark.parametrize("sentence", [
    "बस हल्के हाथ से धोना है", "इसको अच्छे से फेट लीजिए", "हल्के हाथ से मिला लो",
    "हाथ से तोड़ के डाल दीजिए",
])
def test_how_she_does_it_is_never_an_ingredient(sentence):
    parts = recipe("दाल डालो", sentence)
    assert names(parts) == ["दाल"]
    result = label_segments(parts[0].segments)  # placed, or listed as not understood: never lost
    assert "S3" in {entry["segment_id"] for entry in result["labels"] + result["unplaced"]}
