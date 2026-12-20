"""Grams, always approximate and always a range (measuring doc, "From size to grams").

A line gets grams only when every condition holds. Otherwise it keeps her units, with
the reason, so nothing is hidden and nothing is guessed:
- her amount was read clearly, in a utensil. Pinches, handfuls and counts never;
- it is her final amount, put in here (no list, no recap, no replaced or doubtful
  correction);
- no question on the line is open. A skipped question stays open;
- a sensitive ingredient was confirmed by her in this recipe;
- the ingredient is the plain one: not "pisi cheeni", nor rice she soaked earlier, until
  she confirms it weighs the same;
- the pan is confirmed (Kitchen.confirmed_pan), never assumed;
- her utensil is confirmed and its size is known, never a typical one;
- the food is in the weight table by its exact name.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import ceil, floor

from andaaz.amount_answers import answer_for_card
from andaaz.contracts import (
    WEIGHED_BY_HER,
    Fill,
    Line,
    ReadingStatus,
    UnitKind,
    VesselEvent,
)
from andaaz.corrections import ItemId, versions
from andaaz.fill_habit import fill_habit
from andaaz.recipe_info import SERVINGS_NOT_CLEAR, TITLE_NOT_CLEAR
from andaaz.rules.fill_factors import SHAPE_OF_UNIT, fill_range
from andaaz.rules.weight_per_ml import LIQUID, food_named, plain_name
from andaaz.sensitive import Sensitive, find
from andaaz.sizes import SIZED, UtensilLink, link_from_her_words, said_sizes
from andaaz.state import RecipeState
from andaaz.text import match_key
from andaaz.timeline import STEP_QUESTIONS, Place
from andaaz.view import Issue, Level, RecipeView

WEIGHED = "weighed by her"
# Questions about how full a utensil was. They keep the wide range; they never stop grams
FILL_NOT_SAID, SAME_FILL = "fill_not_said", "same_fill_as_her_size"
# The dish name and the servings say nothing about this line's amount either
NEVER_STOP_GRAMS = frozenset({FILL_NOT_SAID, SAME_FILL, TITLE_NOT_CLEAR, SERVINGS_NOT_CLEAR})
# Her answers to these move the ingredient or name its pan, and the state shows if it worked
SETTLED_BY_THE_STATE = frozenset({*STEP_QUESTIONS, "which_pan"})
PUT_IN_HERE = frozenset({Place.STEP, Place.MOVED, Place.ADDED_LATE})
# Washing does not change what a katori of rice or dal weighs dry
WASH_STEMS = tuple(match_key(stem) for stem in ("धो", "धुल", "dho", "wash"))


class Why(StrEnum):
    """Why a line has no grams."""

    NO_AMOUNT = "no_amount"
    PINCH_OR_HANDFUL = "pinch_or_handful"
    COUNTED = "counted"
    REAL_UNITS = "her_own_real_units"  # "200 gram" is already hers
    AMOUNT_UNCLEAR = "amount_unclear"
    HER_ANSWER = "she_gave_another_amount"  # no grams from the heard one, nor from hers yet
    SIZE_STATEMENT = "says_a_size"  # "ek katori matlab 200 gram" adds nothing
    REPLACED = "replaced_by_a_correction"
    CORRECTION_OPEN = "correction_not_settled"
    NOT_PUT_IN = "not_put_in_here"
    QUESTION_OPEN = "question_open"
    SENSITIVE = "sensitive_not_confirmed"
    PREPARED = "prepared_ingredient"
    NO_CONFIRMED_PAN = "no_confirmed_pan"
    UTENSIL = "utensil_not_confirmed"
    SIZE_UNKNOWN = "size_unknown"
    OTHER_FOOD = "size_is_for_another_food"
    OTHER_FILL = "filled_differently_from_her_size"
    FOOD_UNKNOWN = "food_not_in_the_table"


@dataclass(frozen=True)
class GramRange:
    low: Fraction
    high: Fraction
    source: str  # where the weight comes from
    approximate: bool = True

    def __post_init__(self):
        if not 0 < self.low < self.high or not self.approximate:
            raise ValueError("grams are always an approximate range")

    @property
    def shown(self) -> tuple[int, int]:
        """Rounded outward, to 10 g or to 5 g below 50 g, so the range never looks surer
        than it is. Only the two ends: there is no middle value to show."""
        return _step_down(self.low), _step_up(self.high)

    @property
    def text(self) -> str:
        low, high = self.shown
        return f"about {low} to {high} g" if low else f"up to {high} g"

    def scaled(self, factor: Fraction) -> "GramRange":
        return GramRange(self.low * factor, self.high * factor, self.source)


@dataclass(frozen=True)
class NoGrams:
    reason: Why


def _step(value: Fraction) -> int:
    return 5 if value < 50 else 10


def _step_down(value: Fraction) -> int:
    return floor(value / _step(value)) * _step(value)


def _step_up(value: Fraction) -> int:
    return ceil(value / _step(value)) * _step(value)


class GramsEngine:
    """Works out one recipe. questions: the issues of check_recipe on the same parts."""

    def __init__(self, view: RecipeView, state: RecipeState, questions: Iterable[Issue],
                 sensitive: Sensitive | None = None):
        self.view, self.state = view, state
        self.sensitive = sensitive or find(view, state.timeline)
        self.open_segments = {issue.segment_id for issue in questions
                              if issue.level is Level.QUESTION
                              and issue.rule not in NEVER_STOP_GRAMS}
        # Answered, but only in her own words: what she meant for the amount is not settled
        self.open_segments |= {
            place for kind, place, _ in (key.split("|") for key in view.settings.her_answers)
            if kind not in SETTLED_BY_THE_STATE}
        self.versions = versions(view)
        self.sizes = said_sizes(view)
        self.places = {(p.segment_id, p.item): p for p in state.timeline.placements
                       if p.item is not None}

    def for_line(self, line: Line, link: UtensilLink | None = None) -> GramRange | NoGrams:
        """link: the utensil behind this amount. Without one, only a size in her own
        words ("ek katori chawal matlab 200 gram") is looked for."""
        reason = _not_a_utensil_amount(line)
        item = self._item_of(line)
        if reason is None:
            reason = Why.NOT_PUT_IN if item is None else self._not_settled(line, item)
        if reason:
            return NoGrams(reason)
        if link is None or not link.confirmed:
            link = self.link_in_her_words(line) or link
        return self._weigh(line, self.food_of(line), link)

    def food_of(self, line: Line) -> frozenset[str] | None:
        """The ingredient of this line, or of the line it corrects."""
        item = self._item_of(line)
        return self._name_of(self.versions.original.get(item, item)) if item else None

    def link_in_her_words(self, line: Line) -> UtensilLink | None:
        name = self.food_of(line)
        return link_from_her_words(self.view, self.sizes, line.amount,
                                   plain_name(name) if name else None)

    def fill_of(self, line: Line) -> Fill:
        """The fill word she said, or else her answer to "level or heaped?". Unknown until
        one of them is there. An answer never applies to a liquid."""
        if line.amount.fill is not Fill.UNKNOWN or line.amount.unit not in SHAPE_OF_UNIT or \
                not _is_solid(self.food_of(line)):
            return line.amount.fill
        return fill_habit(self.view.settings, line.amount.unit).fill

    def fill_matters(self, line: Line) -> bool:
        """A solid she put in by the katori or spoon, with no fill word."""
        item = self._item_of(line)
        if _not_a_utensil_amount(line) or item is None or \
                line.amount.fill is not Fill.UNKNOWN or not _is_solid(self.food_of(line)):
            return False
        return self._not_settled(line, item) in {None, Why.SENSITIVE, Why.PREPARED,
                                                 Why.NO_CONFIRMED_PAN}

    def is_replaced(self, line: Line) -> bool:
        """Read from her words again, so a line saved without its mark is caught too."""
        item = self._item_of(line)
        return line.replaced_by is not None or (
            item is not None and not self.versions.is_current(item))

    def _item_of(self, line: Line) -> ItemId | None:
        label = self.view.trusted.get(line.segment_id)
        if label is None or line.amount is None:
            return None
        for index, item in enumerate(label.items):
            reading = self.view.amount(line.segment_id, item.amount_words)
            if item.ingredient_words == line.ingredient_words and reading == line.amount:
                return line.segment_id, index
        return None

    def _name_of(self, item: ItemId) -> frozenset[str] | None:
        full_id, index = item
        said = self.view.trusted[full_id].items[index].ingredient_words
        return self.view.ingredient(full_id, said) if said else None

    def _not_settled(self, line: Line, item: ItemId) -> Why | None:
        """Everything about the line itself, before any utensil is looked at."""
        original = self.versions.original.get(item, item)
        if any(said.segment_id == line.segment_id for said in self.sizes):
            return Why.SIZE_STATEMENT
        if not self.versions.is_current(item):
            return Why.REPLACED
        if answer_for_card(self.view, line) is not None:
            return Why.HER_ANSWER
        if {item, original} & self.versions.doubtful:
            return Why.CORRECTION_OPEN
        placement = self.places.get(original)
        put_in = placement is not None and placement.place in PUT_IN_HERE and (
            placement.counted or placement.place is Place.ADDED_LATE)
        # A list ("saamagri: do katori chawal") or "aata lo" puts nothing in a pan yet
        if not put_in or self.view.trusted[original[0]].vessel_event is not VesselEvent.ADD:
            return Why.NOT_PUT_IN
        if {line.segment_id, original[0]} & self.open_segments:
            return Why.QUESTION_OPEN
        name = self._name_of(original)
        if name and self.sensitive.reason_for(name) and name not in self.sensitive.confirmed:
            return Why.SENSITIVE
        if self._was_prepared(original, item, name):
            return Why.PREPARED
        if self.state.kitchen.confirmed_pan(original[0]) is None:
            return Why.NO_CONFIRMED_PAN
        return None

    def _was_prepared(self, original: ItemId, item: ItemId, name: frozenset[str] | None) -> bool:
        """ "Pisi cheeni", or rice soaked and dal ground earlier: not the plain weight."""
        if {original[0], item[0]} & self.view.settings.plain_weight_confirmed:
            return False
        if any(self.view.trusted[full_id].items[index].prep_words
               for full_id, index in (original, item)):
            return True
        return any(
            placement.name == name and placement.place in {Place.SIDE, Place.BEFORE_YOU_START}
            and not placement.counted and self._changes_weight(placement.segment_id)
            for placement in self.state.timeline.placements
        )

    def _changes_weight(self, full_id: str) -> bool:
        label = self.view.trusted[full_id]
        keys = self.view.keys(full_id)
        actions = [keys[p - 1] for p in label.action_words]
        return not (actions and actions[0].startswith(WASH_STEMS))

    def _weigh(self, line: Line, name: frozenset[str] | None, link: UtensilLink | None):
        """Interval arithmetic: her number x size x fill x weight per ml, lows together and
        highs together. The worst cases are multiplied on purpose; the user ruled out any
        narrower method. Her number is exact."""
        amount = line.amount
        if link is None or not link.confirmed or link.unit != amount.unit:
            return NoGrams(Why.UTENSIL)
        size = link.size
        if size.state not in SIZED:  # shape known, width unknown is still unknown
            return NoGrams(Why.SIZE_UNKNOWN)
        if size.measure == "gram":
            if name is None or link.food is None or plain_name(name) != link.food:
                return NoGrams(Why.OTHER_FOOD)
            if size.source != WEIGHED_BY_HER and amount.fill not in {Fill.UNKNOWN, link.fill}:
                return NoGrams(Why.OTHER_FILL)
            least, most = self._refilled(line, link)
            return GramRange(amount.low * size.low * least, amount.high * size.high * most,
                             WEIGHED if size.source == WEIGHED_BY_HER else "her words")
        food = food_named(name) if name else None
        if food is None:
            return NoGrams(Why.FOOD_UNKNOWN)
        least, most = fill_range(amount.unit, self.fill_of(line), food.kind == LIQUID)
        return GramRange(amount.low * size.low * least * food.low,
                         amount.high * size.high * most * food.high, food.source)

    def _refilled(self, line: Line, link: UtensilLink) -> tuple[Fraction, Fraction]:
        """She gave the grams of one katori, as full as it was then. Filled the same way,
        which only she can confirm, nothing changes. Otherwise either katori may be anything
        its fill words allow, so with none, from level to heaped. A weighed katori counts as
        "the same" only level to level: its width was measured for level cups only."""
        weighed = link.size.source == WEIGHED_BY_HER
        if not weighed and self.view.settings.same_fill_answers.get(line.segment_id):
            return Fraction(1), Fraction(1)
        food = food_named(link.food)
        liquid = food is not None and food.kind == LIQUID
        now = line.amount.fill if link.fill is Fill.UNKNOWN else self.fill_of(line)
        then_least, then_most = fill_range(link.unit, link.fill, liquid)
        least, most = fill_range(link.unit, now, liquid)
        return least / then_most, most / then_least


def _is_solid(name: frozenset[str] | None) -> bool:
    """In the weight table, and not a liquid. An unknown food may be a liquid (chhaachh),
    so she is not asked whether it was heaped."""
    food = food_named(name) if name else None
    return food is not None and food.kind != LIQUID


def _not_a_utensil_amount(line: Line) -> Why | None:
    amount = line.amount
    if amount is None:
        return Why.NO_AMOUNT
    if amount.unit_kind in {UnitKind.PINCH, UnitKind.HANDFUL}:
        return Why.PINCH_OR_HANDFUL
    if amount.status is not ReadingStatus.PARSED:
        return Why.AMOUNT_UNCLEAR
    if amount.unit_kind is UnitKind.REAL and amount.unit != "cup":
        return Why.REAL_UNITS
    if amount.unit not in SHAPE_OF_UNIT:
        return Why.COUNTED
    return None

