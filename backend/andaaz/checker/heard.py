"""Heard right: amounts Transcribe may have misheard go back to the cook."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import ReadingStatus, SegmentType
from andaaz.rules import number_words as numbers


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
        if label.type is SegmentType.SIZE_STATEMENT:
            pointed = set(range(1, len(segment.words) + 1))  # it points at no words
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


def low_confidence_mix_ups(view: RecipeView) -> Iterable[Issue]:
    """ "Der", "dahi" or "seva" heard with low confidence may be a lost dedh, dhai or sawa,
    even when no amount was read there. Low confidence alone is only a note; it is a
    question on a correction or a careful line. "Thodi der", "der tak" is always time."""
    settings = view.settings
    for full_id, segment, label in view.labelled():
        keys = view.keys(full_id)
        read = {position for reading in view.readings(full_id) for position in reading.positions}
        for index, key in enumerate(keys):
            if key not in numbers.MIXED_UP_WORDS or index + 1 in read or \
                    segment.words[index].confidence >= settings.low_confidence:
                continue
            before, after = keys[index - 1] if index else None, keys[index + 1:index + 2]
            if key in numbers.DER and (before in numbers.BEFORE_DER
                                       or set(after) & numbers.AFTER_DER):
                continue
            matters = (
                label.type is SegmentType.CORRECTION or full_id in settings.careful_segments
            )
            yield view.issue("low_confidence_mix_up", Level.QUESTION if matters else Level.NOTE,
                             full_id, "This word may be a misheard amount.", (index + 1,))


def labeller_was_unsure(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.unsure:
            yield view.issue("labeller_unsure", Level.QUESTION, full_id,
                             "The labeller could not tell what this line means.")
