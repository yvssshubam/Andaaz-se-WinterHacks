"""The S05 prompts: every worked example fits its schema and passes the checker (offline)."""

import json
import re
from pathlib import Path

import pytest
from andaaz.checker import LabelledPart, check_part
from andaaz.contracts import Label, Segment, Word, from_plain
from jsonschema import Draft202012Validator

BACKEND = Path(__file__).parents[2] / "backend"
PROMPTS = BACKEND / "prompts"
SCHEMAS = BACKEND / "schemas"
UNSUPPORTED = {"minimum", "maximum", "multipleOf", "minLength", "maxLength", "maxItems"}


def schema(name):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def json_blocks(text):
    return [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)]


def labeller_examples():
    text = (PROMPTS / "labeller.md").read_text(encoding="utf-8")
    segments = [json.loads(found)["segments"]
                for found in re.findall(r"<!-- example-segments (.*?) -->", text)]
    return list(zip(segments, json_blocks(text), strict=True))


def as_segments(sentences):
    return tuple(
        Segment(1, number, 1, tuple(Word(word, number * 10 + n * 0.3, number * 10 + n * 0.3 + 0.3,
                                         0.95) for n, word in enumerate(sentence.split())))
        for number, sentence in enumerate(sentences, start=1)
    )


def test_the_labeller_prompt_has_5_to_10_worked_examples():
    assert 5 <= len(labeller_examples()) <= 10


@pytest.mark.parametrize("sentences, answer", labeller_examples(), ids=lambda v: str(len(v)))
def test_each_labeller_example_fits_the_schema_and_passes_the_checker(sentences, answer):
    assert list(Draft202012Validator(schema("labels")).iter_errors(answer)) == []
    assert [label["segment_id"] for label in answer["labels"]] == [
        f"S{n}" for n in range(1, len(sentences) + 1)
    ]
    labels = tuple(from_plain(Label, label) for label in answer["labels"])
    report = check_part(LabelledPart(1, as_segments(sentences), labels))
    assert report.failures == ()


def test_the_labeller_examples_cover_the_task_list():
    labels = [label for _, answer in labeller_examples() for label in answer["labels"]]
    seen = {label["type"] for label in labels} | {label["time_tag"] for label in labels}
    seen |= {flag for label in labels for flag in label["flags"]}
    for needed in ("done_when_cue", "texture_target", "correction", "meanwhile_prep",
                   "not_about_recipe", "forgot_says_where", "forgot_not_where", "later",
                   "recap", "before_recording", "verb_elided", "cue_sense_guessed", "optional"):
        assert needed in seen, needed
    assert any(item["prep_words"] for label in labels for item in label["items"])
    assert {label["vessel"] for label in labels} >= {"A", "B"}
    assert {label["cue_sense"] for label in labels} >= {"look", "sound", "taste"}


def test_the_join_example_only_adds_links_in_the_join_schema():
    answer = json_blocks((PROMPTS / "join.md").read_text(encoding="utf-8"))[0]
    assert list(Draft202012Validator(schema("join")).iter_errors(answer)) == []
    assert {link["kind"] for link in answer["links"]} == {"correction", "cue"}


def test_the_second_opinion_examples_fit_its_schema():
    answers = json_blocks((PROMPTS / "second_opinion.md").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema("second_opinion"))
    assert [a["answer"] for a in answers] == ["yes", "no"]
    assert all(not list(validator.iter_errors(answer)) for answer in answers)


def test_the_labeller_prompt_names_its_tool_and_schema():
    text = (PROMPTS / "labeller.md").read_text(encoding="utf-8")
    assert "`record_labels`" in text and "labels.schema.json" in text


@pytest.mark.parametrize("name", ["join", "second_opinion"])
def test_the_prompts_for_structured_output_ask_for_json_and_no_tool(name):
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    assert f"JSON object that fits `{name}.schema.json`" in text and "tool" not in text.split("##")[0]


@pytest.mark.parametrize("name", ["labels", "join", "second_opinion", "place_lines"])
def test_every_schema_stays_inside_what_strict_output_supports(name):
    Draft202012Validator.check_schema(schema(name))
    waiting = [schema(name)]
    while waiting:
        node = waiting.pop()
        if isinstance(node, list):
            waiting.extend(node)
        elif isinstance(node, dict):
            assert not UNSUPPORTED & set(node)
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            waiting.extend(node.values())
