"""Static checks on the part state machine definition and template (no AWS calls)."""

import json
import re
from pathlib import Path

import pytest
from andaaz import join, labeller_model, review_store, translate
from andaaz.agent import run as agent_run
from andaaz.second_opinion import ModelOpinion
from functions.agent import app as agent_app

ROOT = Path(__file__).parent.parent.parent
MACHINE = json.loads((ROOT / "backend/statemachines/part.asl.json").read_text(encoding="utf-8"))
FINISH = json.loads((ROOT / "backend/statemachines/finish.asl.json").read_text(encoding="utf-8"))
TEMPLATE = (ROOT / "template.yaml").read_text(encoding="utf-8")
OUTER = MACHINE["States"]
PROCESSOR = OUTER["ProcessPieces"]["ItemProcessor"]
INNER = PROCESSOR["States"]
# Step Functions needs every state name unique across the WHOLE definition, Map insides included
# (an earlier version had MarkPartFailed twice and was refused on deploy with DUPLICATE_STATE_NAME).
STATES = {**OUTER, **INNER}


def targets(state):
    found = [state["Next"]] if "Next" in state else []
    found += [choice["Next"] for choice in state.get("Choices", [])]
    found += [state["Default"]] if "Default" in state else []
    found += [catch["Next"] for catch in state.get("Catch", [])]
    return found


def test_every_jump_lands_on_a_real_state_of_its_own_machine():
    assert MACHINE["StartAt"] in OUTER and PROCESSOR["StartAt"] in INNER
    for states in (OUTER, INNER):
        for name, state in states.items():
            for target in targets(state):
                assert target in states, f"{name} jumps to missing {target}"


def test_every_state_can_reach_an_end():
    for states in (OUTER, INNER):
        ends = {name for name, state in states.items() if state["Type"] in {"Succeed", "Fail"} or state.get("End")}
        reaches = set(ends)
        changed = True
        while changed:
            changed = False
            for name, state in states.items():
                if name not in reaches and any(t in reaches for t in targets(state)):
                    reaches.add(name)
                    changed = True
        assert reaches == set(states)


def test_retries_stop_after_two_and_every_work_state_has_a_failure_path():
    for states in (OUTER, INNER):
        for name, state in states.items():
            for retry in state.get("Retry", []):
                assert retry["MaxAttempts"] <= 2, name
            if state["Type"] == "Task" and name not in {"Begin", "MarkPartFailed", "MarkPieceFailed",
                                                        "StartFinish"}:
                assert state["Retry"] and state["Catch"], name
                expected = "MarkPieceFailed" if states is INNER else "MarkPartFailed"
                if name == "Clips":
                    expected = "Check"  # pictures never stop a piece
                assert state["Catch"][0]["Next"] == expected, name
                assert "TimeoutSeconds" in state, name


def test_the_pieces_run_in_a_map_after_the_audio_step_with_a_failure_path():
    assert OUTER["PrepareAudio"]["Next"] == "ProcessPieces"
    pieces = OUTER["ProcessPieces"]
    assert pieces["Type"] == "Map" and pieces["ItemsPath"] == "$.audio.pieces"
    assert pieces["Catch"][0]["Next"] == "PartFailed"
    assert PROCESSOR["StartAt"] == "StartTranscribe"
    assert 1 <= pieces["MaxConcurrency"] <= 5  # the account allows 10 parallel Lambdas (P3)


def test_a_failed_piece_never_stops_the_other_pieces():
    # A Fail state inside a Map ends the whole Map, and the pieces still running stay
    # "transcribing" for ever. The piece is marked failed in DynamoDB instead, and ends.
    assert [name for name, state in INNER.items() if state["Type"] == "Fail"] == []
    marks = INNER["MarkPieceFailed"]
    assert INNER[marks["Next"]]["Type"] == "Succeed"
    assert INNER[marks["Catch"][0]["Next"]]["Type"] == "Succeed"
    assert marks["Retry"][0]["ErrorEquals"] == ["States.ALL"]  # the mark is the only trace of the failure


def test_every_part_run_ends_by_asking_whether_the_recipe_can_be_made():
    """Also when a piece failed: she may have gone on without it already."""
    assert OUTER["ProcessPieces"]["Next"] == "StartFinish" and "End" not in OUTER["ProcessPieces"]
    ask = OUTER["StartFinish"]
    assert ask["Retry"][0]["MaxAttempts"] == 2 and "TimeoutSeconds" in ask
    # Not being able to start the recipe does not make the part itself fail
    assert OUTER[ask["Catch"][0]["Next"]]["Type"] == "Succeed" and OUTER[ask["Next"]]["Type"] == "Succeed"
    assert ask["Parameters"]["recipe_id.$"] == "$.audio.pieces[0].part.recipe_id"


def test_a_part_tried_again_skips_begin_and_the_audio_step():
    again = OUTER[MACHINE["StartAt"]]
    assert again["Type"] == "Choice" and again["Default"] == "Begin"
    (choice,) = again["Choices"]
    assert choice == {"Variable": "$.retry", "IsPresent": True, "Next": "ProcessPieces"}


def test_transcribe_is_polled_every_twenty_seconds():
    assert STATES["WaitForTranscribe"]["Seconds"] == 20
    assert STATES["IsTranscribeDone"]["Default"] == "WaitForTranscribe"


def test_the_clips_step_sits_between_the_labeller_and_the_checker_so_pictures_exist_before_finish():
    assert STATES["Segment"]["Next"] == "Label" and STATES["Label"]["Next"] == "Clips"
    assert STATES["Clips"]["Next"] == "Check" and STATES["Check"]["Next"] == "PieceDone"
    assert "LabelStub" not in STATES and "ClipsNotBuiltYet" not in STATES


def test_the_label_and_check_functions_use_one_labeller_setting():
    for function in ("LabelFunction:", "CheckFunction:"):
        body = TEMPLATE.split(function)[1].split("Policies:")[0]
        assert "LABELLER: !Ref Labeller" in body
    parameter = TEMPLATE.split("  Labeller:")[1].split("  Joiner:")[0]
    assert "Default: rules" in parameter and "[rules, rules_plus_model, stub, bedrock]" in parameter


def test_substitutions_in_the_machine_are_all_supplied_by_the_template():
    for machine, resource in ((MACHINE, "PartStateMachine"), (FINISH, "FinishStateMachine")):
        block = TEMPLATE.split(f"  {resource}:\n    Type:")[1]
        used = set(re.findall(r"\$\{(\w+)\}", json.dumps(machine)))
        supplied = set(re.findall(r"^        (\w+): ", block.split("DefinitionSubstitutions:")[1].split("Policies:")[0], re.MULTILINE))
        assert used == supplied, resource
        for function in supplied - {"TableName"}:
            assert f"FunctionName: !Ref {function.removesuffix('Arn')}" in block.split("  MonthlyBudget:")[0]


def test_the_rule_listens_to_raw_uploads_only():
    rule = TEMPLATE.split("RawPartUploaded:")[1]
    assert "prefix: raw/" in rule and "Object Created" in rule and "MaximumRetryAttempts: 2" in rule


def test_no_cross_region_or_hourly_services_in_the_template():
    for forbidden in ("apac.", "us-east-1", "AWS::EC2", "AWS::RDS", "NatGateway", "VpcConfig"):
        assert forbidden not in TEMPLATE


def test_word_list_uses_the_precomposed_nukta_letter_transcribe_accepts():
    words = TEMPLATE.split("HindiWords:")[1].split("FfmpegLayer:")[0]
    assert "u093c" not in words.lower()
    assert words.lower().count("u095d") == 2


BOTH = pytest.mark.parametrize("machine", [MACHINE, FINISH], ids=["part", "finish"])


# ---- rules Step Functions checks on deploy, over the whole definition ----

def walk(states, path=""):
    """Every (name, state, scope) in the definition, however deeply Map and Parallel states nest."""
    for name, state in states.items():
        yield name, state, path
        for key in ("ItemProcessor", "Iterator"):
            if key in state:
                yield from walk(state[key]["States"], f"{path}/{name}")
        for branch in state.get("Branches", []):
            yield from walk(branch["States"], f"{path}/{name}")


def scopes(states, start):
    """Each list of states that must stand on its own: (StartAt, States)."""
    yield start, states
    for state in states.values():
        for key in ("ItemProcessor", "Iterator"):
            if key in state:
                yield from scopes(state[key]["States"], state[key]["StartAt"])
        for branch in state.get("Branches", []):
            yield from scopes(branch["States"], branch["StartAt"])


@BOTH
def test_no_state_name_is_used_twice_anywhere_in_the_definition(machine):
    names = [name for name, _, _ in walk(machine["States"])]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert duplicates == [], f"duplicate state names: {duplicates}"


def test_the_duplicate_check_really_sees_into_a_map_and_a_parallel_state():
    nested = {
        "A": {"Type": "Map", "ItemProcessor": {"StartAt": "X", "States": {"X": {"Type": "Succeed"}}}, "End": True},
        "B": {"Type": "Parallel", "Branches": [{"StartAt": "X", "States": {"X": {"Type": "Succeed"}}}], "End": True},
    }
    names = [name for name, _, _ in walk(nested)]
    assert names.count("X") == 2


@BOTH
def test_state_names_are_short_enough(machine):
    assert all(len(name) <= 80 for name, _, _ in walk(machine["States"]))


@BOTH
def test_every_state_is_reachable_from_its_own_start(machine):
    for start, states in scopes(machine["States"], machine["StartAt"]):
        seen, todo = set(), [start]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            todo += targets(states[name])
        assert seen == set(states), f"unreachable: {sorted(set(states) - seen)}"


@BOTH
def test_every_state_either_moves_on_or_ends_and_has_a_known_type(machine):
    known = {"Task", "Choice", "Wait", "Succeed", "Fail", "Pass", "Map", "Parallel"}
    for name, state, _ in walk(machine["States"]):
        assert state["Type"] in known, name
        if state["Type"] in {"Task", "Wait", "Pass", "Map", "Parallel"}:
            assert ("Next" in state) != bool(state.get("End")), f"{name} needs exactly one of Next and End"
        if state["Type"] == "Choice":
            assert "Default" in state and "Next" not in state, name
        if state["Type"] == "Fail":
            assert state.get("Error") and state.get("Cause"), name


@BOTH
def test_a_map_state_has_what_a_map_needs(machine):
    for name, state, _ in walk(machine["States"]):
        if state["Type"] == "Map":
            processor = state["ItemProcessor"]
            assert processor["StartAt"] in processor["States"] and "ItemsPath" in state, name
            assert processor["ProcessorConfig"]["Mode"] == "INLINE", name


@BOTH
def test_no_jump_leaves_its_own_machine_or_map(machine):
    # A Next or Catch may only name a state in the same list. Names are unique, so a jump to a
    # state of another list would also be a jump to a state that does not exist in this one.
    for _, states in scopes(machine["States"], machine["StartAt"]):
        for name, state in states.items():
            for target in targets(state):
                assert target in states, f"{name} -> {target}"


# ---- the finish machine (S10) ----

def test_the_finish_run_joins_builds_and_hands_over_for_review():
    states, name, path = FINISH["States"], FINISH["StartAt"], []
    while name:
        path.append(name)
        name = states[name].get("Next")
    assert path == ["Join", "Palm", "Build", "Agent", "Translate", "Loops", "ReadyForReview", "FinishDone"]


def test_the_recipe_never_waits_for_her_hand_or_fails_with_it():
    """S14: without palm readings Build makes the recipe as before. The readings come from the joined
    parts, so they exist before Build."""
    step = FINISH["States"]["Palm"]
    assert step["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.palm", "Next": "Build"}]
    assert step["Next"] == "Build" and "Retry" not in step
    assert step["Parameters"] == {"recipe_id.$": "$.recipe_id", "attempt.$": "$.attempt",
                                  "joined_key.$": "$.joined.joined_key"}
    assert FINISH["States"]["Build"]["Parameters"]["joined_key.$"] == "$.joined.joined_key"  # not under $.palm


def test_the_palm_container_holds_mediapipe_0_10_21_and_nothing_from_this_laptop():
    function = TEMPLATE.split("  PalmFunction:\n")[1].split("\n  LoopsLogGroup:")[0]
    assert "PackageType: Image" in function and "Dockerfile: backend/functions/palm/Dockerfile" in function
    assert "Layers" not in function and "ssm:" not in function  # it never asks a model
    requirements = (ROOT / "backend/functions/palm/requirements.txt").read_text(encoding="utf-8")
    assert "mediapipe==0.10.21\n" in requirements and "numpy==1." in requirements
    rules = [line for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
             if line and not line.startswith("#")]
    assert rules[0] == "*"  # everything is left out first; only what the Dockerfile copies comes back
    assert not any(line.startswith(("!local", "!.venv", "!samconfig", "!tests")) for line in rules)
    dockerfile = (ROOT / "backend/functions/palm/Dockerfile").read_text(encoding="utf-8")
    assert "HAND_MODEL_SHA256=fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1" in dockerfile


def test_the_recipe_never_waits_for_the_agent_or_fails_with_it():
    """Build has saved the questions code chose, so review can always begin."""
    agent = FINISH["States"]["Agent"]
    assert agent["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.agent", "Next": "Translate"}]
    assert agent["Next"] == "Translate" and "Retry" not in agent  # every try costs model requests
    assert agent["Parameters"]["job"] == "choose"


def test_the_recipe_never_waits_for_the_translation_or_fails_with_it():
    """Build has saved the English that code makes."""
    step = FINISH["States"]["Translate"]
    assert step["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.translated", "Next": "Loops"}]
    assert step["Next"] == "Loops" and "Retry" not in step


def test_the_recipe_never_fails_because_of_its_pictures():
    """Loops cut the pictures and the phase loops. Whatever goes wrong, review follows."""
    step = FINISH["States"]["Loops"]
    assert step["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.pictures", "Next": "ReadyForReview"}]
    assert step["Next"] == "ReadyForReview" and "Retry" not in step  # a retry would ask the model again
    assert step["Parameters"]["attempt.$"] == "$.attempt"


def test_the_clips_step_never_fails_the_piece():
    step = INNER["Clips"]
    assert step["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.pictures", "Next": "Check"}]
    assert step["Retry"][0]["MaxAttempts"] <= 2 and step["Next"] == "Check"
    assert step["Parameters"].keys() == {"part.$", "audio.$", "segment.$", "label.$"}


def test_every_error_of_the_finish_run_ends_in_finish_failed():
    states = FINISH["States"]
    for name in ("Join", "Build", "ReadyForReview"):
        assert states[name]["Catch"] == [{"ErrorEquals": ["States.ALL"], "ResultPath": "$.error",
                                          "Next": "MarkFinishFailed"}]
        assert all(retry["MaxAttempts"] <= 2 for retry in states[name]["Retry"])
    values = states["MarkFinishFailed"]["Parameters"]["ExpressionAttributeValues"]
    assert values[":to"] == {"S": "finish_failed"} and values[":why"] == {"S.$": "$.error.Error"}


def test_only_the_attempt_that_is_running_may_change_the_status():
    for name in ("ReadyForReview", "MarkFinishFailed"):
        parameters = FINISH["States"][name]["Parameters"]
        assert parameters["ConditionExpression"] == "#s = :processing AND finish_attempt = :attempt"


def test_lambdas_end_before_their_state_gives_up_on_them():
    for function, state in (("Join", FINISH["States"]["Join"]), ("Build", FINISH["States"]["Build"]),
                            ("Agent", FINISH["States"]["Agent"]), ("Translate", FINISH["States"]["Translate"]),
                            ("Palm", FINISH["States"]["Palm"]),
                            ("Label", STATES["Label"]), ("StartFinish", STATES["StartFinish"])):
        block = TEMPLATE.split(f"  {function}Function:\n")[1].split("Policies:")[0]
        assert int(re.search(r"Timeout: (\d+)", block).group(1)) < state["TimeoutSeconds"], function


def test_the_model_waits_less_than_its_lambda_lives():
    assert labeller_model.WAIT_SECONDS + 60 < 600
    assert join.MODEL_WAIT_SECONDS + ModelOpinion.WAIT_SECONDS + 60 < 300
    assert translate.WAIT_SECONDS + 60 < 180
    assert agent_run.WAIT_SECONDS + agent_app.SAVE_SECONDS + 30 < 180 < review_store.LEASE.total_seconds()


# ---- the API key and the model settings ----

KEY = "parameter/andaaz-se/groq-api-key"


def test_only_the_five_functions_with_a_model_can_read_the_key_and_nothing_else_in_ssm():
    blocks = re.split(r"\n  (?=\w+:\n    Type:)", TEMPLATE)
    readers = {block.split(":")[0] for block in blocks if "ssm:" in block}
    assert readers == {"LabelFunction", "JoinFunction", "AgentFunction", "TranslateFunction",
                       "LoopsFunction"}
    for line in TEMPLATE.splitlines():
        if ":ssm:" in line:
            assert line.strip().endswith(f"${{AWS::AccountId}}:{KEY}")
    assert re.findall(r"ssm:\w+$", TEMPLATE, re.MULTILINE) == ["ssm:GetParameter"] * 5


def test_the_model_is_off_until_it_is_switched_on():
    for name, default in (("Labeller", "rules"), ("Joiner", "rules"), ("SecondOpinion", "unsure"), ("Agent", "rules"),
                          ("Translator", "rules")):
        assert f"Default: {default}\n" in TEMPLATE.split(f"\n  {name}:\n")[1][:120]


def test_the_draft_has_no_public_route():
    assert "drafts/" not in TEMPLATE.split("  Distribution:")[1].split("  Table:\n")[0]
