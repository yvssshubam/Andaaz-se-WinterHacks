"""Heard right: amounts Transcribe may have misheard go back to the cook."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import ReadingStatus, SegmentType


def unclear_numbers(view: RecipeView) -> Iterable[Issue]:
    """Numbers the parser would not settle. They have no value, only her clip.

    A suggestion ("35 katori" may be saadhe teen) can pre-fill the question. It
    never replaces anything.
    """
    for full_id in view.ids:
        for reading in view.readings(full_id):
            if reading.status is ReadingStatus.SUSPECT:
                yield view.issue("misheard_amount", Level.QUESTION, full_id,
                                 f"Check this word ({reading.reason}).", reading.positions,
                                 reading.suggested_words)
            elif reading.status is ReadingStatus.UNPARSED:
                yield view.issue("unclear_amount", Level.QUESTION, full_id,
                                 f"The amount is not certain ({reading.reason}).",
                                 reading.positions)


def low_confidence_amounts(view: RecipeView) -> Iterable[Issue]:
    """Low confidence alone is only a note. It becomes a question when a mistake
    would matter: on a correction, or on a line marked careful (sensitive)."""
    settings = view.settings
    for full_id, segment, label in view.labelled():
        pointed = {position for item in label.items for position in item.amount_words}
        for reading in view.readings(full_id):
            if not reading.is_ingredient_amount or not pointed & set(reading.positions):
                continue
            unsure = tuple(
                position for position in reading.positions
                if segment.words[position - 1].confidence < settings.low_confidence
            )
            if not unsure:
                continue
            matters = (
                label.type is SegmentType.CORRECTION or full_id in settings.careful_segments
            )
            yield view.issue("low_confidence_amount", Level.QUESTION if matters else Level.NOTE,
                             full_id, "Check this word: Transcribe was unsure.", unsure)


def labeller_was_unsure(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.unsure:
            yield view.issue("labeller_unsure", Level.QUESTION, full_id,
                             "The labeller could not tell what this line means.")
