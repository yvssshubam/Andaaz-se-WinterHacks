"""The recipe line builder: one line per item, her words kept, prep words carried."""

import dataclasses

import boto3
import pytest
from andaaz import labeller, linestate, store
from andaaz.checker import label_and_check
from andaaz.checker.lines import check_lines
from andaaz.checker.view import LabelledPart, RecipeView
from andaaz.contracts import Label, ReadingStatus, from_plain
from andaaz.lines import (
    AMOUNT_UNCLEAR,
    LINES_PER_PART,
    ReplacedLine,
    TooManyLines,
    amount_for_card,
    build_lines,
    lines_for_card,
)
from andaaz.text import match_key
from boto3.dynamodb.conditions import Key
from checker_helpers import full_label, part_of, parts_from, raw_labels, segment
from moto import mock_aws

REGION = "ap-southeast-2"
RECIPE = "b" * 32


def labelled(*sentences, part_number=1):
    """Sentences read by the rule labeller and the checker, as the check step does."""
    segments = [segment(text, number, part_number) for number, text in enumerate(sentences, 1)]
    checked = label_and_check(segments, lambda error: labeller.label_segments(segments, error))
    assert not checked.not_understood
    return checked.part


def failed_rules(part, lines):
    issues = check_lines(RecipeView([part]), lines)
    return {issue.rule for issue in issues}


# Prep words

def test_a_prep_word_is_carried_next_to_the_ingredient_not_inside_it():
    part = labelled("दो कटे टमाटर डालो")
    (line,) = build_lines([part])
    assert (line.ingredient, line.ingredient_words) == ("टमाटर", (3,))
    assert (line.prep, line.prep_words) == ("कटे", (2,))
    assert line.her_words == "दो कटे टमाटर डालो"
    assert failed_rules(part, [line]) == set()


def test_prep_words_with_hua_are_carried_whole():
    (line,) = build_lines([labelled("एक कटोरी कटा हुआ प्याज डालो")])
    assert (line.prep, line.prep_words) == ("कटा हुआ", (3, 4))
    assert line.ingredient == "प्याज"
    assert line.amount_text == "एक कटोरी"


def test_a_line_without_prep_words_has_none():
    (line,) = build_lines([labelled("दो टमाटर डालो")])
    assert (line.prep, line.prep_words) == (None, ())


def test_a_line_that_drops_her_prep_words_is_caught():
    part = labelled("दो कटे टमाटर डालो")
    (line,) = build_lines([part])
    dropped = dataclasses.replace(line, prep=None, prep_words=())
    assert "line_for_every_item" in failed_rules(part, [dropped])


def test_a_line_that_retypes_her_prep_words_is_caught():
    part = labelled("दो कटे टमाटर डालो")
    (line,) = build_lines([part])
    retyped = dataclasses.replace(line, prep="chopped")
    assert "her_words_unchanged" in failed_rules(part, [retyped])


def test_prep_words_that_point_outside_the_sentence_are_caught():
    part = labelled("दो कटे टमाटर डालो")
    (line,) = build_lines([part])
    outside = dataclasses.replace(line, prep="कटे", prep_words=(9,))
    assert "her_words_unchanged" in failed_rules(part, [outside])


def test_prep_words_that_were_not_labelled_are_caught():
    part = labelled("दो टमाटर डालो")
    (line,) = build_lines([part])
    invented = dataclasses.replace(line, prep="टमाटर", prep_words=(2,))
    assert "line_for_every_item" in failed_rules(part, [invented])


# Items, amounts and flags

def test_two_ingredients_in_one_segment_make_two_lines():
    part = part_of(("जीरा और हल्दी डालो", {
        "type": "step", "time_tag": "now", "vessel_event": "add", "action_words": [4],
        "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []},
                  {"ingredient_words": [3], "amount_words": [], "prep_words": []}],
    }))
    lines = build_lines([part])
    assert [line.ingredient for line in lines] == ["जीरा", "हल्दी"]
    assert [line.line_number for line in lines] == [1001, 1002]
    assert failed_rules(part, lines) == set()


def test_a_segment_with_no_items_makes_one_line_with_no_ingredient():
    part = part_of(("अब पकने दो", {"type": "step", "time_tag": "now", "action_words": [2, 3]}))
    (line,) = build_lines([part])
    assert (line.ingredient, line.amount, line.amount_text, line.prep) == (None, None, None, None)


def test_her_amount_words_and_the_parsed_amount_are_kept():
    (line,) = build_lines([labelled("पौने दो कटोरी चावल डालो")])
    assert line.amount_text == "पौने दो कटोरी"
    assert str(line.amount.low) == "7/4"


def test_a_misheard_amount_keeps_her_words_and_no_number():
    part = labelled("और 35 कटोरी चावल डालो")
    (line,) = build_lines([part])
    assert line.amount is None or line.amount.status is not ReadingStatus.PARSED
    assert line.her_words == "और 35 कटोरी चावल डालो"


def test_label_flags_are_copied_into_the_line():
    part = part_of(("नमक दो चम्मच", {
        "type": "ingredient_amount", "time_tag": "now", "vessel_event": "add",
        "items": [{"ingredient_words": [1], "amount_words": [2, 3], "prep_words": []}],
        "flags": ["verb_elided"],
    }))
    (line,) = build_lines([part])
    assert line.flags == ("verb_elided",)


def test_time_cue_and_vessel_fields_come_from_the_label():
    part = part_of(("जीरा इसमें डालो", {
        "type": "step", "time_tag": "now", "vessel_event": "add", "vessel": "A",
        "vessel_words": [2], "action_words": [3],
        "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}],
    }))
    (line,) = build_lines([part])
    assert (line.time_tag.value, line.vessel_event.value, line.vessel) == ("now", "add", "A")


def test_a_segment_the_checker_held_back_has_no_line():
    part = LabelledPart(1, part_of(("नमक डालो", None)).segments, ())
    assert build_lines([part]) == []


# Corrections

def correction_part(first_sentence):
    return part_of(
        (first_sentence, {
            "type": "ingredient_amount", "time_tag": "now", "vessel_event": "add",
            "items": [{"ingredient_words": [1], "amount_words": [2, 3], "prep_words": []}],
        }),
        ("नहीं नहीं तीन चम्मच", {
            "type": "correction", "linked_segment": "S1",
            "items": [{"ingredient_words": [], "amount_words": [3, 4], "prep_words": []}],
        }),
    )


def test_a_correction_takes_the_ingredient_from_the_line_it_corrects():
    part = correction_part("नमक दो चम्मच डालो")
    first, correction = build_lines([part])
    assert (correction.ingredient, correction.ingredient_words) == ("नमक", ())
    assert correction.amount_text == "तीन चम्मच"
    assert failed_rules(part, [first, correction]) == set()


def test_a_correction_names_no_ingredient_when_the_first_line_named_two():
    first = full_label("S1", {
        "type": "step", "time_tag": "now", "vessel_event": "add", "action_words": [4],
        "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []},
                  {"ingredient_words": [3], "amount_words": [], "prep_words": []}],
    })
    correction = full_label("S2", {
        "type": "correction", "linked_segment": "S1",
        "items": [{"ingredient_words": [], "amount_words": [3, 4], "prep_words": []}],
    })
    part = part_of(("जीरा और हल्दी डालो", None), ("नहीं नहीं तीन चम्मच", None))
    part = dataclasses.replace(part, labels=(from_plain(Label, first), from_plain(Label, correction)))
    *_, last = build_lines([part])
    assert last.ingredient is None


# A line she corrected never reaches the card

def test_the_corrected_salt_is_on_the_card_once_where_salt_was_said():
    part = labelled("कुकर गरम करो", "नमक दो चम्मच डालो", "सॉरी नहीं नहीं डेढ़ चम्मच", "दो टमाटर डालो")
    lines = build_lines([part])
    assert [line.replaced_by for line in lines] == [None, 1003, None, None]
    shown = lines_for_card(lines)
    assert [(line.ingredient, line.amount_text) for line in shown] == [
        (None, None), ("नमक", "डेढ़ चम्मच"), ("टमाटर", "दो")]
    assert lines[1].amount_text == "दो चम्मच"  # still in the "Her words" history
    with pytest.raises(ReplacedLine):
        amount_for_card(lines[1])


def test_a_late_correction_stands_at_the_first_mention():
    part = labelled("कुकर गरम करो", "दो कटोरी चावल डालो", "एक चम्मच हल्दी डालो", "सॉरी चावल तीन कटोरी")
    shown = [line for line in lines_for_card(build_lines([part])) if line.amount]
    assert [(line.ingredient, line.amount_text) for line in shown] == [
        ("चावल", "तीन कटोरी"), ("हल्दी", "एक चम्मच")]


def test_a_correction_in_the_next_part_replaces_the_line_once_the_parts_are_joined():
    first = labelled("कुकर गरम करो", "नमक दो चम्मच डालो")
    second = part_of(("नहीं नहीं डेढ़ चम्मच", {
        "type": "correction", "linked_segment": "P1S2",
        "items": [{"ingredient_words": [], "amount_words": [3, 4], "prep_words": []}],
    }), part_number=2)
    lines = build_lines([first, second])
    assert [line.replaced_by for line in lines] == [None, 2001, None]
    assert [line.amount_text for line in lines_for_card(lines) if line.amount] == ["डेढ़ चम्मच"]
    # Lines saved part by part, before the join, fail the whole-recipe check
    stale = [*build_lines([first]), lines[-1]]
    issues = check_lines(RecipeView([first, second]), stale)
    assert "replaced_line_is_marked" in {issue.rule for issue in issues}


def test_the_pulao_card_shows_the_final_salt_only():
    lines = build_lines(parts_from("labels_part01", raw_labels("labels_part01")))
    salt = [line.amount_text for line in lines_for_card(lines) if line.ingredient == "नमक"]
    assert [match_key(words) for words in salt] == [match_key("डेढ़ चम्मच")]


# Line numbers

def test_line_numbers_never_collide_between_parts():
    first = labelled("दो टमाटर डालो", part_number=1)
    second = labelled("दो टमाटर डालो", "नमक डालो", part_number=2)
    numbers = [line.line_number for line in build_lines([first, second])]
    assert numbers == [1001, 2001, 2002]
    assert len(set(numbers)) == len(numbers)


def test_line_numbers_sort_in_recipe_order_as_keys():
    keys = [store.line_sk(number) for number in (1001, 1002, 1010, 2001)]
    assert keys == sorted(keys)


def test_too_many_lines_in_one_part_raises_instead_of_overwriting():
    part = part_of(*[("नमक डालो", {
        "type": "step", "time_tag": "now", "vessel_event": "add", "action_words": [2],
        "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}],
    })] * LINES_PER_PART)
    with pytest.raises(TooManyLines):
        build_lines([part])


def test_a_part_number_past_nine_raises():
    with pytest.raises(TooManyLines):
        build_lines([labelled("दो टमाटर डालो", part_number=10)])


# Saving

@pytest.fixture
def table(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        yield boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName="t",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"},
                       {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                  {"AttributeName": "sk", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )


def saved(table, prefix="LINE#"):
    rows = table.query(
        KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE))
        & Key("sk").begins_with(prefix))
    return rows["Items"]


def test_lines_are_saved_with_every_field_and_exact_amounts(table):
    lines = build_lines([labelled("दो कटे टमाटर डालो", "पौने दो कटोरी चावल डालो")])
    assert linestate.save_lines(table, RECIPE, 1, lines) == 2
    first, second = saved(table)
    assert first["sk"] == "LINE#1001" and second["sk"] == "LINE#1002"
    assert (first["prep"], first["ingredient"]) == ("कटे", "टमाटर")
    assert first["prep_words"] == [2]
    assert first["her_words"] == "दो कटे टमाटर डालो"
    assert second["amount"]["low"] == "7/4"
    assert second["part_number"] == 1
    assert isinstance(first["start"], type(first["end"]))


def test_saving_again_removes_lines_an_earlier_run_left_behind(table):
    long = build_lines([labelled("दो टमाटर डालो", "नमक डालो")])
    short = build_lines([labelled("दो टमाटर डालो")])
    linestate.save_lines(table, RECIPE, 1, long)
    linestate.save_lines(table, RECIPE, 1, short)
    assert [row["sk"] for row in saved(table)] == ["LINE#1001"]


def test_saving_one_part_leaves_another_part_alone(table):
    one = build_lines([labelled("दो टमाटर डालो", part_number=1)])
    two = build_lines([labelled("नमक डालो", part_number=2)])
    linestate.save_lines(table, RECIPE, 1, one)
    linestate.save_lines(table, RECIPE, 2, two)
    linestate.save_lines(table, RECIPE, 1, [])
    assert [row["sk"] for row in saved(table)] == ["LINE#2001"]


def test_a_line_from_another_part_is_refused(table):
    (line,) = build_lines([labelled("दो टमाटर डालो", part_number=2)])
    with pytest.raises(ValueError):
        linestate.save_lines(table, RECIPE, 1, [line])



def test_a_suspected_misheard_amount_shows_amount_unclear_on_the_card():
    lines = build_lines(parts_from("labels_part01", raw_labels("labels_part01")))
    water = next(line for line in lines if line.segment_id == "P1S13")
    assert water.amount_text == "35 कटोरी"  # her words stay stored
    assert water.amount.low is None  # the misheard number is never a value
    assert amount_for_card(water) == AMOUNT_UNCLEAR
    rice = next(line for line in lines if line.segment_id == "P1S12")
    assert amount_for_card(rice) == "पौने दो कटोरी"
