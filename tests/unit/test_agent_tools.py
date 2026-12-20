"""The agent's tools and their contracts. No model is asked, and no AWS."""

import json
import re
from pathlib import Path

import pytest
from agent_fakes import HING, HOW_LONG, JEERA, ONION, TITLE, asks, keys, toolbox
from andaaz import model_client
from andaaz.agent.tools import (
    CODE,
    LATER,
    NotBuiltYet,
    Toolbox,
    ToolRefused,
    offered_in,
    specs,
)
from andaaz.cook_memory import CookMemory
from andaaz.model_client import read_prompt, shape_problem
from andaaz.question_plan import read_plan
from jsonschema import Draft202012Validator
from test_kitchen_set import BIG, SMALL

ROOT = Path(__file__).resolve().parents[2]
TASK_LIST = {
    "get_open_issues", "get_segment", "get_kitchen_set", "get_dictionary", "group_vessels_in_recipe",
    "compare_to_kitchen_set", "ask_cook", "apply_answer", "run_checker", "publish",
    "find_frames", "measure_frame", "look_at_frame", "compare_frames", "match_replies"}
EXAMPLE = {"string": "P1S1", "number": 1, "integer": 1, "array": [], "boolean": True}


def example_arguments(spec):
    found = {}
    for name, shape in spec["parameters"]["properties"].items():
        kind = shape["type"][0] if isinstance(shape["type"], list) else shape["type"]
        found[name] = EXAMPLE[kind]
    return found


def use(box, tool, /, **arguments):
    return box.call(tool, arguments)


# The contracts

def test_every_tool_of_the_plan_has_a_contract_and_a_body():
    assert set(specs()) == TASK_LIST
    for name, spec in specs().items():
        Draft202012Validator.check_schema(spec["parameters"])
        assert spec["parameters"]["additionalProperties"] is False
        assert set(spec["parameters"]["required"]) == set(spec["parameters"]["properties"]), name
        assert spec["offered"] == LATER or callable(getattr(Toolbox, name))


def test_the_model_is_offered_only_what_it_needs():
    """Each call costs a request, and some it must never have: publish, her answers, the checker."""
    assert [spec["name"] for spec in offered_in("first_run")] == ["get_segment", "ask_cook"]
    assert [spec["name"] for spec in offered_in("reply_run")] == ["match_replies"]
    assert {"publish", "apply_answer", "run_checker"} <= {spec["name"] for spec in offered_in(CODE)}


def test_no_tool_waits_for_a_later_session_any_more():
    assert [name for name, spec in specs().items() if spec["offered"] == LATER] == []


# measure_frame (S14)

def palm_example() -> dict:
    page = (ROOT / "docs" / "palm-input.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)```", page, re.DOTALL).group(1))


def test_measure_frame_returns_the_palm_containers_record_as_it_is():
    asked = []
    box = toolbox()
    box.measurer = lambda frame: asked.append(frame) or {**palm_example(), "name": frame}
    record = use(box, "measure_frame", frame="F1T12000")
    assert asked == ["F1T12000"] and record == {**palm_example(), "name": "F1T12000"}
    assert "measure_frame" not in [spec["name"] for spec in (*offered_in("first_run"), *offered_in("reply_run"))]


@pytest.mark.parametrize("frame", ["P1S1", "F1", "F9T1000", "F1T-5"])
def test_measure_frame_refuses_a_frame_of_no_part_of_this_recipe(frame):
    box = toolbox()
    box.measurer = lambda frame: pytest.fail("never measured")
    with pytest.raises(ToolRefused, match="no such frame"):
        use(box, "measure_frame", frame=frame)


def test_measure_frame_without_the_palm_container_says_so():
    with pytest.raises(ToolRefused, match="not available"):
        use(toolbox(), "measure_frame", frame="F1T12000")


@pytest.mark.parametrize("sent, says", [
    ({**palm_example(), "palm_width_px": 120.0}, "did not come back as a frame record"),  # a conclusion
    (ValueError("the recording is no longer kept"), "no longer kept"),
])
def test_measure_frame_passes_on_nothing_that_is_not_a_frame_record(sent, says):
    def measurer(frame):
        if isinstance(sent, Exception):
            raise sent
        return sent

    box = toolbox()
    box.measurer = measurer
    with pytest.raises(ToolRefused, match=says):
        use(box, "measure_frame", frame="F1T12000")


@pytest.mark.parametrize("name, arguments", [
    ("ask_cook", {"questions": []}), ("get_segment", {"lines": "P1S1"}), ("publish", {"her_tap": "yes"}),
    ("get_segment", {"lines": ["P1S1"], "extra": 1}), ("no_such_tool", {}),
])
def test_arguments_that_do_not_fit_are_refused(name, arguments):
    with pytest.raises(ToolRefused):
        toolbox().call(name, arguments)


@pytest.mark.parametrize("name, tool", [("agent", "ask_cook"), ("agent_replies", "match_replies")])
def test_the_example_in_each_prompt_is_a_valid_call(name, tool):
    text = read_prompt(name)
    (example,) = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)]
    assert shape_problem(example, specs()[tool]["parameters"]) is None
    assert f"`{tool}`" in text


# Looking

def test_open_issues_are_the_checkers_questions():
    found = use(toolbox(), "get_open_issues")
    first = found["questions"][0]
    assert first["type"] == "sensitive_amount" and first["must_be_asked"] and first["line"] == "P1S4"
    assert first["choices"] == ["chhoti chutki (a few grains)", "poori chutki"]
    assert first["buttons"] == ["Small pinch (just a few grains)", "Full pinch"]
    assert [tip["type"] for tip in found["tips"]] == ["tip_how_long", "tip_how_much"]


def test_a_segment_comes_with_her_words_her_clip_and_its_neighbours():
    lines = use(toolbox(), "get_segment", lines=["P1S3"])["lines"]
    assert [line["line"] for line in lines] == ["P1S1", "P1S2", "P1S3", "P1S4", "P1S5"]
    assert lines[2]["her_words"] == ONION[2] and lines[2]["clip"]["part"] == 1
    for wrong in (["P9S9"], [], ["P1S1"] * 11):
        with pytest.raises(ToolRefused):
            use(toolbox(), "get_segment", lines=wrong)


def test_an_empty_kitchen_and_dictionary_are_empty_not_made_up():
    box = toolbox()
    assert use(box, "get_kitchen_set") == {"utensils": []}
    assert use(box, "get_dictionary") == {"words": []}


def test_her_utensils_come_with_the_state_of_their_size():
    box = toolbox(memory=CookMemory(kitchen=(BIG,), aliases={"safed wala": "namak"}))
    (utensil,) = use(box, "get_kitchen_set")["utensils"]
    assert utensil["her_names"] == ["badi katori", "dal wali katori"]
    assert utensil["size_state"] == "approximate" and utensil["size"] == "about 170 to 190 ml"
    assert use(box, "get_dictionary")["words"] == [{"her_word": "safed wala", "means": "namak"}]


def test_utensils_are_grouped_and_matched_by_her_words():
    box = toolbox("कुकर में दो कटोरी दाल डालो", "एक कटोरी चावल डालो", memory=CookMemory(kitchen=(BIG, SMALL)))
    (group,) = use(box, "group_vessels_in_recipe")["groups"]
    assert group["lines"] == [1001, 1002] and group["link"] == "ask" and not group["counts_for_grams"]
    assert use(box, "compare_to_kitchen_set", name="कटोरी", palm_ratio=None)["link"] == "ask"
    for made_up in (1.5, {"low": 1.5, "high": 1.5, "shape_doubt": 0.0, "usual_grip": True},
                    {"low": 1.4, "high": 1.6, "shape_doubt": 0.5, "usual_grip": True}):
        with pytest.raises(ToolRefused):  # a ratio is a range, with its doubts
            use(box, "compare_to_kitchen_set", name="कटोरी", palm_ratio=made_up)
    with pytest.raises(ToolRefused):
        use(box, "compare_to_kitchen_set", name="glass", palm_ratio=None)


# Asking

def test_ask_cook_takes_numbers_and_keeps_our_texts():
    box = toolbox()
    use(box, "ask_cook", **asks(1, 2, tips=[4], prefill={2: "P1S1"}))
    assert keys(box.plan) == [HING, JEERA] and box.plan.tips == (HOW_LONG,)
    assert box.plan.cards[1].prefill == "P1S1" and box.plan.chosen_by == "model"
    with pytest.raises(ToolRefused, match="already chosen"):
        use(box, "ask_cook", **asks(1))


@pytest.mark.parametrize("arguments, why", [
    (asks(1, 9), "no question 9"),
    (asks(1, 4), "no question 4"),  # 4 is a tip
    (asks(1, 2, tips=[3]), "no tip 3"),
    (asks(1, 1), "twice"),
    (asks(1, also={1: [2]}), "share a card"),
    (asks(1, 2, tips=[4, 4]), "twice"),
    (asks(1, prefill={1: "poori chutki"}), "may not be pre-filled"),  # never a pinch
    (asks(3, prefill={3: "Matar paneer"}), "may not be pre-filled"),  # never a title
    (asks(2, prefill={2: "P1S6"}), "not one of its choices"),
    (asks(2, prefill={2: "2 chammach"}), "not one of its choices"),
])
def test_a_plan_that_points_at_something_else_is_refused(arguments, why):
    box = toolbox()
    with pytest.raises(ToolRefused, match=why):
        use(box, "ask_cook", **arguments)
    assert box.plan is None


def test_questions_with_the_same_choices_may_share_one_card():
    box = toolbox("कढ़ाई में तेल गरम करो", "प्याज डालो", "अरे जीरा डालना भूल गई", "अरे राई डालना भूल गई")
    jeera, rai = [q for q in box.open_questions if q.kind == "forgot_where"]
    plan = read_plan(asks(jeera.question_number, also={jeera.question_number: [rai.question_number]}),
                     box.open_questions, box.open_tips)
    assert plan.cards[0].also == (rai.key,) and set(plan.asked) == {jeera.key, rai.key}


# Her answers, the checker and publishing

def test_a_tap_changes_the_draft_and_closes_the_question():
    box = toolbox()
    state = use(box, "apply_answer", question=JEERA, tapped="P1S1", typed=None, skipped=False)
    assert state["passed"] and JEERA not in [q.key for q in box.open_questions]
    step = next(step for step in box.draft.plan.steps if "P1S1" in step.segment_ids)
    assert step.moved_here == ("P1S6",)


@pytest.mark.parametrize("arguments", [
    {"question": JEERA, "tapped": "P1S99", "typed": None, "skipped": False},
    {"question": JEERA, "tapped": None, "typed": None, "skipped": False},
    {"question": JEERA, "tapped": "P1S1", "typed": "tel ke baad", "skipped": False},
    {"question": JEERA, "tapped": "P1S1", "typed": None, "skipped": True},
    {"question": JEERA, "tapped": None, "typed": "  ", "skipped": False},
    {"question": JEERA, "tapped": None, "typed": "x" * 301, "skipped": False},
    {"question": HING, "tapped": None, "typed": "aadhi chutki", "skipped": False},  # buttons only
    {"question": "sensitive_amount|P1S2|नमक", "tapped": "poori chutki", "typed": None, "skipped": False},
])
def test_an_answer_that_does_not_fit_changes_nothing(arguments):
    box = toolbox()
    before = box.draft
    with pytest.raises(ToolRefused):
        box.call("apply_answer", arguments)
    assert box.draft is before and box.now.answers == {}


def test_she_can_change_an_answer_she_gave():
    box = toolbox()
    for step in ("P1S1", "P1S2"):
        use(box, "apply_answer", question=JEERA, tapped=step, typed=None, skipped=False)
    moved = {step.segment_ids: step.moved_here for step in box.draft.plan.steps}
    assert moved[("P1S2",)] == ("P1S6",) and moved[("P1S1",)] == ()


def test_the_checker_says_what_still_waits_for_her():
    box = toolbox()
    assert use(box, "run_checker") == {"passed": True, "failed": [], "waiting_for_her": [1, 2]}
    use(box, "apply_answer", question=HING, tapped="poori chutki", typed=None, skipped=False)
    use(box, "apply_answer", question=JEERA, tapped=None, typed=None, skipped=True)
    assert use(box, "run_checker")["waiting_for_her"] == []
    assert JEERA in [q.key for q in box.draft.questions]  # skipped, so still unconfirmed


def test_publish_needs_her_tap_and_her_answers_and_says_so_when_saving_is_not_built():
    published = []
    box = toolbox()
    box.publisher = published.append
    assert not use(box, "publish", her_tap=False)["published"]
    assert not use(box, "publish", her_tap=True)["published"]
    use(box, "apply_answer", question=HING, tapped="poori chutki", typed=None, skipped=False)
    use(box, "apply_answer", question=JEERA, tapped="P1S1", typed=None, skipped=False)
    assert use(box, "publish", her_tap=True) == {"published": True, "why": []}
    assert published == [box.draft]
    box.publisher = None
    with pytest.raises(NotBuiltYet):
        use(box, "publish", her_tap=True)


def test_the_title_is_optional_and_hers():
    box = toolbox()
    use(box, "apply_answer", question=TITLE, tapped=None, typed="Nani ki pyaaz", skipped=False)
    assert box.draft.title == "Nani ki pyaaz"


# The settings

def test_the_agent_and_the_labeller_have_different_models_by_default(monkeypatch):
    for name in ("MODEL_NAME", "AGENT_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert model_client.for_agent().model == "openai/gpt-oss-120b"
    assert model_client.from_settings().model != model_client.for_agent().model
    monkeypatch.setenv("AGENT_MODEL", "some/other-model")
    assert model_client.for_agent().model == "some/other-model"
