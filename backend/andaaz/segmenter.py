"""Cuts a part's transcript into numbered segments S1, S2...

Cuts come from the pauses between words, never from Transcribe's punctuation.
Pauses alone are not enough: "dedh chammach do teen hari mirch" has only 0.05 s
before "do teen", so a new amount or a correction right after a finished amount
also starts a segment.
"""

from collections.abc import Sequence
from itertools import pairwise

from andaaz.contracts import AmountReading, ReadingStatus, Segment, UnitKind, Word
from andaaz.numbers import read_amounts
from andaaz.rules import number_words as table
from andaaz.text import match_key

PAUSE_S = 0.15
# A shorter pause than this never separates a number from its unit, or an
# opening word ("arre", "chalo", "sorry") from the sentence it opens.
HESITATION_S = 0.6
OPENING_WORDS = table.OPENERS | table.CORRECTIONS | table.NAHI


def segment_words(
    words: Sequence[Word], part_number: int = 1, pause_s: float = PAUSE_S
) -> list[Segment]:
    if not words:
        return []
    keys = [match_key(word.text) for word in words]
    amounts = [
        reading
        for reading in read_amounts([word.text for word in words])
        if reading.status in {ReadingStatus.PARSED, ReadingStatus.SUSPECT}
    ]
    inside_amount = {index for reading in amounts for index in reading.positions[:-1]}
    new_amounts = _starts_right_after_another(amounts)

    segments = []
    first = 0
    for index in range(1, len(words) + 1):
        if index < len(words):
            gap = round(words[index].start - words[index - 1].end, 3)
            only_openers = all(key in OPENING_WORDS for key in keys[first:index])
            # index is also the 1-based position of the word before this gap
            held = gap < HESITATION_S and (index in inside_amount or only_openers)
            corrects = _starts_correction(keys, index) and any(
                first < reading.positions[-1] <= index for reading in amounts
            )
            cut = (gap >= pause_s and not held) or index + 1 in new_amounts or corrects
            if not cut:
                continue
        segments.append(
            Segment(
                part_number=part_number,
                number=len(segments) + 1,
                first_word=first + 1,
                words=tuple(words[first:index]),
            )
        )
        first = index
    return segments


def _starts_right_after_another(amounts: list[AmountReading]) -> set[int]:
    """Positions where an amount directly follows one that already has its unit."""
    return {
        second.positions[0]
        for first, second in pairwise(amounts)
        if first.unit_kind not in {UnitKind.COUNT, UnitKind.NOT_STATED}
        and second.positions[0] == first.positions[-1] + 1
    }


def _starts_correction(keys: list[str], index: int) -> bool:
    """ "Sorry..." or "nahi nahi...", but not the "nahi nahi" inside "sorry nahi nahi"."""
    if keys[index] in table.CORRECTIONS:
        return True
    doubled_nahi = keys[index] in table.NAHI and keys[index + 1 : index + 2] == [keys[index]]
    return doubled_nahi and keys[index - 1] not in table.CORRECTIONS
