"""Heard right: amounts Transcribe may have misheard go back to the cook."""

from collections.abc import Iterable

from andaaz.amount_answers import (
    DID_YOU_SAY_THIS,
    answer_key,
    guess_for,
    her_answer,
    is_denied,
    is_settled,
)
from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import AmountReading, ReadingStatus, SegmentType
from andaaz.rules import number_words as numbers


def unclear_numbers(view: RecipeView) -> Iterable[Issue]:
    """Numbers the parser would not settle, and heard amounts she said no to. They have no
    value, only her clip, and stay a question until she gives the amount.

    A suggestion ("35 katori" may be saadhe teen) can pre-fill the question. It
    never replaces anything.
    """
    for full_id in view.ids:
        for reading in view.readings(full_id):
            if is_settled(view, full_id, reading):
                continue
            if is_denied(view, full_id, reading):
                yield _did_she_say(view, full_id, reading, None, "She said it was another amount.")
            elif reading.status is ReadingStatus.SUSPECT:
                yield _did_she_say(view, full_id, reading, guess_for(view, full_id, reading),
                                   f"Check this word ({reading.reason}).")
            elif reading.status is ReadingStatus.UNPARSED:
                yield view.issue("unclear_amount", Level.QUESTION, full_id,
                                 f"The amount is not certain ({reading.reason}).",
                                 reading.positions,
                                 words={"amount": view.said(full_id, reading.positions)},
                                 answer_to=answer_key(full_id, reading.positions))


def _did_she_say(view: RecipeView, full_id: str, reading: AmountReading, guess: str | None,
                 reason: str) -> Issue:
    """With a guess, "did you say this?". Without one, she says how much it was."""
    return view.issue("misheard_amount", Level.QUESTION, full_id, reason, reading.positions,
                      reading.suggested_words if guess else None,
                      choices=DID_YOU_SAY_THIS if guess else (),
                      variant="guess" if guess else "",
                      words={"guess": guess, "thing": _thing(view, full_id, reading)},
                      answer_to=answer_key(full_id, reading.positions))


def _thing(view: RecipeView, full_id: str, reading: AmountReading) -> str:
    """The ingredient this amount is for, or her whole sentence when no label says."""
    label = view.trusted.get(full_id)
    for item in label.items if label else ():
        if item.ingredient_words and set(item.amount_words) & set(reading.positions):
            return view.said(full_id, item.ingredient_words)
    return f'"{view.segments[full_id].text}"'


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
            if her_answer(view, full_id, reading.positions):
                continue  # confirmed, or asked about in unclear_numbers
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
                             full_id, "Check this word: Transcribe was unsure.", unsure,
                             choices=DID_YOU_SAY_THIS if matters else (),
                             words={"amount": view.said(full_id, reading.positions)},
                             answer_to=answer_key(full_id, reading.positions) if matters else None)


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
                             full_id, "This word may be a misheard amount.", (index + 1,),
                             words={"word": segment.words[index].text})


def labeller_was_unsure(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.unsure:
            yield view.issue("labeller_unsure", Level.QUESTION, full_id,
                             "The labeller could not tell what this line means.",
                             words={"her_words": view.segments[full_id].text})


def lines_nobody_placed(view: RecipeView) -> Iterable[Issue]:
    """Lines neither the rules nor the model could place, and that may hold something for the
    pan. One question each, unless an amount in the line is asked about already."""
    for full_id in view.ids:
        if full_id not in view.settings.ask_about or full_id in view.labels:
            continue
        if any(reading.status in {ReadingStatus.SUSPECT, ReadingStatus.UNPARSED}
               and not is_settled(view, full_id, reading) for reading in view.readings(full_id)):
            continue
        yield view.issue("labeller_unsure", Level.QUESTION, full_id,
                         "Nobody could place this line, and it may hold an ingredient.",
                         words={"her_words": view.segments[full_id].text})
