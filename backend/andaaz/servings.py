"""Servings: scaled only relatively ("make 2x") unless she stated a base number.

The base comes from her words ("4 logon ke liye", "do cup ke liye") or from the tap at
upload. Two different numbers, a range or a "nahi" leave no base. Her own amount always
stays next to the scaled one. A pinch or a handful never becomes a fraction, and every
sensitive line asks the learner to add slowly and taste.
"""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor

from andaaz.contracts import AmountReading, ReadingStatus, UnitKind
from andaaz.rules import labeller_words as words
from andaaz.rules.sensitive_words import DRINK_WORDS
from andaaz.view import RecipeView

CUPS = frozenset({"cup", "glass"})
KE = frozenset({"के", "ke"})
ADD_SLOWLY = "Small but important: add slowly, taste first."
SCALES = frozenset({UnitKind.VESSEL, UnitKind.REAL, UnitKind.PACKET, UnitKind.COUNT,
                    UnitKind.NOT_STATED, UnitKind.LENGTH})
WHOLE_ONLY = frozenset({UnitKind.PINCH, UnitKind.HANDFUL})


@dataclass(frozen=True)
class Servings:
    """One "... ke liye" in her words."""

    segment_id: str
    low: Fraction
    high: Fraction
    unit: str  # "people", "cup" or "glass"


def stated_servings(view: RecipeView) -> list[Servings]:
    """Read from her words, also in lines the labeller did not place."""
    found = []
    for full_id in view.ids:
        keys = view.keys(full_id)
        if set(keys) & words.NEGATION:
            continue
        for reading in view.readings(full_id):
            if reading.status is ReadingStatus.PARSED and _is_for(reading, keys):
                found.append(Servings(full_id, reading.low, reading.high, reading.unit))
    return found


def _is_for(reading: AmountReading, keys: list[str]) -> bool:
    """ "4 logon ke liye", "do cup ke liye", "do cup chai ke liye", but never "do cup
    aate ke liye": that is a measure of flour."""
    after = keys[reading.positions[-1]:]
    if reading.unit in CUPS:
        after = after[1:] if after and after[0] in DRINK_WORDS else after
    elif reading.unit_kind is not UnitKind.PEOPLE:
        return False
    return len(after) >= 2 and after[0] in KE and after[1] in words.FOR


def base_servings(view: RecipeView, tapped: int | None = None) -> Servings | None:
    """The one number she stated, or None: then only relative scaling is honest."""
    stated = {(s.low, s.high, s.unit) for s in stated_servings(view)}
    if tapped is not None:
        stated.add((Fraction(tapped), Fraction(tapped), "people"))
    if len(stated) != 1:
        return None
    low, high, unit = next(iter(stated))
    return Servings("", low, high, unit) if low == high and low > 0 else None


def factor_for(base: Servings | None, wanted: int) -> Fraction:
    """ "For 6" needs her base number. Without one, the card offers 2x only."""
    if base is None:
        raise ValueError("she stated no single base number, so this recipe scales only relatively")
    if wanted <= 0:
        raise ValueError("servings must be more than zero")
    return Fraction(wanted) / base.low


@dataclass(frozen=True)
class ScaledAmount:
    her_words: str | None  # always shown as well
    low: Fraction | None = None  # None: nothing to scale (no amount, or an unclear one)
    high: Fraction | None = None
    unit: str | None = None
    less_than_one: bool = False  # "less than 1 chutki"
    note: str | None = None

    def __post_init__(self):
        if self.unit in {"pinch", "handful"} and self.low is not None and (
            self.low.denominator != 1 or self.high.denominator != 1
        ):
            raise ValueError("a pinch or a handful is never shown as a fraction")


def scaled(
    amount: AmountReading | None, her_words: str | None, factor: Fraction, sensitive: bool = False
) -> ScaledAmount:
    if factor <= 0:
        raise ValueError("a recipe scales by more than zero")
    note = ADD_SLOWLY if sensitive and factor != 1 else None
    if amount is None or amount.status is not ReadingStatus.PARSED or \
            amount.unit_kind not in SCALES | WHOLE_ONLY:
        return ScaledAmount(her_words, note=note)
    low, high = amount.low * factor, amount.high * factor
    if amount.unit_kind in WHOLE_ONLY:
        if high < 1:
            return ScaledAmount(her_words, unit=amount.unit, less_than_one=True, note=note)
        low, high = Fraction(max(1, floor(low))), Fraction(ceil(high))
    return ScaledAmount(her_words, low, high, amount.unit, note=note)
