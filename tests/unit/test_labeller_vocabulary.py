"""Regression cases for the labeller vocabulary review (tests/eval/vocabulary_cases.yaml).

NATIVE CHECK NEEDED: the Hindi comes from the yaml file, where each case is
marked hindi_checked: false until the user has read it.
"""

import sys
from pathlib import Path

import pytest
from andaaz.labeller_rules import label_segments
from andaaz.rules import labeller_words as words
from andaaz.text import match_key

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "tests" / "eval"))
import labeller_eval

CASES = labeller_eval.load_cases(ROOT / "tests" / "eval" / "vocabulary_cases.yaml")


def test_every_case_is_marked_for_the_users_check_and_names_its_change():
    assert len({case["id"] for case in CASES}) == len(CASES)
    for case in CASES:
        assert case["hindi_checked"] in (True, False)
        assert 1 <= case["change"] <= 18
        assert ("expected" in case) != ("unplaced" in case), case["id"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_vocabulary_case(case):
    if "unplaced" in case:
        answer = label_segments(labeller_eval.segments_for(case))
        scored = f"S{len(case.get('context', [])) + 1}"
        reasons = {entry["segment_id"]: entry["reason"] for entry in answer["unplaced"]}
        assert reasons.get(scored) == case["unplaced"]
        return
    result = labeller_eval.score_case(case, label_segments)
    assert result.invented == []
    assert result.outcome == "right", result.wrong_fields


@pytest.mark.parametrize("ingredient", [
    "masala", "masale", "pista", "malai", "matar", "belan", "मसाला", "मसाले", "पिस्ता", "बेलन",
    "मलाई", "गोभी", "कटहल", "kutta",
])
def test_ingredient_names_are_not_read_as_verbs(ingredient):
    """Short verb stems must not swallow ingredient names ("masal" would take "masala")."""
    answer = label_segments(labeller_eval.segments_for({"sentence": f"{ingredient} डालो"}))
    labels = answer["labels"]
    assert labels and labels[0]["vessel_event"] == "add", answer["unplaced"]
    if labels[0]["items"]:
        assert labels[0]["items"][0]["ingredient_words"] == [1]


def test_mixing_is_its_own_kind_and_never_an_add_stem():
    assert not words.MIX_STEMS & words.ADD_STEMS
    assert match_key("मिला") in words.MIX_STEMS
    assert not (words.GARNISH_STEMS | words.SERVE_STEMS) & words.OTHER_STEMS


def test_heat_levels_are_not_general_state_actions():
    """ "Kam/tez kar do" sets the heat only after gas, aanch or flame."""
    assert not words.HEAT_LEVELS & set(words.STATE_ACTIONS)
