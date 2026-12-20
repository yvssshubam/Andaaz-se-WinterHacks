"""Sensitive amounts and dish context (measuring doc, "Sensitive amounts").

Fixed tables decide (rules/sensitive_words.py), never AI judgement. The whole recipe is
read, because one part may hold the salt and another the sugar. Mistakes lean towards
asking: a sweet word in a line nobody understood still counts, a savoury one does not.

One question per sensitive ingredient, on her first line that needs it. Saved answers
from her profile can save that question (same ingredient, kind of dish and amount), but
only her answer in this recipe confirms it: without one the line never gets grams.
"""

from dataclasses import dataclass, field

from andaaz.amount_answers import (
    DID_YOU_SAY_THIS,
    SAID_IT,
    amount_in,
    answer_key,
    guess_for,
    her_answer,
    waits_for_her_amount,
)
from andaaz.contracts import AmountReading, ReadingStatus, SegmentType, UnitKind
from andaaz.corrections import Versions, is_correction, versions
from andaaz.findings import without_pepper
from andaaz.rules import sensitive_words as table
from andaaz.rules.title_words import RECIPE
from andaaz.servings import stated_servings
from andaaz.text import match_key
from andaaz.timeline import Place, Timeline
from andaaz.view import RecipeView

# A correction (NONE) is asked about through the line it corrects
NOT_ASKED_AGAIN = frozenset({
    Place.RECAP, Place.MENTION, Place.PROMISE, Place.SIDE, Place.NONE,
})

YES, CHANGE_IT, SKIP = "haan, itna hi", "nahi, badlo", "skip"
# Answers that confirm nothing: the question stays open and the line gets no grams
NOT_A_YES = frozenset({"", SKIP, CHANGE_IT})


@dataclass(frozen=True)
class DishContext:
    sweet: bool
    drink: bool
    small: bool  # for 2 people or 2 cups, or fewer, in her words

    @property
    def kind(self) -> str:
        return "drink" if self.drink else "sweet" if self.sweet else "other"


@dataclass(frozen=True)
class SensitiveLine:
    segment_id: str
    item: int
    ingredient: str  # her words
    name: frozenset[str]
    reason: str  # chemistry, tiny_amount, salt or chilli
    ask: bool = False
    why_not: str | None = None  # confirmed, saved, real_amount, amount_question, same_question...
    saved_answer: str | None = None


@dataclass
class Sensitive:
    dish: DishContext
    lines: list[SensitiveLine] = field(default_factory=list)
    confirmed: frozenset[frozenset[str]] = frozenset()  # names she confirmed in this recipe

    def reason_for(self, name: frozenset[str]) -> str | None:
        return why_sensitive(name, self.dish)

    def segments(self) -> set[str]:
        return {line.segment_id for line in self.lines}


def why_sensitive(name: frozenset[str], dish: DishContext | None = None) -> str | None:
    """The fixed rules. Without a dish context, only what is sensitive in every dish."""
    is_soda_drink = name & table.SODA and name & table.SODA_DRINKS
    for reason, phrases in table.ALWAYS.items():
        if table.has_phrase(name, phrases) and not is_soda_drink:
            return reason
    if dish is None:
        return None
    if (dish.sweet or dish.drink) and table.has_phrase(name, table.SALT):
        return "salt"
    if dish.small and table.has_phrase(without_pepper(name), table.CHILLI_PHRASES):
        return "chilli"
    return None


def could_be_sensitive(name: frozenset[str]) -> bool:
    """Sensitive in at least one kind of dish. Used where the dish is not known yet (her clip, cut
    per part). It decides nothing about the recipe: the question and the card use find()."""
    return any(why_sensitive(name, dish) for dish in (
        None, DishContext(sweet=True, drink=False, small=False), DishContext(sweet=False, drink=False, small=True)))


def dish_context(view: RecipeView) -> DishContext:
    names = [view.ingredient(full_id, item.ingredient_words)
             for full_id, _, label in view.labelled() for item in label.items
             if item.ingredient_words]
    unread = [frozenset(view.keys(full_id)) for full_id in view.ids
              if full_id not in view.trusted
              or view.trusted[full_id].type is SegmentType.SIZE_STATEMENT]
    tempered = any(set(view.keys(full_id)) & table.TADKA for full_id in view.trusted)
    savoury = tempered or any(_is_savoury(name) for name in names)
    sweet = any(table.has_phrase(name, table.SWEET) for name in [*names, *unread])
    return DishContext(
        sweet=sweet and not savoury,
        drink=any(_names_a_drink(view.keys(full_id)) for full_id in view.ids),
        small=any(s.high <= table.SMALL_DISH_LIMIT for s in stated_servings(view)),
    )


def _is_savoury(name: frozenset[str]) -> bool:
    if name & table.MASALA and name & table.SWEET_MASALA:
        name = name - table.MASALA
    return table.has_phrase(without_pepper(name), table.SAVOURY)


def _names_a_drink(keys: list[str]) -> bool:
    """ "Aaj hum masala chai banayenge", "aaj ki recipe masala chai hai". Not "chai ke saath
    pakode"."""
    makes = any(key.startswith(tuple(table.MAKE_STEMS)) or key in RECIPE for key in keys)
    if not makes or not set(keys) & table.TODAY:
        return False
    for phrase in table.DRINKS:
        if not phrase <= set(keys):
            continue
        last = max(keys.index(word) for word in phrase)
        if not (len(keys) > last + 2 and set(keys[last + 1:last + 3]) <= table.WITH):
            return True
    return False


def find(view: RecipeView, timeline: Timeline) -> Sensitive:
    """Every sensitive ingredient in the recipe, and the one question each needs."""
    found = Sensitive(dish_context(view), confirmed=frozenset(
        view.ingredient_name(word) for word, answer in view.settings.sensitive_answers.items()
        if answer.strip().lower() not in NOT_A_YES))
    replaced = versions(view)
    groups: dict[frozenset[str], list[tuple[str, int, str]]] = {}
    elsewhere: dict[frozenset[str], tuple[str, int, str]] = {}
    for placement in timeline.placements:
        if placement.name is None or placement.item is None or \
                found.reason_for(placement.name) is None:
            continue
        here = (placement.segment_id, placement.item, placement.ingredient)
        if placement.place in NOT_ASKED_AGAIN:
            elsewhere.setdefault(placement.name, here)
        else:
            groups.setdefault(placement.name, []).append(here)
    for name, lines in groups.items():
        found.lines.extend(_lines_of(view, found, replaced, name, lines))
    for name, (full_id, item, her) in elsewhere.items():
        if name not in groups:  # S07 already asks when it went in
            found.lines.append(SensitiveLine(full_id, item, her, name, found.reason_for(name),
                                             why_not="not_added_here"))
    found.lines.extend(_in_unread_lines(view))
    return found


def _lines_of(view, found: Sensitive, replaced: Versions, name, lines) -> list[SensitiveLine]:
    """The lines of one ingredient, each at its newest correction. The first that still
    needs her asks; the others follow the same answer."""
    result, asked = [], False
    for full_id, item, her in lines:
        full_id, item = replaced.current((full_id, item))
        why_not, saved = _needs_no_question(view, found, full_id, item, name)
        if why_not is None and asked:
            why_not = "same_question"
        result.append(SensitiveLine(full_id, item, her, name, found.reason_for(name),
                                    ask=why_not is None, why_not=why_not, saved_answer=saved))
        asked = asked or why_not is None
    return result


def _needs_no_question(view, found: Sensitive, full_id, item, name) -> tuple[str | None, str | None]:
    if name in found.confirmed:
        return "confirmed", None
    if waits_for_her_amount(view, full_id):
        return "amount_question", None  # misheard or unclear: that question comes first
    amount = her_amount(view, full_id, item)
    if not amount.answered and unsure_words(view, full_id, amount.reading):
        if is_correction(view, full_id):
            return "amount_question", None  # an unsure correction is already a question
        return None, None  # "did you say this?" joins the sensitive question
    if is_real(amount.reading):
        return "real_amount", None  # "5 gram baking soda" leaves nothing to ask
    if amount.answered and not is_pinch(amount.reading):
        return "her_amount", None  # a pinch still needs "chhoti or poori?"
    said = amount.words
    for saved in view.settings.saved_sensitive:
        if said and saved.answer not in NOT_A_YES and view.ingredient_name(saved.ingredient) == name and \
                saved.dish_kind == found.dish.kind and _same_words(saved.amount_text, said):
            return "saved", saved.answer
    return None, None


@dataclass(frozen=True)
class HerAmount:
    """The amount as it stands now: heard, or given in her answer."""

    words: str | None
    reading: AmountReading | None
    key: str | None  # where her answer about it is saved
    answered: bool  # she confirmed it or typed it


def her_amount(view: RecipeView, full_id: str, item: int) -> HerAmount:
    label = view.trusted.get(full_id)
    if label is None:
        return HerAmount(None, None, None, False)
    said = label.items[item]
    heard = view.amount(full_id, said.amount_words)
    positions = heard.positions if heard else said.ingredient_words
    answer = her_answer(view, full_id, positions)
    key = answer_key(full_id, positions) if positions else None
    if heard and heard.status is ReadingStatus.SUSPECT and answer == SAID_IT:
        answer = guess_for(view, full_id, heard)
    if heard is None and answer in DID_YOU_SAY_THIS:
        answer = None  # there was no amount to say yes or no to
    if answer and answer not in DID_YOU_SAY_THIS:
        reading = amount_in(answer)
        words = " ".join(answer.split()[p - 1] for p in reading.positions) if reading else answer
        return HerAmount(words, reading, key, True)
    return HerAmount(_amount_words(view, full_id, heard), heard, key, answer == SAID_IT)


def is_pinch(amount: AmountReading | None) -> bool:
    return amount is not None and amount.unit_kind is UnitKind.PINCH


def is_real(amount: AmountReading | None) -> bool:
    """Grams or ml in her own words. A "cup" is filled by hand like a katori."""
    return (amount is not None and amount.status is ReadingStatus.PARSED
            and amount.unit_kind is UnitKind.REAL and amount.unit != "cup")


def unsure_words(view: RecipeView, full_id: str, amount: AmountReading | None) -> tuple[int, ...]:
    """Words of the amount that Transcribe was not sure about."""
    heard = view.segments[full_id].words
    return tuple(position for position in (amount.positions if amount else ())
                 if heard[position - 1].confidence < view.settings.low_confidence)


def _amount_words(view, full_id, amount) -> str | None:
    if amount is None:
        return None
    return " ".join(word.text for word in view.segments[full_id].words_at(amount.positions))


def _same_words(first: str, second: str) -> bool:
    return [match_key(word) for word in first.split()] == [match_key(w) for w in second.split()]


def _in_unread_lines(view: RecipeView) -> list[SensitiveLine]:
    """Lines nobody understood go to her anyway; a hing or soda in one is still flagged."""
    lines = []
    for full_id in view.ids:
        if full_id in view.trusted:
            continue
        keys = frozenset(view.keys(full_id))
        reason = why_sensitive(keys)
        if reason:
            lines.append(SensitiveLine(full_id, 0, view.segments[full_id].text, keys, reason,
                                       why_not="not_understood"))
    return lines
