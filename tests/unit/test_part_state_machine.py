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
# Names are unique across the outer machine and the Map's processor, so one dict is enough.
STATES = {**OUTER, **{name: state for name, state in INNER.items() if name not in OUTER}}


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
            if state["Type"] == "Task" and name not in {"Begin", "MarkPartFailed"}:
                assert state["Retry"] and state["Catch"], name
                assert state["Catch"][0]["Next"] == "MarkPartFailed", name
                assert "TimeoutSeconds" in state, name


def test_the_pieces_run_in_a_map_after_the_audio_step_with_a_failure_path():
    assert OUTER["PrepareAudio"]["Next"] == "ProcessPieces"
    pieces = OUTER["ProcessPieces"]
    assert pieces["Type"] == "Map" and pieces["ItemsPath"] == "$.audio.pieces"
    assert pieces["Catch"][0]["Next"] == "PartFailed"
    assert PROCESSOR["StartAt"] == "StartTranscribe"
    assert 1 <= pieces["MaxConcurrency"] <= 5  # the account allows 10 parallel Lambdas (P3)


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
