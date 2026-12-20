"""Which of her katoris is it, by palm ratio? (measuring doc, "Matching to her kitchen set")

| Result | When | What follows |
| --- | --- | --- |
| sure | one fits well and every other one of that kind is ruled out | linked without asking, shown, "tap to change" |
| unsure | two or more could be it, or one was never seen in her hand | one question; the nearest is pre-filled |
| no_match | every one is ruled out | one question with "another one" |

What a katori of hers looks like in her hand is learned only from clips where she said which one it
was: her tap, or a name that is its own. A match by palm ratio never teaches another one. With sizes
from AR, one learned katori is enough to know how wide the others should look.

It cannot know of a katori she never set up: one about as wide as a katori in her set looks the same.
So a sure match is still only a suggestion, and never gives grams (kitchen_set.CONFIRMED_STATES).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations, product

from andaaz.palm import PalmRatio, Range, error_between

# A sure match must use at most this share of the error allowed for it. A reading that only just fits
# is as likely a katori she never set up. PROVISIONAL, like the allowances in palm.py
FITS_WELL = 0.5
MOST_BY_ORDER = 4  # readings compared at once


class Matched(StrEnum):
    SURE = "sure"
    UNSURE = "unsure"
    NO_MATCH = "no_match"


@dataclass(frozen=True)
class KnownKatori:
    """One of her utensils of the kind she named."""

    vessel_id: str
    seen: tuple[PalmRatio, ...] = ()  # in her hand, each time she said it was this one
    width_cm: Range | None = None  # across the rim, from AR


@dataclass(frozen=True)
class PalmMatch:
    result: Matched
    vessel_id: str | None = None  # the one, or for unsure the nearest
    could_be: tuple[str, ...] = ()


def match(readings: Sequence[PalmRatio], katoris: Sequence[KnownKatori]) -> PalmMatch:
    """readings: one or more clips in which she used the same name. They must all say the same."""
    found = [_one(reading, katoris) for reading in readings]
    if not found or not katoris:
        return PalmMatch(Matched.UNSURE)
    if len(set(found)) == 1:
        return found[0]
    could_be = tuple(known.vessel_id for known in katoris
                     if any(known.vessel_id in one.could_be for one in found))
    in_all = [name for name in could_be if all(name in one.could_be for one in found)]
    return PalmMatch(Matched.UNSURE, in_all[0] if len(in_all) == 1 else None, could_be)


def _one(reading: PalmRatio, katoris: Sequence[KnownKatori]) -> PalmMatch:
    misses = {known.vessel_id: _misses(reading, known, katoris) for known in katoris}
    # Never seen and no size to go by: it can be neither picked nor ruled out
    could_be = tuple(name for name, shares in misses.items() if not shares or min(shares) <= 1)
    if not could_be:
        return PalmMatch(Matched.NO_MATCH)
    nearest = min((name for name in could_be if misses[name]), key=lambda name: min(misses[name]),
                  default=None)
    if len(could_be) == 1 and nearest and max(misses[nearest]) <= FITS_WELL:
        return PalmMatch(Matched.SURE, nearest, could_be)
    return PalmMatch(Matched.UNSURE, nearest, could_be)


def _misses(reading: PalmRatio, known: KnownKatori, katoris: Sequence[KnownKatori]) -> list[float]:
    """How far off this katori would be, as a share of the error allowed: more than 1 rules it out.
    From its own clips when there are any, else from the others through their widths."""
    if known.seen:
        return [abs(math.log(reading.middle / seen.middle)) / error_between(reading, seen)
                for seen in known.seen]
    return [_apart(reading, known, seen, other) for other in katoris for seen in other.seen
            if known.width_cm and other.width_cm]


def _apart(one: PalmRatio, its: KnownKatori, two: PalmRatio, others: KnownKatori) -> float:
    """Two clips, if the first is the katori `its` and the second the katori `others`."""
    wider, doubt = 0.0, 0.0
    if its.vessel_id != others.vessel_id:
        wider = math.log(_middle(its.width_cm) / _middle(others.width_cm))
        doubt = sum(math.log(known.width_cm.high / known.width_cm.low) / 2 for known in (its, others))
    return abs(math.log(one.middle / two.middle) - wider) / (error_between(one, two) + doubt)


def guess_by_order(readings: Sequence[PalmRatio], katoris: Sequence[KnownKatori]) -> list[str | None]:
    """Her first video, when none was ever seen in her hand: the one that looks bigger is the bigger
    one. Only a guess to pre-fill, never sure: two katoris she did not set up can be as far apart."""
    nothing = [None] * len(readings)
    if not 2 <= len(readings) <= MOST_BY_ORDER or not all(known.width_cm for known in katoris):
        return nothing
    fits = [way for way in product(katoris, repeat=len(readings))
            if all(_apart(readings[a], way[a], readings[b], way[b]) <= 1
                   for a, b in combinations(range(len(readings)), 2))]
    return [known.vessel_id for known in fits[0]] if len(fits) == 1 else nothing


def _middle(width: Range) -> float:
    return math.sqrt(width.low * width.high)
