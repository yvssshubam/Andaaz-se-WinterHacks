"""Nothing dropped: every segment has one label and every number word is used."""

from collections import Counter
from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import Label, ReadingStatus, SegmentType, UnitKind
from andaaz.sizes import read_statement


def every_segment_has_one_label(view: RecipeView) -> Iterable[Issue]:
    for part in view.parts:
        counts = Counter(part.full_id(label.segment_id) for label in part.labels)
        known = {segment.full_id for segment in part.segments}
        for full_id in known - set(counts):
            yield view.issue("one_label_each", Level.FAILED, full_id, "this segment has no label.")
        for full_id, count in counts.items():
            if full_id not in known:
                yield Issue("one_label_each", Level.FAILED, f"there is no segment {full_id}.")
            elif count > 1:
                yield view.issue("one_label_each", Level.FAILED, full_id,
                                 f"this segment has {count} labels. Give exactly one.")


def every_number_is_used(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        used = _used_words(label, _size_words(view, full_id, label))
        for reading in view.readings(full_id):
            if reading.status is not ReadingStatus.PARSED:
                continue  # grammar, or already a question from heard.py
            if set(reading.positions) & used:
                continue
            if not reading.is_ingredient_amount:
                # The number stays in her sentence, and code reads it from there
                if (
                    label.type not in {SegmentType.NOT_ABOUT_RECIPE, SegmentType.RECIPE_INFO}
                    or reading.unit_kind is UnitKind.PEOPLE
                ):
                    continue
                if reading.unit_kind is UnitKind.TIME:
                    yield view.issue("number_is_used", Level.NOTE, full_id,
                                     "a time in a line that is not about the recipe.",
                                     reading.positions)
                    continue
            yield view.issue(
                "number_is_used", Level.FAILED, full_id,
                f"words {list(reading.positions)} are a number that no item or cue points at.",
                reading.positions,
            )


def _size_words(view: RecipeView, full_id: str, label: Label) -> tuple[int, ...]:
    """ "Ek katori matlab 200 gram": code reads both numbers of a size statement."""
    if label.type is not SegmentType.SIZE_STATEMENT:
        return ()
    size = read_statement(view.words(full_id))
    return (*size.utensil.positions, *size.weight.positions) if size else ()


def _used_words(label: Label, size_words: tuple[int, ...] = ()) -> set[int]:
    used = {*label.cue_words, *label.time_tag_words, *label.vessel_words, *size_words}
    for item in label.items:
        used.update(item.amount_words)
    return used
