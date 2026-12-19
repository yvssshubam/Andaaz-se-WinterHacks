"""Amounts the number parser can read, but which Transcribe probably heard wrong.

Live run 1 (2026-12-19): "सवा चम्मच जीरा" was written as "12 चम्मच", and "पाव कटोरी" and "पाव
चम्मच" as "1". The confidence Transcribe gives does not tell these from right ones. A doubted
amount loses its value here, in the one place every reader takes amounts from, so no line,
gram or scaled amount can use it. Only a question to the cook brings a value back.

An amount she took back herself ("नहीं नहीं 2.5 नहीं") is no amount at all, and nobody asks
about it: a "yes, I said that" would have put it back into the recipe.
"""

import re
from dataclasses import replace

from andaaz.contracts import AmountReading, ReadingStatus, SegmentType
from andaaz.numbers import is_taken_back, read_amounts
from andaaz.rules import number_words as numbers
from andaaz.rules.spice_words import MOST_SPOONS_OF_SPICE, is_spice_or_salt
from andaaz.text import match_key

TOO_MUCH_SPICE = "too_much_spice"
TAKEN_BACK = "taken_back"
DIGIT_ONE = "digit_one"  # Transcribe writes a clear "ek" as a word, and a lost "paav" as 1

# "1", or "1" glued to its unit ("1चम्मच"), but not "12", "1/2" or "1.5"
STARTS_WITH_ONE = re.compile(r"1(?![\d./,½¼¾]).*")


def without_doubted_values(view, full_id: str, readings: list[AmountReading]) -> list[AmountReading]:
    """The same readings, with the value taken out of each one that needs her answer."""
    checked = []
    for reading in readings:
        if is_taken_back(view.words(full_id), reading):
            reading = AmountReading(ReadingStatus.NOT_AMOUNT, reading.positions, reason=TAKEN_BACK)
        elif reason := _reason_to_doubt(view, full_id, reading):
            reading = replace(reading, status=ReadingStatus.SUSPECT, low=None, high=None,
                              reason=reason)
        checked.append(reading)
    return checked


def amounts_taken_back(words: list[str]) -> list[AmountReading]:
    """The amounts in this line that she says are not it, as the parser reads them."""
    return [reading for reading in read_amounts(words) if is_taken_back(words, reading)]


def _reason_to_doubt(view, full_id: str, reading: AmountReading) -> str | None:
    if reading.status is not ReadingStatus.PARSED or reading.unit not in numbers.HOUSEHOLD_UNITS:
        return None
    label = view.trusted.get(full_id)
    if label is not None and label.type is SegmentType.SIZE_STATEMENT:
        return None  # "1 katori 200 ml ki hoti hai" names her utensil, it puts nothing in
    if reading.unit == "spoon" and reading.high > MOST_SPOONS_OF_SPICE and \
            any(is_spice_or_salt(name) for name in _names_for(view, full_id, reading)):
        return TOO_MUCH_SPICE
    first_word = match_key(view.words(full_id)[reading.positions[0] - 1])
    if reading.low == reading.high == 1 and STARTS_WITH_ONE.fullmatch(first_word):
        return DIGIT_ONE
    return None


def _names_for(view, full_id: str, reading: AmountReading) -> list[frozenset[str]]:
    """The ingredients this amount is for. "Nahi nahi, 12 chammach" names none, so it takes
    them from the line it corrects. A line nobody placed is judged by all its words."""
    label = view.trusted.get(full_id)
    if label is None:
        return [frozenset(view.keys(full_id))]
    items = [item for item in label.items if set(item.amount_words) & set(reading.positions)]
    names = [view.ingredient(full_id, item.ingredient_words) for item in items
             if item.ingredient_words]
    seen = {full_id}
    while not names and label is not None and label.type is SegmentType.CORRECTION:
        full_id = view.link(full_id)
        if full_id is None or full_id in seen:
            break
        seen.add(full_id)
        label = view.trusted.get(full_id)
        names = [view.ingredient(full_id, item.ingredient_words)
                 for item in (label.items if label else ()) if item.ingredient_words]
    return names
