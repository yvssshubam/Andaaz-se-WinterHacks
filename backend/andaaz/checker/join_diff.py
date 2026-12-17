"""The join pass may only add links. Everything else must be identical."""

import dataclasses
from collections.abc import Iterable

from andaaz.checker.view import Issue, LabelledPart, Level, RecipeView


def join_only_added_links(
    before: Iterable[LabelledPart], after: Iterable[LabelledPart]
) -> list[Issue]:
    """Compare labels before and after the join.

    The only change allowed is linked_segment going from None to the full id of
    a segment in the recipe ("P1S4"). Run check_recipe on the result as well: it
    checks that each new link makes sense.
    """
    before, after = list(before), list(after)
    view = RecipeView(before)
    issues = []

    def failed(message: str, full_id: str | None = None):
        if full_id in view.segments:
            issues.append(view.issue("join_only_links", Level.FAILED, full_id, message))
        else:
            issues.append(Issue("join_only_links", Level.FAILED, message, full_id))

    old_parts = {part.part_number: part for part in before}
    new_parts = {part.part_number: part for part in after}
    for number in sorted(old_parts.keys() ^ new_parts.keys()):
        failed(f"part {number} is not in both versions.")
    for number in sorted(old_parts.keys() & new_parts.keys()):
        old, new = old_parts[number], new_parts[number]
        if old.segments != new.segments:
            failed(f"the words of part {number} changed.")
        old_ids = [label.segment_id for label in old.labels]
        new_ids = [label.segment_id for label in new.labels]
        if old_ids != new_ids:
            changed = sorted(set(old_ids) ^ set(new_ids)) or ["their order or number"]
            failed(f"the labels of part {number} changed: {', '.join(changed)}.")
            continue
        for old_label, new_label in zip(old.labels, new.labels, strict=True):
            full_id = old.full_id(old_label.segment_id)
            for field in dataclasses.fields(old_label):
                was = getattr(old_label, field.name)
                now = getattr(new_label, field.name)
                if was == now:
                    continue
                if field.name != "linked_segment" or was is not None:
                    failed(f"{field.name} changed from {was} to {now}.", full_id)
                elif now not in view.segments or now == full_id:
                    failed(f"the new link {now} is not another segment.", full_id)
    return issues
