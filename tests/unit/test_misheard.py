"""Misheard amounts (S08, approved 2026-12-18): the ten lines, and the lines never flagged."""

import pytest
from andaaz.checker import CheckSettings, check_part, check_recipe
from andaaz.contracts import ReadingStatus
from andaaz.lines import AMOUNT_UNCLEAR, amount_for_card, build_lines
from andaaz.numbers import read_amounts
from checker_helpers import labelled_recipe, part_of

MISHEARD = [
    ("देर कटोरी चावल डालो", "डेढ़"),
    ("35 कटोरी पानी डालो", "साढ़े तीन"),
    ("125 कटोरी चावल डालो", "सवा"),
    ("175 कटोरी चावल डालो", "पौने दो"),
    ("23 चम्मच घी डालो", "दो तीन"),
    ("कटोरी चावल डालो", None),
    ("दही कटोरी चावल डालो", "ढाई"),
    ("सेवा कटोरी पानी डालो", "सवा"),
    ("पुणे दो कटोरी चावल डालो", "पौने दो"),
    ("एक छुट्टी हींग डालो", "चुटकी"),
]
TIME_LINES = [
    "थोड़ी देर पकाओ", "कुछ देर चम्मच से चलाओ", "इतनी देर ढक दो", "देर तक चम्मच चलाते रहो",
    "देर से डालो",
]
REAL_AMOUNTS = ["पानी दो कटोरी डालो", "दही दो कटोरी डालो", "12 कटोरी आटा डालो", "कटोरी में निकालो"]


def suspects(sentence):
    return [r for r in read_amounts(sentence.split()) if r.status is ReadingStatus.SUSPECT]


@pytest.mark.parametrize("sentence, suggestion", MISHEARD)
def test_a_misheard_amount_is_one_blocking_question_with_her_clip(sentence, suggestion):
    parts = labelled_recipe("कुकर गरम करो", sentence)
    (question,) = [q for q in check_recipe(parts).questions if q.segment_id == "P1S2"]
    assert (question.rule, question.blocking) == ("misheard_amount", True)
    assert question.suggested_words == suggestion
    assert question.clip_start < question.clip_end


@pytest.mark.parametrize("sentence, suggestion", MISHEARD)
def test_a_misheard_amount_never_becomes_a_number(sentence, suggestion):
    (reading,) = suspects(sentence)
    assert (reading.low, reading.high) == (None, None)
    line = next(line for line in build_lines(labelled_recipe("कुकर गरम करो", sentence))
                if line.segment_id == "P1S2")
    assert amount_for_card(line) == AMOUNT_UNCLEAR


@pytest.mark.parametrize("sentence", [*TIME_LINES, *REAL_AMOUNTS])
def test_time_phrases_and_real_amounts_are_never_flagged(sentence):
    assert suspects(sentence) == []
    report = check_recipe(labelled_recipe("कुकर गरम करो", sentence))
    assert "misheard_amount" not in {issue.rule for issue in report.issues}


@pytest.mark.parametrize("sentence", [
    "चम्मच लगातार चलाओ", "चम्मच से हिलाओ", "इतनी कटोरी चावल डालो", "वही कटोरी चावल डालो",
    "पानी का ग्लास दूध डालो", "दही कटोरी में निकालो", "25 ग्राम मक्खन डालो", "200 ग्राम पनीर डालो",
    "एक छुट्टी", "19 चम्मच तेल डालो",
])
def test_tools_references_and_real_units_are_not_misheard(sentence):
    assert suspects(sentence) == []


@pytest.mark.parametrize("sentence, suggestion", [
    ("225 कटोरी पानी", "सवा दो"), ("275 कटोरी पानी", "पौने तीन"), ("34 चम्मच तेल", "तीन चार"),
    ("20 चम्मच तेल", None), ("40 कटोरी आटा", None), ("100 चम्मच तेल", None),
    ("पुणे तीन कटोरी पानी", "पौने तीन"), ("dahi katori chawal daalo", "ढाई"),
    ("pune do katori chawal", "पौने दो"),
])
def test_the_general_rules(sentence, suggestion):
    (reading,) = suspects(sentence)
    assert reading.suggested_words == suggestion


def test_one_amount_gets_one_reading():
    """ "Aadhi bhari katori" is already unclear; it is not also a lost number."""
    (reading,) = read_amounts(["aadhi", "bhari", "katori", "doodh"])
    assert reading.reason == "half_without_number"


def mix_up(sentence, confidence=0.2, fields=None, **settings):
    part = part_of((sentence, fields or {"type": "step"}), confidence=confidence)
    report = check_part(part, CheckSettings(**settings))
    return [(i.rule, i.level.value, i.blocking) for i in report.issues
            if i.rule == "low_confidence_mix_up"]


def test_a_low_confidence_mix_up_word_alone_is_only_a_note():
    assert mix_up("दही डालो") == [("low_confidence_mix_up", "note", False)]
    assert mix_up("दही डालो", confidence=0.9) == []


def test_a_low_confidence_mix_up_word_asks_on_a_correction_or_a_careful_line():
    asked = [("low_confidence_mix_up", "question", True)]
    assert mix_up("सॉरी दही", fields={"type": "correction"}) == asked
    assert mix_up("दही डालो", careful_segments=frozenset({"P1S1"})) == asked


@pytest.mark.parametrize("sentence", TIME_LINES)
def test_a_low_confidence_time_phrase_is_not_even_a_note(sentence):
    assert mix_up(sentence) == []
