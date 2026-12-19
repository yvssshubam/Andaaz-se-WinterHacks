"""Amounts that are read but doubted, and amounts she takes back (live run 1, 2026-12-19)."""

from fractions import Fraction

import pytest
from andaaz.amount_answers import AMOUNT_UNCLEAR, NOT_THIS
from andaaz.checker import CheckSettings, check_recipe
from andaaz.contracts import ReadingStatus, SegmentType
from andaaz.corrections import versions
from andaaz.doubted import DIGIT_ONE, TAKEN_BACK, TOO_MUCH_SPICE
from andaaz.labeller_rules import label_segments
from andaaz.lines import amount_for_card, amount_to_scale, build_lines, lines_for_card
from andaaz.numbers import read_amounts
from andaaz.rules.spice_words import is_spice_or_salt
from andaaz.text import match_key
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe, part_of


def recipe(*sentences):
    return labelled_recipe("कुकर गरम करो", *sentences)


def questions(parts, settings=None):
    about_amounts = {"misheard_amount", "unclear_amount", "low_confidence_amount",
                     "correction_target"}
    return [q for q in check_recipe(parts, settings=settings).questions_by_priority
            if q.rule in about_amounts]


def line_at(parts, segment_id, settings=None):
    (line,) = [line for line in build_lines(parts, settings) if line.segment_id == segment_id]
    return line


# More than four spoons of a spice or of salt


@pytest.mark.parametrize("sentence", [
    "12 चम्मच जीरा डालो", "5 चम्मच नमक डालो", "नमक छह चम्मच डालो", "चार पाँच चम्मच हल्दी डालो",
    "6 छोटे चम्मच लाल मिर्च पाउडर डालो", "12 chammach jeera daalo", "8 चम्मच गरम मसाला डालो",
    "साढ़े चार चम्मच धनिया पाउडर डालो", "5 चम्मच काली मिर्च डालो",
])
def test_too_many_spoons_of_a_spice_is_a_safety_question_and_holds_no_value(sentence):
    parts = recipe(sentence)
    (question,) = questions(parts)
    assert (question.rule, question.blocking, question.priority) == ("misheard_amount", True, 1)
    assert question.suggested_words is None  # no value of ours is ever put in her mouth
    line = line_at(parts, "P1S2")
    assert (line.amount.status, line.amount.reason) == (ReadingStatus.SUSPECT, TOO_MUCH_SPICE)
    assert (line.amount.low, line.amount.high) == (None, None)
    assert amount_for_card(line) == AMOUNT_UNCLEAR


@pytest.mark.parametrize("sentence", [
    "4 चम्मच जीरा डालो", "चार चम्मच नमक डालो", "तीन चार चम्मच धनिया पाउडर डालो",
    "12 चम्मच तेल डालो", "8 चम्मच घी डालो", "10 चम्मच सरसों का तेल डालो", "6 चम्मच चीनी डालो",
    "6 चम्मच दही डालो", "5 हरी मिर्च डालो", "200 ग्राम नमक डालो", "6 चम्मच अदरक लहसुन पेस्ट डालो",
    "5 कटोरी चावल डालो", "8 चम्मच शिमला मिर्च डालो",
])
def test_four_spoons_or_anything_but_a_spice_is_left_alone(sentence):
    parts = recipe(sentence)
    assert questions(parts) == []
    assert line_at(parts, "P1S2").amount.status is ReadingStatus.PARSED


def test_a_correction_that_names_no_spice_takes_it_from_the_line_it_corrects():
    parts = recipe("जीरा दो चम्मच डालो", "सॉरी 12 चम्मच")
    line = line_at(parts, "P1S3")
    assert line.type is SegmentType.CORRECTION and line.amount.reason == TOO_MUCH_SPICE
    oil = recipe("तेल दो चम्मच डालो", "सॉरी 12 चम्मच")
    assert line_at(oil, "P1S3").amount.low == 12


def test_the_limit_never_changes_what_the_parser_reads():
    (reading,) = read_amounts(["12", "चम्मच", "जीरा", "डालो"])
    assert reading.low == 12


@pytest.mark.parametrize("name, is_one", [
    ("जीरा", True), ("भुना जीरा पाउडर", True), ("काला नमक", True), ("दही", False), ("घी", False),
    ("सरसों का तेल", False), ("शिमला मिर्च", False), ("हरा धनिया", False), ("बेकिंग सोडा", False),
])
def test_what_counts_as_a_spice_or_salt(name, is_one):
    assert is_spice_or_salt(frozenset(match_key(word) for word in name.split())) is is_one


# The digit 1 before her own units


@pytest.mark.parametrize("sentence", [
    "1 कटोरी प्याज डालो", "1 चम्मच गुड़ डालो", "1चम्मच तेल डालो", "1 cup doodh daalo",
    "1 बड़ा चम्मच तेल डालो",
])
def test_the_digit_one_before_her_unit_is_asked_about(sentence):
    parts = recipe(sentence)
    (question,) = questions(parts)
    assert (question.rule, question.blocking) == ("misheard_amount", True)
    assert line_at(parts, "P1S2").amount.reason == DIGIT_ONE


@pytest.mark.parametrize("sentence", [
    "एक कटोरी प्याज डालो", "ek chammach gud daalo", "1/2 चम्मच राई डालो", "1.5 कटोरी चावल डालो",
    "1 1/2 कटोरी चावल डालो", "1-2 चम्मच तेल डालो", "2 चम्मच घी डालो", "1 टमाटर डालो",
    "1 किलो आलू डालो", "10 चम्मच तेल डालो",
])
def test_other_ways_to_say_one_and_other_numbers_are_not(sentence):
    assert questions(recipe(sentence)) == []


def test_the_digit_one_is_asked_about_also_in_a_line_nobody_placed():
    parts = recipe("फिर 1 कटोरी बारीक कटा प्याज")
    assert "P1S2" not in RecipeView(parts).trusted
    assert [q.segment_id for q in questions(parts)] == ["P1S2"]


def test_the_digit_one_in_a_size_is_not_an_amount_she_put_in():
    assert questions(recipe("1 कटोरी 200 ml की होती है")) == []


@pytest.mark.parametrize("answer, expected", [
    ("पाव चम्मच", Fraction(1, 4)), ("1 चम्मच", Fraction(1)), ("एक चम्मच", Fraction(1)),
])
def test_only_her_answer_brings_a_value_back(answer, expected):
    parts = recipe("1 चम्मच गुड़ डालो")
    (question,) = questions(parts)
    settings = CheckSettings(amount_answers={question.answer_to: answer})
    assert questions(parts, settings) == []
    line = line_at(parts, "P1S2", settings)
    assert (amount_for_card(line), amount_to_scale(line).low) == (answer, expected)


def test_saying_it_was_another_amount_keeps_the_question_open():
    parts = recipe("12 चम्मच जीरा डालो")
    (question,) = questions(parts)
    settings = CheckSettings(amount_answers={question.answer_to: NOT_THIS})
    assert len(questions(parts, settings)) == 1
    assert amount_for_card(line_at(parts, "P1S2", settings)) == AMOUNT_UNCLEAR


# "Ek 1 chammach": one word of it was lost


@pytest.mark.parametrize("sentence", ["एक 1 चम्मच तेल गरम करो", "1 एक कटोरी पानी डालो"])
def test_one_written_both_ways_is_an_unclear_amount(sentence):
    parts = recipe(sentence)
    (question,) = questions(parts)
    assert question.rule == "unclear_amount"
    assert all(line.amount is None or line.amount.low is None for line in build_lines(parts))


@pytest.mark.parametrize("sentence", ["एक एक करके डालो", "ek ek karke daalo", "1 1 करके डालो"])
def test_one_by_one_is_still_grammar(sentence):
    assert [r.reason for r in read_amounts(sentence.split())] == ["one_by_one"]


# "2.5 nahi": an amount she takes back


def card(parts):
    return [(line.ingredient, amount_for_card(line)) for line in lines_for_card(build_lines(parts))
            if line.amount or line.ingredient]


@pytest.mark.parametrize("sentences", [
    ("ढाई कटोरी पानी डालो", "नहीं नहीं ढाई नहीं", "तीन कटोरी पानी डालो"),
    ("2.5 कटोरी पानी डालो", "नहीं नहीं 2.5 नहीं", "तीन कटोरी"),
    ("ढाई कटोरी पानी डालो", "सॉरी ढाई कटोरी नहीं", "तीन कटोरी पानी डालो"),
    ("ढाई कटोरी पानी डालो", "नहीं नहीं ढाई नहीं तीन कटोरी"),
])
def test_the_amount_after_the_one_she_took_back_replaces_it(sentences):
    parts = recipe(*sentences)
    assert card(parts) == [("पानी", "तीन कटोरी")]
    assert questions(parts) == []
    assert versions(RecipeView(parts)).doubtful == set()


def test_she_is_never_asked_to_confirm_an_amount_she_took_back():
    """In the live run a "yes, I said 2.5" would have put it into the recipe."""
    parts = recipe("भीगी हुई दाल को कुकर में डालिए अब इसमें 2.5 कटोरी पानी डालिए",
                   "नहीं नहीं 2.5 नहीं", "3 कटोरी पानी डालिए")
    assert [q for q in questions(parts) if q.segment_id == "P1S3"] == []
    assert card(parts) == [("पानी", "3 कटोरी")]


def test_taking_an_amount_back_without_a_new_one_blocks_until_she_answers():
    parts = recipe("ढाई कटोरी पानी डालो", "नहीं नहीं ढाई नहीं", "दाल डालो")
    (question,) = questions(parts)
    assert (question.rule, question.segment_id, question.blocking) == (
        "correction_target", "P1S3", True)
    assert versions(RecipeView(parts)).doubtful == {("P1S2", 0)}


def test_a_new_amount_of_something_else_does_not_replace_it():
    parts = recipe("ढाई कटोरी पानी डालो", "नहीं नहीं ढाई नहीं", "तीन कटोरी दूध डालो")
    assert ("दूध", "तीन कटोरी") in card(parts)
    assert [(q.rule, q.blocking) for q in questions(parts)] == [("correction_target", True)]


def test_taking_back_a_number_that_was_never_placed_puts_no_other_line_in_doubt():
    parts = recipe("एक कटोरी दाल डालो", "नहीं नहीं 2.5 नहीं", "3 कटोरी पानी डालो")
    assert card(parts) == [("दाल", "एक कटोरी"), ("पानी", "3 कटोरी")]
    assert versions(RecipeView(parts)).doubtful == set()


def test_a_label_that_points_at_an_amount_she_took_back_fails():
    """The same rule holds for a labeller that is not this one."""
    part = part_of(("कुकर में 2.5 कटोरी पानी डालो", {
        "type": "ingredient_amount", "time_tag": "now", "vessel_event": "add",
        "action_words": [6], "items": [{"ingredient_words": [5], "amount_words": [3, 4],
                                        "prep_words": []}]}),
        ("नहीं नहीं 2.5 नहीं", {"type": "correction", "linked_segment": "S1", "items": [
            {"ingredient_words": [], "amount_words": [3], "prep_words": []}]}))
    failed = {(issue.rule, issue.segment_id) for issue in check_recipe([part]).failures}
    assert ("amount_from_parser", "P1S2") in failed


@pytest.mark.parametrize("sentence, taken_back", [
    ("ढाई नहीं", True), ("ढाई कटोरी नहीं तीन कटोरी", True), ("do chammach nahi dedh chammach", True),
    ("दो चम्मच नहीं नहीं डेढ़ चम्मच", False), ("दो चम्मच नहीं तो तीन चम्मच", False),
    ("दो चम्मच नमक", False), ("2 मिनट नहीं", False),
])
def test_when_an_amount_counts_as_taken_back(sentence, taken_back):
    readings = RecipeView([part_of((sentence, None))]).readings("P1S1")
    assert (readings[0].reason == TAKEN_BACK) is taken_back


def test_the_labeller_leaves_the_line_that_only_takes_back_unplaced():
    parts = recipe("ढाई कटोरी पानी डालो", "नहीं नहीं ढाई नहीं", "तीन कटोरी पानी डालो")
    (unplaced,) = label_segments(parts[0].segments)["unplaced"]
    assert (unplaced["segment_id"], unplaced["reason"]) == ("S3", "took_back_an_amount")
