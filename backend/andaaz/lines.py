"""Builds the recipe lines (LINE# items) from labels that passed the checker.

A label points at her words, and this module reads them. One line per item (a segment
with two ingredients gives two), or one line for a segment with no items. Every line
keeps her whole sentence exactly as recorded, her amount words exactly, and her prep
words ("कटे टमाटर": the participle said right before the name) next to the ingredient,
never inside its name.
"""

from collections.abc import Iterable
from dataclasses import replace

from andaaz.amount_answers import AMOUNT_UNCLEAR, amount_in, answer_for_card
from andaaz.conditions import condition_before
from andaaz.contracts import (
    AmountReading,
    Label,
    LabelItem,
    Line,
    ReadingStatus,
    Segment,
    SegmentType,
)
from andaaz.corrections import ItemId, first_version, versions
from andaaz.view import CheckSettings, LabelledPart, RecipeView

# LINE# sort keys are 4 digits wide. Part 1 owns 1001 to 1999, part 2 owns 2001 to 2999,
# so parts that run in parallel can never write the same key. S10 may renumber after
# the join, in recipe order.
LINES_PER_PART = 1000
MAX_PART_NUMBER = 9


class ReplacedLine(ValueError):
    """A line she corrected was about to be shown. The learner could add it twice."""


def lines_for_card(lines: Iterable[Line]) -> list[Line]:
    """The lines a card may show, in recipe order. Her final amount stands where the
    ingredient was first said; the amount it replaced stays in her history only."""
    lines = list(lines)
    final = {line.replaced_by for line in lines} - {None}
    by_number = {line.line_number: line for line in lines}
    shown = []
    for line in lines:
        if line.replaced_by is None:
            if line.line_number not in final:
                shown.append(line)
        elif line.type is not SegmentType.CORRECTION:  # the first version, not a step of a chain
            shown.append(by_number[line.replaced_by])
    return shown


def amount_for_card(line: Line) -> str | None:
    """Her amount as the recipe card may show it. A suspected misheard amount ("35 katori"),
    or one she said was not hers, shows "amount unclear" with her clip until she gives the
    real one, also when she skips the question. Her words stay stored on the line. A replaced
    line raises: use lines_for_card."""
    if line.replaced_by is not None:
        raise ReplacedLine(f"line {line.line_number} was corrected in line {line.replaced_by}")
    if line.amount_answer is not None:
        return line.amount_answer
    if line.amount is not None and line.amount.status is ReadingStatus.SUSPECT:
        return AMOUNT_UNCLEAR
    return line.amount_text


def amount_to_scale(line: Line) -> AmountReading | None:
    """The amount for servings.scaled: the one she gave, never a heard one she said no to."""
    return line.amount if line.amount_answer is None else amount_in(line.amount_answer)


class TooManyLines(ValueError):
    pass


def build_lines(
    parts: Iterable[LabelledPart], settings: CheckSettings | None = None
) -> list[Line]:
    """Lines for every labelled segment, in recipe order. settings: her answers so far."""
    view = RecipeView(parts, settings)
    counts: dict[int, int] = {}
    lines: list[Line] = []
    item_ids: list[ItemId] = []
    for full_id in sorted(view.trusted, key=view.index):
        segment, label = view.segments[full_id], view.trusted[full_id]
        for index, item in enumerate(label.items or (None,)):
            number = _next_number(counts, segment.part_number)
            lines.append(_one_line(view, number, full_id, segment, label, item))
            item_ids.append((full_id, index))
    return _mark_replaced(view, lines, item_ids)


def _mark_replaced(view: RecipeView, lines: list[Line], item_ids: list[ItemId]) -> list[Line]:
    found = versions(view)
    number_of = {item: line.line_number for item, line in zip(item_ids, lines, strict=True)}
    return [line if found.is_current(item)
            else replace(line, replaced_by=number_of[found.current(item)])
            for item, line in zip(item_ids, lines, strict=True)]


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
    line = Line(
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
        only_if=condition_before(view, full_id),
    )
    return replace(line, amount_answer=answer_for_card(view, line))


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
