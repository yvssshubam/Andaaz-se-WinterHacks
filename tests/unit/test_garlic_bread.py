"""Garlic bread (2026-12-20): the first real informal recording, 41 s, 13 segments.

She talks to herself in the "tu" form ("डाल", "अभी निकाल इसको", "मसल मसल") and puts several
actions in one breath. The saved Transcribe result runs through today's segmenter, rule labeller
and checker. No AWS. The files are not in git (her recording), so a fresh clone skips this.

Before the informal-speech rules the rules placed 1 line of 13. What is left is for the model
(LABELLER=rules_plus_model): several actions in one line, and the ingredient list she opens with.
"""

import pytest
from andaaz.checker import label_and_check
from andaaz.labeller_rules import label_segments
from andaaz.segmenter import segment_words
from andaaz.transcript import words_from_transcribe
from checker_helpers import TESTS, read_json

FOLDER = "fixtures/garlic_bread"
if not (TESTS / FOLDER / "part-01.transcribe.json").is_file():
    pytest.skip(f"tests/{FOLDER}/ is not in git and this copy has none", allow_module_level=True)


@pytest.fixture(scope="module")
def checked():
    words = words_from_transcribe(read_json(f"{FOLDER}/part-01.transcribe.json"))
    segments = tuple(segment_words(words))
    return segments, label_and_check(segments, lambda _: label_segments(segments))


def test_the_transcript_is_the_one_saved():
    saved = read_json(f"{FOLDER}/part-01.segments.json")
    assert (saved["word_count"], len(saved["segments"])) == (93, 13)


def test_the_rules_place_the_single_action_lines(checked):
    segments, part = checked
    assert len(segments) == 13
    placed = {label.segment_id: label for label in part.part.labels}
    assert sorted(placed, key=lambda s: int(s[1:])) == ["S6", "S7", "S8", "S12"]
    # "हाँ अभी निकाल इसको": take it out, nothing added
    assert placed["S6"].vessel_event.value == "none" and not placed["S6"].items
    # "ये दो अंडा फोड़ के": 2 eggs
    assert len(placed["S7"].items) == 1 and placed["S7"].items[0].amount_words


def test_nothing_placed_fails_the_checker_and_the_rest_waits_for_her_or_the_model(checked):
    _, part = checked
    left = {entry.segment_id for entry in part.not_understood}
    assert left == {f"P1S{n}" for n in (1, 2, 3, 4, 5, 9, 10, 11, 13)}
    # Held back only for having no label: no placed label failed a check
    assert {reason for entry in part.not_understood for reason in entry.reasons} == {"one_label_each"}
