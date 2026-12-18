"""The labeller eval set and its scoring (S05). No AWS: the Bedrock run is a script."""

import importlib.util
import sys
from pathlib import Path

import pytest
from andaaz.contracts import Label
from andaaz.labeller_rules import label_segments

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "tests" / "eval"))
import labeller_eval

CASES = labeller_eval.load_cases()
LABEL_FIELDS = set(Label.__dataclass_fields__) - {"segment_id"}
EMPTY = {
    "type": "step", "cue_sense": "none", "time_tag": "none", "time_tag_words": [],
    "vessel_event": "none", "vessel": None, "vessel_words": [], "linked_segment": None,
    "cue_words": [], "texture_family": "none", "action_words": [], "items": [],
    "unsure": False, "flags": [],
}


def test_the_set_has_25_to_30_cases_with_the_required_spread():
    assert 25 <= len(CASES) <= 30
    assert len({case["id"] for case in CASES}) == len(CASES)
    groups = {}
    for case in CASES:
        groups.setdefault(case["id"].split("_")[0], []).append(case)
    for phrasings in ("forgot", "now", "later"):
        assert 5 <= len(groups[phrasings]) <= 6, phrasings
    for kind in ("amount", "pinch", "correction", "cue", "texture", "meanwhile", "two"):
        assert groups.get(kind), kind
    assert any("ऐसा" in case["sentence"] for case in CASES)


def test_every_hindi_line_is_marked_for_the_users_check():
    assert all(case["hindi_checked"] in (True, False) for case in CASES)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_expected_labels_name_real_fields_and_pass_the_checker(case):
    """An answer that is exactly the expected label is scored right and invents nothing."""
    assert set(case["expected"]) <= LABEL_FIELDS

    def perfect(segments):
        return {"labels": [{"segment_id": f"S{len(segments)}", **EMPTY, **case["expected"]}]}

    result = labeller_eval.score_case(case, perfect)
    assert result.outcome == "right" and result.invented == []


def test_the_rule_based_labeller_on_the_eval_set():
    """Zero invented values and zero wrong labels. What it cannot read, it leaves unplaced:
    the meaning-only "forgot" phrasings, and verbs that are not in its tables."""
    summary = labeller_eval.score(label_segments, CASES)
    assert summary.invented_values == 0, summary.report()
    assert summary.count("wrong") == 0, summary.report()
    assert summary.count("right") >= 26, summary.report()
    abstained = {r.case_id for r in summary.results if r.outcome == "abstained"}
    assert abstained <= {"forgot_reh_gaya", "forgot_skip_ho_gaya", "forgot_dhyan_nahi_raha",
                         "later_serve_karte_samay"}


def test_an_invented_amount_is_counted():
    case = next(case for case in CASES if case["id"] == "now_ab_isme")

    def inventing(segments):
        label = {"segment_id": "S1", **EMPTY, "type": "ingredient_amount",
                 "items": [{"ingredient_words": [3], "amount_words": [1], "prep_words": []}]}
        return {"labels": [label]}

    result = labeller_eval.score_case(case, inventing)
    assert result.outcome == "wrong" and result.invented


def test_a_missing_answer_is_abstained_not_right():
    result = labeller_eval.score_case(CASES[0], lambda segments: {"labels": []})
    assert result.outcome == "abstained"


def load_script():
    path = ROOT / "scripts" / "run_labeller_eval.py"
    spec = importlib.util.spec_from_file_location("run_labeller_eval", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_bedrock_runner_uses_the_prompt_format_and_sydney_in_region():
    script = load_script()
    segments = labeller_eval.segments_for({"sentence": "कुकर में 2 चम्मच घी डालो"})
    assert script.segments_text(segments) == "S1 | 1:कुकर 2:में 3:2 4:चम्मच 5:घी 6:डालो"
    assert script.REGION == "ap-southeast-2" and script.MODEL_ID == "amazon.nova-micro-v1:0"
    assert script.MAX_OUTPUT_TOKENS > 0
    assert 0 < script.estimated_dollars(len(CASES)) < 0.05
