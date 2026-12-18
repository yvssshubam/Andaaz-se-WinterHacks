import dataclasses
import json
from pathlib import Path

import pytest
from andaaz import contracts
from andaaz.contracts import Label, LabelItem, from_plain, to_plain
from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).parents[2] / "backend" / "schemas" / "labels.schema.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
LABEL_SCHEMA = SCHEMA["$defs"]["label"]


def label(segment_id, label_type, **changes):
    fields = {
        "segment_id": segment_id, "type": label_type, "cue_sense": "none", "time_tag": "now",
        "time_tag_words": [], "vessel_event": "none", "vessel": None, "vessel_words": [],
        "linked_segment": None, "cue_words": [], "texture_family": "none", "action_words": [],
        "items": [], "unsure": False, "flags": [],
    }
    return {**fields, **changes}


# The example table in the measuring doc, "The AI labeller and the checker"
DOC_EXAMPLES = [
    label("S4", "step", vessel_event="add", action_words=[2],  # pyaaz daalo
          items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}]),
    label("S5", "done_when_cue", cue_sense="look", linked_segment="S4",  # halka mehroon hone tak
          cue_words=[1, 2, 3], action_words=[5]),
    label("S6", "meanwhile_prep", time_tag="meanwhile_prep", time_tag_words=[1, 2],
          vessel_event="prep", action_words=[4, 5],  # tab tak tamatar kaat lete hain
          items=[{"ingredient_words": [3], "amount_words": [], "prep_words": []}]),
    label("S7", "ingredient_amount", cue_sense="taste", cue_words=[2, 3],  # namak chakh ke daalna
          vessel_event="add", action_words=[4],
          items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}]),
]


def errors(answer):
    return list(Draft202012Validator(SCHEMA).iter_errors(answer))


def test_the_schema_accepts_the_design_doc_examples():
    Draft202012Validator.check_schema(SCHEMA)
    assert errors({"labels": DOC_EXAMPLES}) == []


@pytest.mark.parametrize("example", DOC_EXAMPLES, ids=lambda example: example["segment_id"])
def test_examples_become_contracts_and_back(example):
    assert to_plain(from_plain(Label, example)) == example


@pytest.mark.parametrize("changes", [
    {"amount": "2 katori"},  # retyped text has nowhere to go
    {"items": [{"ingredient_words": ["pyaaz"], "amount_words": [], "prep_words": []}]},
    {"items": [{"ingredient_words": [1], "amount_words": [], "prep_words": [], "amount": 2}]},
    {"cue_words": "halka mehroon"},
    {"type": "recipe"},
    {"segment_id": "4"},
])
def test_the_schema_refuses_retyped_words_and_unknown_values(changes):
    assert errors({"labels": [{**label("S4", "step"), **changes}]})


def test_every_field_is_required():
    for field in LABEL_SCHEMA["properties"]:
        answer = label("S4", "step")
        del answer[field]
        assert errors({"labels": [answer]}), field


def test_schema_and_contracts_agree():
    names = {field.name for field in dataclasses.fields(Label)}
    assert names == set(LABEL_SCHEMA["properties"]) == set(LABEL_SCHEMA["required"])
    item_names = {field.name for field in dataclasses.fields(LabelItem)}
    assert item_names == set(SCHEMA["$defs"]["item"]["properties"])
    enums = {
        "type": contracts.SegmentType, "cue_sense": contracts.CueSense,
        "time_tag": contracts.TimeTag, "vessel_event": contracts.VesselEvent,
        "texture_family": contracts.TextureFamily,
    }
    assert LABEL_SCHEMA["properties"]["flags"]["items"]["enum"] == [
        member.value for member in contracts.LabelFlag
    ]
    for field, enum in enums.items():
        assert LABEL_SCHEMA["properties"][field]["enum"] == [member.value for member in enum]


def test_schema_stays_inside_what_bedrock_supports():
    """Bedrock refuses number and length limits, and any object left open."""
    unsupported = {"minimum", "maximum", "multipleOf", "minLength", "maxLength", "maxItems"}
    unions = 0
    waiting = [SCHEMA]
    while waiting:
        node = waiting.pop()
        if isinstance(node, list):
            waiting.extend(node)
        elif isinstance(node, dict):
            assert not unsupported & set(node)
            assert node.get("minItems", 0) in (0, 1)
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
            unions += isinstance(node.get("type"), list)
            waiting.extend(node.values())
    assert unions <= 16
