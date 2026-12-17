"""The planted-error suite: every error must be caught, and nothing else may fail.

Cases live in tests/eval/planted_errors/. They start from a clean recipe, so each
case must produce exactly the failures it lists.
"""

import dataclasses
from fractions import Fraction

import pytest
from andaaz.checker import Level, check_recipe, join_only_added_links, read_answer
from andaaz.contracts import AmountReading, ReadingStatus
from andaaz.numbers import read_amounts
from checker_helpers import (
    correct_lines,
    found,
    full_label,
    parts_from,
    raw_labels,
    read_json,
)


def cases(name):
    return [pytest.param(case, id=case["name"])
            for case in read_json(f"eval/planted_errors/{name}.json")]


def plant(labels, case):
    """Apply a case to clean labels. Returns a list, because labels may repeat."""
    changed = [(full_id, {**label, **case.get("set", {}).get(full_id, {})})
               for full_id, label in labels.items() if full_id not in case.get("drop", [])]
    changed += [(full_id, labels[full_id]) for full_id in case.get("repeat", [])]
    return changed


def planted_parts(recipe, labels):
    """parts_from takes one label per id, so repeated labels are added afterwards."""
    first = {}
    repeated = []
    for full_id, label in labels:
        if full_id in first:
            repeated.append(full_id)
        first.setdefault(full_id, label)
    parts = parts_from(recipe, first)
    for full_id in repeated:
        number = int(full_id[1])
        index = next(n for n, part in enumerate(parts) if part.part_number == number)
        part = parts[index]
        again = next(label for label in part.labels if part.full_id(label.segment_id) == full_id)
        parts[index] = dataclasses.replace(part, labels=(*part.labels, again))
    return parts


@pytest.mark.parametrize("case", cases("labels"))
def test_planted_label_errors(case):
    parts = planted_parts(case["recipe"], plant(raw_labels(case["recipe"]), case))
    assert found(check_recipe(parts).failures) == {tuple(pair) for pair in case["expect"]}


@pytest.mark.parametrize("case", cases("lines"))
def test_planted_line_errors(case):
    parts = parts_from(case["recipe"], raw_labels(case["recipe"]))
    lines = correct_lines(parts)
    index = next(n for n, line in enumerate(lines) if line.segment_id == case["segment"])
    line = dataclasses.replace(lines[index], **case.get("set", {}))
    if "amount_read_from" in case:
        words = case["amount_read_from"].split()
        (amount,) = read_amounts(words)
        line = dataclasses.replace(
            line, amount=amount, amount_text=" ".join(words[p - 1] for p in amount.positions)
        )
    if "amount_values" in case:
        low, high = map(Fraction, case["amount_values"])
        old = line.amount
        line = dataclasses.replace(line, amount=AmountReading(
            ReadingStatus.PARSED, old.positions, low, high, old.unit, old.unit_kind,
        ))
    if case.get("repeat"):
        lines.append(line)
    elif case.get("drop"):
        del lines[index]
    else:
        lines[index] = line
    segment_id = case.get("expect_segment", case["segment"])
    assert found(check_recipe(parts, lines).failures) == {
        (rule, segment_id) for rule in case["expect"]
    }


@pytest.mark.parametrize("case", cases("join"))
def test_planted_join_errors(case):
    recipe = "labels_two_parts"
    clean = raw_labels(recipe)
    before = {full_id: {**label, **case.get("before", {}).get(full_id, {})}
              for full_id, label in clean.items()}
    # The two links between parts are what the join is there to add
    for full_id in ("P2S1", "P2S3"):
        before[full_id] = {**before[full_id], "linked_segment": None}
    after = planted_parts(recipe, plant(clean, case))
    if "drop_part" in case:
        after = [part for part in after if part.part_number != case["drop_part"]]
    issues = join_only_added_links(parts_from(recipe, before), after)
    assert {issue.segment_id for issue in issues} == set(case["expect"])
    assert {(issue.rule, issue.level) for issue in issues} == {("join_only_links", Level.FAILED)}


@pytest.mark.parametrize("case", cases("answers"))
def test_planted_answer_errors(case):
    label = {**full_label("S1", {"type": "step"}), **case.get("set", {})}
    label.pop(case.get("remove"), None)
    labels, (issue,) = read_answer({"labels": [label]}, 1)
    assert labels == []
    assert (issue.rule, issue.level, issue.segment_id) == ("label_shape", Level.FAILED, "P1S1")
    assert case["message"] in issue.message


def test_the_suite_is_big_enough():
    names = [param.id for name in ("labels", "lines", "join", "answers") for param in cases(name)]
    assert len(names) == len(set(names)) >= 25
