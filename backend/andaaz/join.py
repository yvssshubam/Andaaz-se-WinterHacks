"""The join pass: after Finish, links a cue or a correction at the start of one part to the line
it belongs to at the end of the part before.

It may only add links (rule 13). The rules here are strict on purpose: they link only when no
other line could be meant. With JOINER=model, a model may suggest links for what the rules left
open. Every link, whoever made it, goes through the same code checks; one that fails is dropped,
and the checker then asks her ("which step does this cue belong to?"). Nothing is ever linked
across a part she went on without: what is missing may be exactly the step.
"""

import logging
import os
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from andaaz import model_client
from andaaz.checker.invented import has_an_amount
from andaaz.checker.join_diff import join_only_added_links
from andaaz.checker.report import check_recipe
from andaaz.contracts import Label, SegmentType, TimeTag, VesselEvent
from andaaz.done_moment import Verdict, classify
from andaaz.findings import is_risky
from andaaz.labeller_rules import names_in_cue
from andaaz.view import LabelledPart, RecipeView

log = logging.getLogger()

SETTING = "JOINER"
DEFAULT = "rules"
CHOICES = ("rules", "model")

# Lines that a cue may look past on its way back to its step
PASSED_OVER = frozenset({
    SegmentType.RECIPE_INFO, SegmentType.NOT_ABOUT_RECIPE, SegmentType.MEANWHILE_PREP,
})
STEP_TYPES = frozenset({SegmentType.STEP, SegmentType.INGREDIENT_AMOUNT})
MODEL_WAIT_SECONDS = 150
MODEL_OUTPUT_TOKENS = 1200
LINES_SHOWN_BEFORE = 8
MODEL_KINDS = {"cue": SegmentType.DONE_WHEN_CUE, "correction": SegmentType.CORRECTION}


@dataclass(frozen=True)
class Link:
    segment_id: str  # full ids
    linked_segment: str
    by: str  # rules or model


@dataclass(frozen=True)
class Joined:
    parts: tuple[LabelledPart, ...]
    links: tuple[Link, ...]
    dropped: tuple[Link, ...]  # failed a check, so the line is a question instead
    model_status: str  # not_asked, ok, unavailable


def chosen() -> str:
    choice = os.environ.get(SETTING, DEFAULT).strip().lower()
    if choice not in CHOICES:
        raise ValueError(f"{SETTING} is {choice!r}; it must be one of {', '.join(CHOICES)}")
    return choice


def join(parts: Iterable[LabelledPart], held_back: Iterable[str] = (),
         make_client: Callable[[], model_client.ModelClient] = model_client.from_settings) -> Joined:
    parts, held_back = tuple(parts), tuple(held_back)
    after, kept, dropped = add_links(parts, rule_links(parts), held_back)
    status = "not_asked"
    if chosen() == "model" and _open_lines(after):
        suggested, status = _model_links(after, make_client)
        after, more, failed = add_links(after, suggested, held_back)
        kept, dropped = kept + more, dropped + failed
    if join_only_added_links(parts, after):  # cannot happen through add_links; never weakened
        raise RuntimeError("the join changed more than links")
    return Joined(after, kept, dropped, status)


def add_links(parts: Sequence[LabelledPart], links: Iterable[Link], held_back: Sequence[str]
              ) -> tuple[tuple[LabelledPart, ...], tuple[Link, ...], tuple[Link, ...]]:
    """Adds one link at a time and keeps it only when every check still passes."""
    current, kept, dropped = tuple(parts), [], []
    failing = _failures(current, held_back)
    for link in links:
        tried = _with_link(current, link)
        if tried is None or join_only_added_links(current, tried) or \
                _failures(tried, held_back) - failing:
            dropped.append(link)
            log.info("join link dropped: %s by %s", link.segment_id, link.by)
            continue
        current = tried
        kept.append(link)
    return current, tuple(kept), tuple(dropped)


def _with_link(parts: Sequence[LabelledPart], link: Link) -> tuple[LabelledPart, ...] | None:
    """None when there is no such label, or it already has a link."""
    changed, found = [], False
    for part in parts:
        labels = []
        for label in part.labels:
            if part.full_id(label.segment_id) == link.segment_id and label.linked_segment is None:
                label, found = replace(label, linked_segment=link.linked_segment), True
            labels.append(label)
        changed.append(replace(part, labels=tuple(labels)))
    return tuple(changed) if found else None


def _failures(parts: Sequence[LabelledPart], held_back: Sequence[str]) -> set[tuple]:
    return {(issue.segment_id, issue.rule) for issue in
            check_recipe(parts, held_back=held_back).failures if issue.rule != "one_label_each"}


# The rules

def rule_links(parts: Sequence[LabelledPart]) -> list[Link]:
    view = RecipeView(parts)
    links = []
    for before, part in _neighbours(parts):
        for label in part.labels:
            if label.linked_segment is not None or part.full_id(label.segment_id) not in view.trusted:
                continue
            target = None
            if label.type is SegmentType.DONE_WHEN_CUE and not label.action_words:
                target = _step_across(before, part, label)
            elif label.type is SegmentType.CORRECTION:
                target = _amount_across(view, before, part, label)
            if target:
                links.append(Link(part.full_id(label.segment_id), target, "rules"))
    return links


def _neighbours(parts: Sequence[LabelledPart]) -> list[tuple[LabelledPart, LabelledPart]]:
    by_number = {part.part_number: part for part in parts}
    return [(by_number[number - 1], by_number[number]) for number in sorted(by_number)
            if number - 1 in by_number]


def step_for_cue(part: LabelledPart, cue: Label) -> str | None:
    """The step in the same part that a cue belongs to ("S4"), only when it is certain."""
    found, _ = _step_before(part, int(cue.segment_id[1:]) - 1, cue, _names(part, cue))
    return found


def _step_across(before: LabelledPart, part: LabelledPart, cue: Label) -> str | None:
    names = _names(part, cue)
    _, reached_the_start = _step_before(part, int(cue.segment_id[1:]) - 1, cue, names)
    if not reached_the_start or not before.segments:
        return None
    found, _ = _step_before(before, before.segments[-1].number, None, names)
    return before.full_id(found) if found else None


def _step_before(part: LabelledPart, number: int, cue: Label | None, names: set[str]
                 ) -> tuple[str | None, bool]:
    """Walks back from a line. (step, False), or (None, True) at the start of the part with nothing
    in the way. Anything not understood stops it: the right step may be hidden there."""
    labels = {int(label.segment_id[1:]): label for label in part.labels}
    segments = {segment.number: segment for segment in part.segments}
    while number in segments:
        label = labels.get(number)
        if label is None:
            return None, False
        if label.type in PASSED_OVER:
            number -= 1
            continue
        return (f"S{number}" if _can_be_waited_for(segments[number], label, cue, names) else None), False
    return None, True


def _can_be_waited_for(segment, label: Label, cue: Label | None, names: set[str]) -> bool:
    """A step she said with a verb, on the same pan. Salt does not turn golden, and "jab jeera
    chatakne lage" waits only for the jeera."""
    if label.type not in STEP_TYPES or label.time_tag is not TimeTag.NOW or not label.action_words \
            or label.vessel_event in {VesselEvent.PREP, VesselEvent.TRANSFER}:
        return False
    keys = RecipeView([LabelledPart(segment.part_number, (segment,), (label,))]).keys(segment.full_id)
    if classify(keys) == Verdict.DONE:
        return False
    if cue is not None and cue.vessel and label.vessel and cue.vessel != label.vessel:
        return False
    named = [{keys[p - 1] for p in item.ingredient_words} for item in label.items]
    if names:
        return any(names & name for name in named)
    return not (named and all(is_risky(frozenset(name)) for name in named))


def _names(part: LabelledPart, cue: Label) -> set[str]:
    segment = next(s for s in part.segments if s.segment_id == cue.segment_id)
    return names_in_cue(segment, list(cue.cue_words))


def _amount_across(view: RecipeView, before: LabelledPart, part: LabelledPart, label: Label
                   ) -> str | None:
    """The last amount of the part before, when nothing with an amount came between. With an
    ingredient named, the one line there that has it."""
    if len(label.items) != 1 or not label.items[0].amount_words:
        return None
    here = part.full_id(label.segment_id)
    earlier_here = [segment.full_id for segment in part.segments
                    if view.is_before(segment.full_id, here)]
    if any(has_an_amount(view, full_id) or (full_id in view.trusted and view.trusted[full_id].items)
           for full_id in earlier_here):
        return None
    with_amounts = [segment.full_id for segment in before.segments
                    if has_an_amount(view, segment.full_id)]
    words = label.items[0].ingredient_words
    if words:
        name = view.ingredient(here, words)
        same = [full_id for full_id in with_amounts if full_id in view.trusted and any(
            item.amount_words and item.ingredient_words
            and view.ingredient(full_id, item.ingredient_words) == name
            for item in view.trusted[full_id].items)]
        return same[0] if len(same) == 1 else None
    last = with_amounts[-1] if with_amounts else None
    if last not in view.trusted or len(view.trusted[last].items) != 1:
        return None
    return last


# The model

def _open_lines(parts: Sequence[LabelledPart]) -> list[tuple[LabelledPart, LabelledPart, Label]]:
    """Cues and corrections that still need a link, with the part before them."""
    return [(before, part, label) for before, part in _neighbours(parts) for label in part.labels
            if label.linked_segment is None and (
                (label.type is SegmentType.DONE_WHEN_CUE and not label.action_words)
                or (label.type is SegmentType.CORRECTION and label.items))]


def _model_links(parts: Sequence[LabelledPart], make_client) -> tuple[list[Link], str]:
    waiting = _open_lines(parts)
    shown = _lines_to_show(waiting)
    try:
        client = make_client()
        answer = client.ask("join", model_client.read_prompt("join"), _timeline_text(parts, shown),
                            model_client.read_schema("join"), MODEL_OUTPUT_TOKENS,
                            client.deadline(MODEL_WAIT_SECONDS))
    except Exception as error:  # noqa: BLE001 - without the model, these lines become questions
        log.warning("model join not used: %s", type(error).__name__)
        return [], "unavailable"
    return _readable_links(parts, waiting, shown, answer), "ok"


def _lines_to_show(waiting) -> list[str]:
    """The end of the part before, and the part up to the open line. Nothing else is sent."""
    shown: dict[str, None] = {}
    for before, part, label in waiting:
        number = int(label.segment_id[1:])
        here = [s.full_id for s in part.segments if number - LINES_SHOWN_BEFORE <= s.number <= number]
        for full_id in [*(s.full_id for s in before.segments[-LINES_SHOWN_BEFORE:]), *here]:
            shown[full_id] = None
    return list(shown)


def _timeline_text(parts: Sequence[LabelledPart], shown: list[str]) -> str:
    view = RecipeView(parts)
    return "Timeline:\n" + "\n".join(
        f"{full_id} | " + " ".join(f"{n}:{word}" for n, word in enumerate(view.words(full_id), 1))
        + f" | {_label_text(view.trusted.get(full_id))}"
        for full_id in sorted(shown, key=view.index))


def _label_text(label: Label | None) -> str:
    if label is None:
        return "not understood"
    words = [label.type.value, label.time_tag.value, label.vessel_event.value]
    if label.vessel:
        words.append(f"pan {label.vessel}")
    if label.items:
        words.append("items: " + " ".join(
            f"{list(item.ingredient_words)} amount {list(item.amount_words)}" for item in label.items))
    needs_link = label.type in MODEL_KINDS.values()
    return ", ".join([*words, *([f"linked_segment: {label.linked_segment or 'null'}"] if needs_link else [])])


def _readable_links(parts, waiting, shown: list[str], answer: dict) -> list[Link]:
    """Only for a line that was open, only to the end of the part before it, and only with
    evidence words that are in her sentence. The rest is thrown away here."""
    view = RecipeView(parts)
    open_lines = {part.full_id(label.segment_id): (before, label) for before, part, label in waiting}
    links: dict[str, Link | None] = {}
    for row in answer["links"]:
        line, target = row["segment_id"], row["linked_segment"]
        if line not in open_lines or target not in shown or target not in view.trusted:
            continue
        before, label = open_lines[line]
        fits = (
            view.segments[target].part_number == before.part_number
            and MODEL_KINDS.get(row["kind"]) is label.type
            and _evidence_is_hers(row["evidence_words"], label, len(view.words(line)))
            and (label.type is not SegmentType.DONE_WHEN_CUE or view.trusted[target].type in STEP_TYPES)
        )
        if fits:
            # Two different answers for one line are no answer
            links[line] = None if line in links else Link(line, target, "model")
    return [link for link in links.values() if link]


def _evidence_is_hers(evidence: list[int], label: Label, word_count: int) -> bool:
    said = set(label.cue_words) | {p for item in label.items for p in item.amount_words}
    return bool(evidence) and all(1 <= p <= word_count for p in evidence) and bool(said & set(evidence))
