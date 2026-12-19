"""Static checks on the part state machine definition and template (no AWS calls)."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
MACHINE = json.loads((ROOT / "backend/statemachines/part.asl.json").read_text(encoding="utf-8"))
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
            if state["Type"] == "Task" and name not in {"Begin", "MarkPartFailed", "MarkPieceFailed"}:
                assert state["Retry"] and state["Catch"], name
                expected = "MarkPieceFailed" if states is INNER else "MarkPartFailed"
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


def test_transcribe_is_polled_every_twenty_seconds():
    assert STATES["WaitForTranscribe"]["Seconds"] == 20
    assert STATES["IsTranscribeDone"]["Default"] == "WaitForTranscribe"


def test_the_label_step_and_the_unbuilt_clips_step_are_in_the_run_graph():
    assert STATES["Segment"]["Next"] == "Label" and STATES["Label"]["Next"] == "Check"
    assert "LabelStub" not in STATES and "ClipsNotBuiltYet" in STATES


def test_the_label_and_check_functions_use_one_labeller_setting():
    for function in ("LabelFunction:", "CheckFunction:"):
        body = TEMPLATE.split(function)[1].split("Policies:")[0]
        assert "LABELLER: !Ref Labeller" in body
    parameter = TEMPLATE.split("  Labeller:")[1].split("  DailyMinutesPerCook:")[0]
    assert "Default: rules" in parameter and "[rules, stub, bedrock]" in parameter


def test_substitutions_in_the_machine_are_all_supplied_by_the_template():
    used = set(re.findall(r"\$\{(\w+)\}", json.dumps(MACHINE)))
    supplied = set(re.findall(r"^        (\w+): ", TEMPLATE.split("DefinitionSubstitutions:")[1].split("Policies:")[0], re.MULTILINE))
    assert used == supplied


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


def scopes(states=None, start=None):
    """Each list of states that must stand on its own: (StartAt, States)."""
    states = MACHINE["States"] if states is None else states
    start = MACHINE["StartAt"] if start is None else start
    yield start, states
    for state in states.values():
        for key in ("ItemProcessor", "Iterator"):
            if key in state:
                yield from scopes(state[key]["States"], state[key]["StartAt"])
        for branch in state.get("Branches", []):
            yield from scopes(branch["States"], branch["StartAt"])


def test_no_state_name_is_used_twice_anywhere_in_the_definition():
    names = [name for name, _, _ in walk(MACHINE["States"])]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert duplicates == [], f"duplicate state names: {duplicates}"


def test_the_duplicate_check_really_sees_into_a_map_and_a_parallel_state():
    nested = {
        "A": {"Type": "Map", "ItemProcessor": {"StartAt": "X", "States": {"X": {"Type": "Succeed"}}}, "End": True},
        "B": {"Type": "Parallel", "Branches": [{"StartAt": "X", "States": {"X": {"Type": "Succeed"}}}], "End": True},
    }
    names = [name for name, _, _ in walk(nested)]
    assert names.count("X") == 2


def test_state_names_are_short_enough():
    assert all(len(name) <= 80 for name, _, _ in walk(MACHINE["States"]))


def test_every_state_is_reachable_from_its_own_start():
    for start, states in scopes():
        seen, todo = set(), [start]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            todo += targets(states[name])
        assert seen == set(states), f"unreachable: {sorted(set(states) - seen)}"


def test_every_state_either_moves_on_or_ends_and_has_a_known_type():
    known = {"Task", "Choice", "Wait", "Succeed", "Fail", "Pass", "Map", "Parallel"}
    for name, state, _ in walk(MACHINE["States"]):
        assert state["Type"] in known, name
        if state["Type"] in {"Task", "Wait", "Pass", "Map", "Parallel"}:
            assert ("Next" in state) != bool(state.get("End")), f"{name} needs exactly one of Next and End"
        if state["Type"] == "Choice":
            assert "Default" in state and "Next" not in state, name
        if state["Type"] == "Fail":
            assert state.get("Error") and state.get("Cause"), name


def test_a_map_state_has_what_a_map_needs():
    for name, state, _ in walk(MACHINE["States"]):
        if state["Type"] == "Map":
            processor = state["ItemProcessor"]
            assert processor["StartAt"] in processor["States"] and "ItemsPath" in state, name
            assert processor["ProcessorConfig"]["Mode"] == "INLINE", name


def test_no_jump_leaves_its_own_machine_or_map():
    # A Next or Catch may only name a state in the same list. Names are unique, so a jump to a
    # state of another list would also be a jump to a state that does not exist in this one.
    for _, states in scopes():
        for name, state in states.items():
            for target in targets(state):
                assert target in states, f"{name} -> {target}"
