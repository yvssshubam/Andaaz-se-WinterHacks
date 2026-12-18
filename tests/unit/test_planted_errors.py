"""The planted-error suite: every error must be caught, and nothing else may fail.

Cases live in tests/eval/planted_errors/. They start from a clean recipe, so each
case must produce exactly the failures it lists.
"""

import dataclasses
from fractions import Fraction

import pytest
from andaaz.checker import (
    CheckSettings,
    Level,
    check_recipe,
    join_only_added_links,
    read_answer,
)
from andaaz.checker.time_tags import check_timeline
from andaaz.checker.vessels import check_done_moments, check_kitchen
from andaaz.checker.view import RecipeView
from andaaz.contracts import AmountReading, ReadingStatus
from andaaz.numbers import read_amounts
from andaaz.state import work_out
from andaaz.timeline import Place
from andaaz.vessels import Item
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


class FixedPans:
    def __init__(self, answers):
        self.answers = answers

    def which_pan(self, segment_id, candidates):
        return self.answers.get(segment_id)


def state_failures(view, state):
    return [*check_timeline(view, state.timeline), *check_kitchen(view, state.kitchen),
            *check_done_moments(view, state.kitchen, state.done_moments)]


def plant_state(state, plant):
    """Tamper with a worked-out recipe state the way a stored or edited one could be."""
    timeline, kitchen = state.timeline, state.kitchen
    if "opinions" in plant:
        timeline.opinions.update(plant["opinions"])
    if "placement" in plant:
        change = plant["placement"]
        index = next(n for n, p in enumerate(timeline.placements)
                     if p.segment_id == change["segment"] and p.item == change["item"])
        fields = dict(change["set"])
        if "place" in fields:
            fields["place"] = Place(fields["place"])
        if "quoted_words" in fields:
            fields["quoted_words"] = tuple(fields["quoted_words"])
        timeline.placements[index] = dataclasses.replace(timeline.placements[index], **fields)
    if "drop_question" in plant:
        timeline.findings = [f for f in timeline.findings if f.kind != plant["drop_question"]]
    if "event_twice" in plant:
        change = plant["event_twice"]
        event = kitchen.events[change["event"]]
        kitchen.events.append(dataclasses.replace(event, pan=change["pan"],
                                                  segment_id=change["segment"]))
        kitchen.pans[change["pan"]].contents.extend(event.items)
    if "jump" in plant:
        moved = kitchen.pans[plant["jump"]["from"]].contents[0]
        kitchen.pans[plant["jump"]["to"]].contents.append(Item(moved.name, moved.her_words,
                                                               moved.segment_id))
    if "assignment" in plant:
        change = plant["assignment"]
        kitchen.assignments[change["segment"]] = dataclasses.replace(
            kitchen.assignments[change["segment"]], pan=change["pan"],
            signals=tuple(change["signals"]),
            **{key: change[key] for key in ("assumed", "review") if key in change})
    if "done" in plant:
        change = plant["done"]
        index = next(n for n, m in enumerate(state.done_moments)
                     if m.cue_segment == change["cue"])
        state.done_moments[index] = dataclasses.replace(state.done_moments[index],
                                                        **change["set"])


@pytest.mark.parametrize("case", cases("state"))
def test_planted_state_errors(case):
    parts = parts_from(case["recipe"], raw_labels(case["recipe"]))
    view = RecipeView(parts, CheckSettings(second_opinions=case.get("opinions", {})))
    state = work_out(view, video=FixedPans(case.get("video", {})))
    assert state_failures(view, state) == []  # the clean state passes
    plant_state(state, case["plant"])
    assert found(state_failures(view, state)) == {tuple(pair) for pair in case["expect"]}


def test_the_suite_is_big_enough():
    names = [param.id for name in ("labels", "lines", "join", "answers", "state")
             for param in cases(name)]
    assert len(names) == len(set(names)) >= 25
