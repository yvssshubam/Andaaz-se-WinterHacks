"""Time tag rules (measuring doc, "Things said out of order", checker rules).

Label rules run on every part. The placement rules check a worked-out timeline, so a
timeline that was stored or edited later cannot count anything twice, drop a promise,
or move an ingredient without its evidence.
"""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import TimeTag, VesselEvent
from andaaz.second_opinion import Answer
from andaaz.timeline import (
    COUNTED_PLACES,
    FORGOT_TAGS,
    Place,
    Timeline,
    step_she_picked,
)

PUTS_IN = frozenset({VesselEvent.ADD, VesselEvent.TRANSFER})


def labels_place_nothing_twice(view: RecipeView) -> Iterable[Issue]:
    """A recap or a promise adds nothing; a move or "earlier" quotes her words."""
    for full_id, _, label in view.labelled():
        if label.time_tag is TimeTag.RECAP and label.vessel_event in PUTS_IN:
            yield view.issue("recap_adds_nothing", Level.FAILED, full_id,
                             "a recap repeats what was added: vessel_event must be none.")
        elif label.time_tag is TimeTag.LATER and label.vessel_event in PUTS_IN:
            yield view.issue("promise_adds_nothing", Level.FAILED, full_id,
                             "a later line is a promise, not an add: vessel_event must be none.")
        elif label.time_tag in {TimeTag.FORGOT_SAYS_WHERE, TimeTag.EARLIER} and \
                not label.time_tag_words:
            yield view.issue("move_has_quoted_words", Level.FAILED, full_id,
                             f"time_tag {label.time_tag.value} needs time_tag_words: point at "
                             "her words that say it.")


def check_timeline(view: RecipeView, timeline: Timeline) -> list[Issue]:
    issues: list[Issue] = []
    asked = {(finding.kind, finding.segment_id) for finding in timeline.questions()}
    by_item: dict[tuple[str, int], int] = {}
    counted = {placement.segment_id for placement in timeline.placements if placement.counted}

    def failed(rule: str, full_id: str, message: str) -> None:
        issues.append(view.issue(rule, Level.FAILED, full_id, message))

    for placement in timeline.placements:
        full_id = placement.segment_id
        label = view.trusted.get(full_id)
        if label is None:
            failed("every_mention_placed", full_id, "a placement for a line with no label.")
            continue
        if placement.item is not None:
            key = (full_id, placement.item)
            by_item[key] = by_item.get(key, 0) + 1
        if placement.counted and (placement.place not in COUNTED_PLACES or placement.item is None):
            failed("counted_once", full_id,
                   f"a {placement.place.value} line is counted as an add: it repeats another.")
        if placement.place in {Place.MENTION, Place.ADDED_LATE} and \
                placement.same_as not in counted:
            failed("counted_once", full_id,
                   f"a {placement.place.value} line must point at the line where it is counted.")
        tag = label.time_tag
        she_moved_it = placement.place is Place.MOVED and placement.after_segment is not None and \
            placement.after_segment == step_she_picked(view, timeline.steps, full_id,
                                                       placement.ingredient)
        expected = {TimeTag.RECAP: {Place.RECAP}, TimeTag.LATER: {Place.PROMISE},
                    TimeTag.BEFORE_RECORDING: {Place.BEFORE_YOU_START}}.get(tag)
        if placement.item is not None and placement.name and expected and \
                placement.place not in expected and not she_moved_it:
            rule = "before_you_start_listed" if tag is TimeTag.BEFORE_RECORDING else "counted_once"
            failed(rule, full_id, f"a {tag.value} line is placed as {placement.place.value}.")
        if placement.item is not None and placement.name and tag in FORGOT_TAGS and \
                placement.place not in {Place.MOVED, Place.ASK, Place.MENTION}:
            failed("forgot_placed", full_id,
                   f"a {tag.value} line needs a step or a question, not {placement.place.value}.")
        if placement.place is Place.MOVED and not she_moved_it:
            problem = _move_problem(view, timeline, placement, label)
            if problem:
                failed("move_backed", full_id, problem)
        if placement.place is Place.ASK and not any(segment == full_id for _, segment in asked):
            failed("forgot_placed", full_id, "this line waits for her answer, but no question asks.")
        if placement.place is Place.PROMISE and placement.same_as not in counted and \
                ("promise_kept", full_id) not in asked:
            failed("promise_tracked", full_id, "a promise is neither kept nor asked about.")
        if placement.place is Place.RECAP and placement.same_as is None and \
                ("recap_only", full_id) not in asked:
            failed("recap_checked", full_id, "a recap item matches nothing and is not asked about.")
        if placement.waiting and ("prep_never_added", full_id) not in asked:
            failed("prep_tracked", full_id, "a prepared item is never added and not asked about.")

    for full_id, _, label in view.labelled():
        for index, item in enumerate(label.items):
            if not item.ingredient_words:
                continue
            seen = by_item.get((full_id, index), 0)
            if seen == 0:
                failed("every_mention_placed", full_id, f"item {index + 1} has no place.")
            elif seen > 1:
                failed("counted_once", full_id, f"item {index + 1} is placed {seen} times.")
    return issues


def _move_problem(view: RecipeView, timeline: Timeline, placement, label) -> str | None:
    full_id = placement.segment_id
    count = len(view.segments[full_id].words)
    quoted = placement.quoted_words
    if label.time_tag is not TimeTag.FORGOT_SAYS_WHERE:
        return f"only a forgot_says_where line moves, not {label.time_tag.value}."
    if not quoted or any(not 1 <= p <= count for p in quoted) or \
            not set(quoted) <= set(label.time_tag_words):
        return "a move needs her quoted words, and they must exist in her sentence."
    target = placement.after_segment
    if target not in view.segments or not view.is_before(target, full_id):
        return "a move needs a target step that comes earlier."
    if timeline.opinions.get(full_id) != Answer.YES:
        return "a move needs a second opinion that agrees."
    return None
