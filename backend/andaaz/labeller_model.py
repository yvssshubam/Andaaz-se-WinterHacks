"""Labeller "rules_plus_model": the rules first, then a model for the lines they left unplaced.

The model only suggests. It sees the unplaced lines and one line of context on each side, and it
answers with word numbers. Every suggestion then has to get past code: the parser reads the amount,
the checker judges the label next to the labels already there, and a few fixed refusals keep the
model away from what it may not decide (corrections, "don't", forgotten and promised things).
A suggestion that fails is dropped and the line becomes a question. It is never stored.

A line nobody could place, and that may hold something for the pan, becomes a question too, so the
recipe is the same or better than with the rules alone, also when the model does not answer.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from andaaz import labeller_rules, model_client
from andaaz.checker.report import check_part
from andaaz.contracts import Label, Segment, from_plain
from andaaz.join import step_for_cue
from andaaz.labeller_rules import line_facts
from andaaz.view import LabelledPart

log = logging.getLogger()

NAME = "rules_plus_model"
WAIT_SECONDS = 480  # the label function has 10 minutes, and must still save its answer
LINES_PER_REQUEST = 20
CHARACTERS_PER_REQUEST = 1600
MAX_OUTPUT_TOKENS = 2500
CONTEXT_WORDS = 12

ADDS_UP = {"add": "add", "cook": "none", "prep": "prep"}


@dataclass
class _Result:
    placed: dict[str, dict] = field(default_factory=dict)  # segment id -> raw label
    refused: dict[str, str] = field(default_factory=dict)  # segment id -> why
    status: str = "ok"  # ok, partly, unavailable


def label_segments(segments: Sequence[Segment], client: model_client.ModelClient | None = None) -> dict:
    """The same raw answer as the rule labeller, with "ask_about" (lines that become a question)
    and "placed_by_model"."""
    answer = labeller_rules.label_segments(segments)
    waiting = [row["segment_id"] for row in answer["unplaced"]]
    result = _Result()
    if waiting:
        try:
            result = _ask_model(segments, answer["labels"], waiting, client or model_client.from_settings())
        except Exception as error:  # noqa: BLE001 - a recipe never fails because of the model
            log.warning("model labelling stopped: %s", type(error).__name__)
            result.status = "unavailable"
    by_id = {segment.segment_id: segment for segment in segments}
    still_unplaced = [row for row in answer["unplaced"] if row["segment_id"] not in result.placed]
    log.info("model labelling: status=%s unplaced=%d placed=%d refused=%d", result.status,
             len(waiting), len(result.placed), len(result.refused))
    return {
        **answer,
        "labeller": NAME,
        "labeller_status": NAME if result.status == "ok" else f"{NAME}:model_{result.status}",
        "labels": sorted([*answer["labels"], *result.placed.values()],
                         key=lambda label: int(label["segment_id"][1:])),
        "unplaced": [{**row, **({"model": result.refused[row["segment_id"]]}
                                if row["segment_id"] in result.refused else {})} for row in still_unplaced],
        "placed_by_model": sorted(result.placed, key=lambda segment_id: int(segment_id[1:])),
        "ask_about": [row["segment_id"] for row in still_unplaced
                      if row["segment_id"] in result.refused
                      or line_facts(by_id[row["segment_id"]]).may_hold_an_ingredient],
    }


def _ask_model(segments, rule_labels, waiting, client) -> _Result:
    result = _Result()
    deadline = client.deadline(WAIT_SECONDS)
    prompt, schema = model_client.read_prompt("place_lines"), model_client.read_schema("place_lines")
    suggestions: dict[str, dict] = {}
    for batch in batches(segments, set(waiting)):
        try:
            answer = client.ask("place_lines", prompt, question_text(segments, batch), schema,
                                MAX_OUTPUT_TOKENS, deadline)
        except model_client.BadAnswer as error:
            log.warning("model answer not used: %s", error)
            result.status = "partly"
            continue
        except model_client.ModelUnavailable as error:
            log.warning("model not available: %s", error)
            result.status = "partly" if suggestions else "unavailable"
            break
        _collect(answer, {segment.segment_id for segment in batch}, suggestions, result)
    _keep_what_passes(segments, rule_labels, suggestions, result)
    return result


def _collect(answer: dict, asked: set[str], suggestions: dict, result: _Result) -> None:
    for line in answer["lines"]:
        segment_id = line["line"]
        if segment_id not in asked:
            continue  # it may only speak about the lines it was asked about
        if segment_id in suggestions:
            result.refused[segment_id] = "answered_twice"
        suggestions[segment_id] = line


def batches(segments: Sequence[Segment], wanted: set[str]) -> list[list[Segment]]:
    """Small enough for one request each under 8,000 tokens a minute, answer included."""
    found: list[list[Segment]] = []
    size = 0
    for segment in segments:
        if segment.segment_id not in wanted:
            continue
        length = len(_numbered(segment))
        if not found or len(found[-1]) >= LINES_PER_REQUEST or size + length > CHARACTERS_PER_REQUEST:
            found.append([])
            size = 0
        found[-1].append(segment)
        size += length
    return found


def question_text(segments: Sequence[Segment], batch: Sequence[Segment]) -> str:
    """Each run of unplaced lines, with the line before and after it."""
    by_number = {segment.number: segment for segment in segments}
    asked = {segment.number for segment in batch}
    rows = []
    for segment in batch:
        if segment.number - 1 not in asked and segment.number - 1 in by_number:
            rows.append(f"\nbefore: {_context(by_number[segment.number - 1], last=True)}")
        rows.append(_numbered(segment))
        if segment.number + 1 not in asked and segment.number + 1 in by_number:
            rows.append(f"after: {_context(by_number[segment.number + 1])}")
    return "\n".join(rows).strip()


def _numbered(segment: Segment) -> str:
    return f"{segment.segment_id} | " + " ".join(
        f"{number}:{word.text}" for number, word in enumerate(segment.words, start=1))


def _context(segment: Segment, last: bool = False) -> str:
    said = [word.text for word in segment.words]
    return " ".join(said[-CONTEXT_WORDS:] if last else said[:CONTEXT_WORDS])


def _keep_what_passes(segments, rule_labels, suggestions: dict, result: _Result) -> None:
    """One suggestion at a time, in her order, next to everything already accepted. It stays only
    if it passes and breaks no label that passed before."""
    by_id = {segment.segment_id: segment for segment in segments}
    part_number = segments[0].part_number
    labels = [from_plain(Label, label) for label in rule_labels]
    failing = _failures(part_number, segments, labels)
    for segment_id in sorted(suggestions, key=lambda name: int(name[1:])):
        if segment_id in result.refused:
            continue
        problem, raw = expand(by_id[segment_id], suggestions[segment_id])
        if problem is None:
            label = from_plain(Label, raw)
            if raw["type"] == "done_when_cue" and not raw["action_words"]:
                link = step_for_cue(LabelledPart(part_number, tuple(segments), tuple(labels)), label)
                raw["linked_segment"], label = link, from_plain(Label, {**raw, "linked_segment": link})
            now_failing = _failures(part_number, segments, [*labels, label])
            broken = {rule for segment, rule in now_failing - failing}
            problem = "failed_" + "_".join(sorted(broken)) if broken else None
        if problem:
            result.refused[segment_id] = problem
            continue
        labels.append(label)
        failing = now_failing
        result.placed[segment_id] = raw


def _failures(part_number: int, segments, labels) -> set[tuple[str | None, str]]:
    ordered = tuple(sorted(labels, key=lambda label: int(label.segment_id[1:])))
    report = check_part(LabelledPart(part_number, tuple(segments), ordered))
    return {(issue.segment_id, issue.rule) for issue in report.failures if issue.rule != "one_label_each"}


def expand(segment: Segment, line: dict) -> tuple[str | None, dict | None]:
    """(why it is refused, None) or (None, a full label). The refusals are fixed rules about her
    words, so a confident model cannot talk its way past them."""
    facts, kind = line_facts(segment), line["kind"]
    # "Ye tha hamare ghar ka khana" is only talk, though "tha" looks like another time
    only_talk = kind == "chatter" and facts.off_limits == "another_time"
    if facts.off_limits and not only_talk:
        return facts.off_limits, None
    count = len(segment.words)
    pointed = [line["action"], line["cue"], *(words for item in line["items"] for words in item.values())]
    if any(list(words) != sorted(set(words)) or (words and not 1 <= words[0] <= words[-1] <= count)
           for words in pointed):
        return "points_outside_the_line", None
    action = line["action"]
    if kind == "chatter":
        # A line with an amount or something for the pan is never put away as small talk
        problem = "chatter_with_an_ingredient" if facts.may_hold_an_ingredient or facts.has_number else None
    elif kind == "cue":
        problem = None if line["cue"] and line["sense"] != "none" else "cue_without_words"
        if facts.puts_something_in:
            problem = "cue_and_another_action"
    elif not set(action) & facts.verbs:
        problem = "no_verb_in_her_words"
    elif kind == "add":
        problem = None if line["items"] else "nothing_is_added"
    elif kind == "prep":
        problem = None if line["items"] and not facts.has_number else "prep_not_clear"
    else:
        problem = "adds_something" if facts.puts_something_in or facts.has_number else None
    if problem:
        return problem, None
    with_items = kind in {"add", "prep"}
    items = [{"ingredient_words": item["ingredient"], "amount_words": item["amount"], "prep_words": []}
             for item in line["items"]] if with_items else []
    is_cue = kind == "cue"
    return None, {
        "segment_id": segment.segment_id,
        "type": {"chatter": "not_about_recipe", "cue": "done_when_cue"}.get(
            kind, "ingredient_amount" if any(item["amount_words"] for item in items) else "step"),
        "cue_sense": line["sense"] if is_cue else "none",
        "time_tag": "now" if kind in ADDS_UP else "none", "time_tag_words": [],
        "vessel_event": ADDS_UP.get(kind, "none"), "vessel": None, "vessel_words": facts.pan_words,
        "linked_segment": None, "cue_words": line["cue"] if is_cue else [],
        "texture_family": "none", "action_words": action if kind != "chatter" else [],
        "items": items, "unsure": False, "flags": [],
    }
