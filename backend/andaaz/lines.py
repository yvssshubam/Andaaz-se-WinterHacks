"""Builds the recipe lines (LINE# items) from labels that passed the checker.

A label points at her words, and this module reads them. One line per item (a segment
with two ingredients gives two), or one line for a segment with no items. Every line
keeps her whole sentence exactly as recorded, her amount words exactly, and her prep
words ("कटे टमाटर": the participle said right before the name) next to the ingredient,
never inside its name.
"""

from collections.abc import Iterable

from andaaz.checker.invented import first_version
from andaaz.checker.view import LabelledPart, RecipeView
from andaaz.contracts import Label, LabelItem, Line, ReadingStatus, Segment, SegmentType

# LINE# sort keys are 4 digits wide. Part 1 owns 1001 to 1999, part 2 owns 2001 to 2999,
# so parts that run in parallel can never write the same key. S10 may renumber after
# the join, in recipe order.
LINES_PER_PART = 1000
MAX_PART_NUMBER = 9


# What the card shows for a suspected misheard amount ("35 कटोरी"), next to her clip.
# Her words stay stored on the line; the card never shows the misheard number.
AMOUNT_UNCLEAR = "amount unclear"


def amount_for_card(line: Line) -> str | None:
    """Her amount as the recipe card may show it. A suspected misheard amount shows
    "amount unclear" (with her clip) until her answer replaces the line, also when
    she skips the question."""
    if line.amount is not None and line.amount.status is ReadingStatus.SUSPECT:
        return AMOUNT_UNCLEAR
    return line.amount_text


class TooManyLines(ValueError):
    pass


def build_lines(parts: Iterable[LabelledPart]) -> list[Line]:
    """Lines for every labelled segment, in recipe order."""
    view = RecipeView(parts)
    counts: dict[int, int] = {}
    lines: list[Line] = []
    for full_id in sorted(view.trusted, key=view.index):
        segment, label = view.segments[full_id], view.trusted[full_id]
        for item in label.items or (None,):
            number = _next_number(counts, segment.part_number)
            lines.append(_one_line(view, number, full_id, segment, label, item))
    return lines


def _next_number(counts: dict[int, int], part_number: int) -> int:
    if part_number > MAX_PART_NUMBER:
        raise TooManyLines(f"line numbers have room for parts 1 to {MAX_PART_NUMBER}, not {part_number}")
    counts[part_number] = counts.get(part_number, 0) + 1
    if counts[part_number] >= LINES_PER_PART:
        raise TooManyLines(f"part {part_number} has more than {LINES_PER_PART - 1} lines")
    return part_number * LINES_PER_PART + counts[part_number]


def _one_line(
    view: RecipeView, number: int, full_id: str, segment: Segment, label: Label,
    item: LabelItem | None,
) -> Line:
    amount = view.amount(full_id, item.amount_words) if item else None
    ingredient_words = item.ingredient_words if item else ()
    prep_words = item.prep_words if item else ()
    return Line(
        line_number=number, segment_id=full_id, type=label.type,
        her_words=segment.text, start=segment.start, end=segment.end,
        ingredient=(_said(segment, ingredient_words) if ingredient_words
                    else _corrected_ingredient(view, full_id, item)),
        ingredient_words=ingredient_words,
        prep=_said(segment, prep_words) if prep_words else None,
        prep_words=prep_words,
        amount_text=_said(segment, amount.positions) if amount else None,
        amount=amount,
        time_tag=label.time_tag, cue_sense=label.cue_sense,
        vessel_event=label.vessel_event, vessel=label.vessel,
        flags=tuple(flag.value for flag in label.flags),
    )


def _said(segment: Segment, positions: tuple[int, ...]) -> str:
    return " ".join(word.text for word in segment.words_at(positions))


def _corrected_ingredient(view: RecipeView, full_id: str, item: LabelItem | None) -> str | None:
    """"Nahi nahi, teen chammach": a correction names no ingredient, so it takes the one
    from the line it corrects, but only when that line named exactly one."""
    if item is None or view.trusted[full_id].type is not SegmentType.CORRECTION:
        return None
    first = first_version(view, full_id)
    if first == full_id or first not in view.trusted:
        return None
    named = [original for original in view.trusted[first].items if original.ingredient_words]
    if len(named) != 1:
        return None
    return _said(view.segments[first], named[0].ingredient_words)
