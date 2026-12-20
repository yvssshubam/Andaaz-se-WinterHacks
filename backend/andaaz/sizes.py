"""Sizes of her utensils, and which lines they may be used for.

A size is unknown until she says it, measures it (AR), answers a question, or her hand
measures it against a katori of known size. It never comes from a typical value: a size
with any other source is refused.

"Ek katori chawal matlab 200 gram" is saved as her own estimate, so as a range, and for
that food only. With no food named it is saved and she is asked which food she meant:
grams are never quietly read as ml. The line is
labelled size_statement: it says something about her utensil and adds nothing.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from andaaz.contracts import (
    WEIGHED_BY_HER,
    AmountReading,
    Fill,
    ReadingStatus,
    SegmentType,
    SizeState,
    UnitKind,
    UtensilSize,
)
from andaaz.corrections import may_be_corrected
from andaaz.numbers import read_amounts
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules import size_words
from andaaz.rules.weight_per_ml import food_named, plain_name
from andaaz.text import match_key
from andaaz.view import RecipeView

SIZE_SOURCES = frozenset({"her_words", "ar_capture", "palm_ratio", "her_answer", WEIGHED_BY_HER})
SIZED = frozenset({SizeState.SAID_BY_COOK, SizeState.APPROXIMATE})
# Her real units, in the measure a size is stored in
MEASURES = {"gram": ("gram", 1), "kilo": ("gram", 1000), "ml": ("ml", 1), "litre": ("ml", 1000)}
# Words that change nothing: "meri ek katori matlab 200 gram hoti hai"
AROUND = words.FUNCTION_WORDS | words.COPULA | words.HO | size_words.IGNORED
# With one of these the line is not a plain statement about this one utensil
NOT_PLAIN = (
    words.NEGATION | words.HEDGES | words.GESTURE_AMOUNTS | words.SECOND_PAN | words.IF
    | numbers.COOKWARE | numbers.CORRECTIONS
)
MOST_FOOD_WORDS = 4
SIZE_OF = frozenset(map(match_key, ("का", "की", "के", "ka", "ki", "ke")))  # "200 ml ki"


@dataclass(frozen=True)
class UtensilLink:
    """One of her utensils behind an amount ("do katori" is K1). Only a confirmed link
    may lead to grams: her tap, or her own words."""

    unit: str  # the unit it measures: "katori", "spoon"
    size: UtensilSize
    confirmed: bool = False
    food: frozenset[str] | None = None  # a gram size holds for this food only
    fill: Fill = Fill.UNKNOWN  # how full it was when she gave a gram size
    stated: Fraction | None = None  # her number, only for "same as your 200 g katori?"

    def __post_init__(self):
        if self.size.state in SIZED and self.size.source not in SIZE_SOURCES:
            raise ValueError(f"a size cannot come from {self.size.source!r}")
        if self.size.source == WEIGHED_BY_HER and not self.food:
            raise ValueError("a weighed katori is good for the weighed food only")


@dataclass(frozen=True)
class SaidSize:
    segment_id: str
    unit: str
    unit_size: str | None  # "small" in "chhoti katori"
    size: UtensilSize
    food: frozenset[str] | None
    fill: Fill = Fill.UNKNOWN
    stated: Fraction = Fraction(0)  # her number, only to pre-fill her own question
    usual: bool = False  # "hoti hai", "aata hai"
    in_doubt: bool = False  # "sorry, 250 gram" came after it: not used until she settles it

    @property
    def needs_food(self) -> bool:
        return self.size.measure == "gram" and self.food is None


@dataclass(frozen=True)
class SizeStatement:
    """What code reads in "ek katori chawal matlab 200 gram"."""

    utensil: AmountReading
    weight: AmountReading
    food_words: tuple[int, ...]  # positions; empty when she named none, or it is not clear
    usual: bool  # "hoti hai", "aata hai": plainly about her utensil, not an add


def read_statement(said: Sequence[str]) -> SizeStatement | None:
    """One utensil, one real weight or volume, and at most the food. Anything else (an
    action, a guess, a third number, a "standard" katori) is not a size statement: "ek
    katori chawal daalo matlab 200 gram" adds rice, and must not be lost as a remark."""
    keys = [match_key(word) for word in said]
    if set(keys) & (NOT_PLAIN | size_words.NOT_HERS) or size_words.says_not_sure(said):
        return None
    readings = read_amounts(said)
    amounts = [r for r in readings if r.status is not ReadingStatus.NOT_AMOUNT]
    if len(amounts) == 2:
        if set(keys) & size_words.MEANS:
            return _counted_statement(keys, *amounts)
        return _one_katori_statement(keys, *amounts)
    if len(readings) == 1 and amounts:
        return _uncounted_statement(keys, amounts[0])
    return None


def _counted_statement(
    keys: list[str], utensil: AmountReading, weight: AmountReading
) -> SizeStatement | None:
    """ "Ek katori chawal matlab 200 gram"."""
    means = [position for position, key in enumerate(keys, start=1) if key in size_words.MEANS]
    if len(means) != 1 or not _one_number(utensil) or not _is_weight(weight) or \
            not (utensil.unit_kind is UnitKind.VESSEL or utensil.unit == "cup") or \
            not utensil.positions[-1] < means[0] < weight.positions[0]:
        return None
    return _statement(keys, utensil, weight, {*utensil.positions, *weight.positions, *means})


def _one_katori_statement(
    keys: list[str], utensil: AmountReading, weight: AmountReading
) -> SizeStatement | None:
    """ "Ek katori 200 ml ki hoti hai". Only for "ek" or 1: "do katori 400 ml ki" goes to
    her, and so does a line without "hoti hai", which may be an amount."""
    first, last = weight.positions[0], weight.positions[-1]
    if keys[utensil.positions[0] - 1] not in size_words.ONE or not _one_number(utensil) or \
            utensil.low != 1 or not _is_weight(weight) or \
            not (utensil.unit_kind is UnitKind.VESSEL or utensil.unit == "cup") or \
            utensil.positions[-1] + 1 != first or \
            not set(keys[last:]) & size_words.USUALLY or set(keys) & size_words.HOLDS or \
            not all(key in AROUND for key in keys[:utensil.positions[0] - 1]):
        return None
    return _statement(keys, utensil, weight, {*utensil.positions, *weight.positions})


def _uncounted_statement(keys: list[str], weight: AmountReading) -> SizeStatement | None:
    """No number before "katori", so it must be plain that she means one of hers:
    1. "meri katori [matlab] 200 ml [ki] hoti hai"
    2. "200 ml ki katori", when that is the whole line
    3. "meri katori mein 200 gram chawal aata hai"
    Bare "katori matlab 400 gram" may have lost its number ("do"), so it goes to her."""
    units = [position for position, key in enumerate(keys, start=1)
             if key in numbers.UNITS and position not in weight.positions]
    if len(units) != 1 or not _is_weight(weight):
        return None
    (unit_at,), first, last = units, weight.positions[0], weight.positions[-1]
    utensil = _one_of(keys, unit_at)
    if utensil is None:
        return None
    used = {*utensil.positions, *weight.positions}
    said = set(keys)
    if unit_at > last:
        others = [key for position, key in enumerate(keys, start=1) if position not in used]
        whole_line = keys[last] in SIZE_OF and utensil.positions[0] == last + 2 and \
            all(key in AROUND for key in others)
        return _statement(keys, utensil, weight, used) if whole_line else None

    before = [key for position, key in enumerate(keys, start=1) if position < utensil.positions[0]]
    between = tuple(keys[unit_at:first - 1])
    if not all(key in AROUND for key in before):
        return None  # "baazaar ki katori": not plainly hers
    if len(between) == 1 and between[0] in numbers.INSIDE:
        fits = bool(said & size_words.HOLDS)
    elif between == () or (len(between) == 1 and between[0] in size_words.MEANS):
        linked = between or keys[last:last + 1] and keys[last] in SIZE_OF or \
            said & size_words.USUALLY
        fits = bool(linked and said & size_words.IGNORED) and not said & size_words.HOLDS
    else:
        fits = False
    if not fits:
        return None
    return _statement(keys, utensil, weight, used | set(range(unit_at, first)))


def _one_of(keys: list[str], unit_at: int) -> AmountReading | None:
    """ "Meri (chhoti) katori": one of it. A utensil only, never a pinch or a packet."""
    unit = numbers.UNITS[keys[unit_at - 1]]
    kind = numbers.UNIT_KINDS[unit]
    if not (kind == UnitKind.VESSEL or unit == "cup"):
        return None
    size = numbers.UNIT_SIZES.get(keys[unit_at - 2]) if unit_at > 1 else None
    positions = (unit_at - 1, unit_at) if size else (unit_at,)
    return AmountReading(ReadingStatus.PARSED, positions, Fraction(1), Fraction(1), unit,
                         UnitKind(kind), size)


def _statement(keys, utensil, weight, used: set[int]) -> SizeStatement | None:
    rest = {position: key for position, key in enumerate(keys, start=1) if position not in used}
    if any((key in numbers.VERBS or numbers.is_command(key)) and key not in size_words.HOLDS
           for key in rest.values()):
        return None
    food = tuple(position for position, key in rest.items()
                 if key not in AROUND | size_words.HOLDS)
    if food and keys[0] in numbers.AND:
        return None  # "aur ek katori chawal, matlab 200 gram" may carry on the add before it
    return SizeStatement(utensil, weight, food if _one_name(keys, food) else (),
                         bool(set(keys) & (size_words.USUALLY | size_words.HOLDS)))


def _is_weight(reading: AmountReading) -> bool:
    return _one_number(reading) and reading.unit in MEASURES


def _one_name(keys: list[str], food: tuple[int, ...]) -> bool:
    """One run of words, with only "ka, ke, ki" inside it ("chawal ka aata")."""
    return len(food) <= MOST_FOOD_WORDS and all(
        keys[between - 1] in numbers.KA
        for first, second in pairwise(food) for between in range(first + 1, second)
    )


def water_guess(said: SaidSize) -> str:
    """Pre-fills "which food?" for a size in grams alone: 200 gram of water is 200 ml.
    Only her tap makes it ml."""
    return f"{plain_number(said.stated)} ml water?"


def said_sizes(view: RecipeView) -> list[SaidSize]:
    """Her size statements, read by code from lines labelled as one."""
    found = []
    for full_id in view.ids:
        label = view.trusted.get(full_id)
        if label is None or label.type is not SegmentType.SIZE_STATEMENT:
            continue
        statement = read_statement(view.words(full_id))
        if statement:  # when there is none, the checker fails the label
            found.append(_said_size(view, full_id, statement))
    return found


def _said_size(view: RecipeView, full_id: str, statement: SizeStatement) -> SaidSize:
    utensil, weight = statement.utensil, statement.weight
    measure, times = MEASURES[weight.unit]
    each = weight.low * times / utensil.low
    return SaidSize(full_id, utensil.unit, utensil.unit_size,
                    UtensilSize.said(each, measure),
                    _known_food(view, full_id, statement.food_words), utensil.fill,
                    stated=each, usual=statement.usual,
                    in_doubt=may_be_corrected(view, full_id))


def _known_food(view: RecipeView, full_id: str, positions: tuple[int, ...]) -> frozenset[str] | None:
    """A food in the weight table or named in this recipe. "Steel wali" is neither, so
    she is asked which food she meant."""
    if not positions:
        return None
    name = plain_name(view.ingredient(full_id, positions))
    named = {plain_name(view.ingredient(other, item.ingredient_words))
             for other, _, label in view.labelled() for item in label.items
             if item.ingredient_words}
    return name if name in named or food_named(name) else None


def _one_number(reading: AmountReading) -> bool:
    return reading.status is ReadingStatus.PARSED and reading.low == reading.high > 0


def link_from_her_words(
    view: RecipeView, sizes: Iterable[SaidSize], amount: AmountReading, food: frozenset[str] | None
) -> UtensilLink | None:
    """Her statement about "ek katori" holds for this line only when she uses one katori:
    the same size word everywhere, no "doosri katori", and one number for this food."""
    fits = [said for said in sizes if said.unit == amount.unit and not said.needs_food
            and not said.in_doubt and (said.size.measure == "ml" or said.food == food)]
    if len({(said.size, said.unit_size) for said in fits}) != 1:
        return None
    said = fits[0]
    if said.unit_size != amount.unit_size or not one_utensil(view, amount.unit):
        return None
    return UtensilLink(said.unit, said.size, True, said.food, said.fill, said.stated)


def one_utensil(view: RecipeView, unit: str) -> bool:
    """She uses one katori in this recipe: one size word, and no "doosri katori"."""
    kinds = set()
    for full_id in view.ids:
        keys = view.keys(full_id)
        for reading in view.readings(full_id):
            if reading.unit == unit:
                kinds.add(reading.unit_size)
        for index, key in enumerate(keys[1:], start=1):
            if numbers.UNITS.get(key) == unit and keys[index - 1] in words.SECOND_PAN:
                return False
    return len(kinds) <= 1


def size_text(size: UtensilSize) -> str:
    """The state, always shown: unknown, said by her, or approximate."""
    if size.state not in SIZED:
        return "size unknown"
    text = f"about {plain_number(size.low)} to {plain_number(size.high)} {size.measure}"
    if size.source == WEIGHED_BY_HER:
        return f"{text}, weighed by her"
    return f"{text}, said by her" if size.state is SizeState.SAID_BY_COOK else text


def plain_number(value: Fraction) -> str:
    return str(value) if value.denominator == 1 else f"{float(value):.1f}"
