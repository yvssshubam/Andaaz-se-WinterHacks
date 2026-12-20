"""Servings: scaled only relatively ("make 2x") unless she stated a base number.

The base comes from her words ("4 logon ke liye", "do cup ke liye") or from the tap at
upload. Two different numbers, a range, a "lagbhag" or a "nahi" leave no base. Neither does
20 or more people: 25 may well be right, but "3-4" is sometimes heard as 34, so she is asked
(recipe_info.py). Her own amount always stays next to the scaled one. A pinch or a handful
never becomes a fraction, and every sensitive line asks the learner to add slowly and taste.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil, floor

from andaaz.contracts import AmountReading, ReadingStatus, UnitKind
from andaaz.numbers import read_amounts
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules.sensitive_words import DRINK_WORDS
from andaaz.rules.size_words import is_supposing
from andaaz.text import match_key
from andaaz.view import RecipeView

# User, 2026-12-19: never refused, always asked, because a large number may be misheard
ASK_FROM = 20
CUPS = frozenset({"cup", "glass"})
KE = frozenset({"के", "ke"})
ADD_SLOWLY = "Small but important: add slowly, taste first."
SCALES = frozenset({UnitKind.VESSEL, UnitKind.REAL, UnitKind.PACKET,
                    UnitKind.NOT_STATED, UnitKind.LENGTH})
# Never a fraction: "1 to 2 cloves", never "1 1/2 cloves" (counts: user, SUI 2026-12-20)
WHOLE_ONLY = frozenset({UnitKind.PINCH, UnitKind.HANDFUL, UnitKind.DROP, UnitKind.COUNT})


@dataclass(frozen=True)
class Servings:
    """One "... ke liye" in her words."""

    segment_id: str
    low: Fraction
    high: Fraction
    unit: str  # "people", "cup" or "glass"
    her_words: str = ""  # "4 लोगों"
    doubt: str | None = None  # range, hedged, large or per_person: she is asked, nothing is set

    @property
    def choices(self) -> tuple[str, ...]:
        """What she can tap. "34" may be a "3-4" heard without its gap, so both are there."""
        if self.unit != "people":
            return (self.her_words,)
        heard = _number(self.low) if self.low == self.high else \
            f"{_number(self.low)}-{_number(self.high)}"
        first, second = divmod(int(self.low), 10)
        if self.doubt == "large" and self.low < 100 and first < second <= min(first + 2, 2 * first):
            return f"{first}-{second}", heard
        return (heard,)

    @property
    def prefilled(self) -> str | None:
        """Her own number, shown as a guess. None when there are two ways to hear it, or
        when "ek aadmi ke liye ek mutthi" may only be a rule of thumb."""
        alone = len(self.choices) == 1 and self.doubt != "per_person"
        return self.choices[0] if alone else None


def stated_servings(view: RecipeView) -> list[Servings]:
    """Read from her words, also in lines the labeller did not place."""
    found = []
    for full_id in view.ids:
        found.extend(replace(said, segment_id=full_id) for said in servings_in(view.words(full_id)))
    return found


def servings_in(said: list[str]) -> list[Servings]:
    """The same for one line. With "nahi" in it, nothing is read."""
    keys = [match_key(word) for word in said]
    if set(keys) & words.NEGATION:
        return []
    readings = read_amounts(said)
    return [Servings("", reading.low, reading.high, reading.unit,
                     " ".join(said[p - 1] for p in reading.positions),
                     _doubt(reading, said, keys, readings))
            for reading in readings
            if reading.status is ReadingStatus.PARSED and _is_for(reading, said, keys)]


def _doubt(reading, said: list[str], keys: list[str], readings) -> str | None:
    if reading.low != reading.high:
        return "range"
    if set(keys) & words.HEDGES or any(is_supposing(word) for word in said):
        return "hedged"
    if reading.unit_kind is UnitKind.PEOPLE:
        if reading.low >= ASK_FROM:
            return "large"
        if reading.low == 1 and any(other.is_ingredient_amount for other in readings):
            return "per_person"
    return None


def _is_for(reading: AmountReading, said: list[str], keys: list[str]) -> bool:
    """ "4 logon ke liye", "do cup ke liye", "do cup chai ke liye", but never "do cup
    aate ke liye": that is a measure of flour. "4 serving" needs no "ke liye"."""
    after = keys[reading.positions[-1]:]
    if reading.unit in CUPS:
        after = after[1:] if after and after[0] in DRINK_WORDS else after
    elif reading.unit_kind is not UnitKind.PEOPLE:
        return False
    elif keys[reading.positions[-1] - 1] in numbers.SERVING:
        return True
    if len(after) > 2 and after[0] in KE and is_supposing(said[-len(after) + 1]):
        after = after[2:]  # "4 logon ke aaspaas ke liye"
    return len(after) >= 2 and after[0] in KE and after[1] in words.FOR


def base_servings(view: RecipeView, tapped: int | None = None) -> Servings | None:
    """The one number she stated, or None: then only relative scaling is honest."""
    said = stated_servings(view)
    stated = {(s.low, s.high, s.unit) for s in said}
    if tapped is not None:
        stated.add((Fraction(tapped), Fraction(tapped), "people"))
    elif said and all(s.doubt for s in said):
        return None
    if len(stated) != 1:
        return None
    low, high, unit = next(iter(stated))
    if low != high or low <= 0:
        return None
    # With her words and the line they came from, or neither when she only tapped
    return next((s for s in said if not s.doubt), Servings("", low, high, unit))


def answered_servings(answer: str) -> Servings:
    """Her tap or typed number: "4", or "3-4", which stays a range and gives no base."""
    low, _, high = answer.partition("-")
    low, high = Fraction(int(low)), Fraction(int(high or low))
    if not 0 < low <= high:
        raise ValueError(f"not a number of people: {answer!r}")
    return Servings("", low, high, "people")


def _number(value: Fraction) -> str:
    return str(value) if value.denominator == 1 else f"{float(value):g}"


def factor_for(base: Servings | None, wanted: int) -> Fraction:
    """ "For 6" needs her base number. Without one, the card offers 2x only."""
    if base is None or base.low != base.high:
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
        if self.unit in {"pinch", "handful", "drop"} and self.low is not None and (
            self.low.denominator != 1 or self.high.denominator != 1
        ):
            raise ValueError("a pinch, a handful or a drop is never shown as a fraction")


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
