"""The English of a recipe step, made from code first (docs/english-plan.md section 3, layers 1 and 4).

Everything here is plain code: numbers, units, ingredient names, cues and verbs come from the tables
in rules/english_words.py, and her own words are always kept beside them. A model may only write the
connecting sentence (S12d gate 2), and checker/translation.py proves it added nothing. Without a
model, or when the proof fails, `fallback_step` is shown, and the recipe still comes out.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from fractions import Fraction

from andaaz.contracts import (
    AmountReading,
    Fill,
    LabelFlag,
    Line,
    ReadingStatus,
    Step,
    UnitKind,
    VesselEvent,
)
from andaaz.english_details import (
    NOT_IN_TABLE,
    UNCLEAR_CHOICE,
    UNCLEAR_QUALIFIER,
    Choice,
    Qualifier,
    choices_in,
    condition_in,
    condition_of_segment,
    let_it,
    more_after,
    pairs_said,
    qualifiers,
)
from andaaz.rules import english_words as table
from andaaz.rules import number_words as numbers
from andaaz.rules.english_words import NAME_NOT_TRANSLATED
from andaaz.text import match_key
from andaaz.view import RecipeView

__all__ = ["NAME_NOT_TRANSLATED", "AmountFact", "EnglishLine", "StepFacts", "english_amount",
           "english_line", "fallback_step", "format_number", "format_range", "step_facts"]


ADD = "add"  # of english_words.VERBS
# Numbers that are about time, sound or heat. Everything else with a number belongs to an ingredient
MEASURES = frozenset({UnitKind.TIME, UnitKind.EVENT, UnitKind.TEMPERATURE})


def format_number(value: Fraction) -> str:
    """1 3/4, 1/2, 2. Never a decimal for a fraction she said."""
    whole, rest = divmod(value, 1)
    if rest == 0:
        return str(int(whole))
    fraction = f"{rest.numerator}/{rest.denominator}"
    return fraction if whole == 0 else f"{int(whole)} {fraction}"


def format_range(low: Fraction, high: Fraction) -> str:
    return format_number(low) if low == high else f"{format_number(low)} to {format_number(high)}"


@dataclass(frozen=True)
class AmountFact:
    """An amount as the English shows it, with the forms of its unit a sentence may use."""

    number: str  # "1 3/4", "2 to 3"
    unit_forms: tuple[str, ...]  # ("katori",), ("spoon", "spoons"); empty for a bare count
    size: str | None = None  # "small", "big", "tea": as she said it
    fill: str | None = None  # "heaped", "level", "half full"
    more: bool = False  # "ek chutki namak aur": "1 more pinch" may be said
    lead: str | None = None  # "wait for", of "2 whistles": the fixed phrase it must stand in

    @property
    def text(self) -> str:
        """Without `more`, which she may leave out: the step comes after the others anyway."""
        if self.lead and self.number == "1" and "boil" in self.unit_forms:
            return f"{self.lead} a boil"
        one = self.number == "1" or ("/" in self.number and " " not in self.number)
        unit = "" if not self.unit_forms else self.unit_forms[0 if one else -1]
        return " ".join(part for part in (self.lead, self.number, self.fill, self.size, unit) if part)


def english_amount(amount: AmountReading | None) -> AmountFact | None:
    """None for an amount that was not parsed: it stays in her words and carries no number."""
    if amount is None or amount.status is not ReadingStatus.PARSED:
        return None
    forms = table.UNITS.get(amount.unit or "", ())
    if (amount.unit and not forms) or amount.pack_size is not None:
        return None  # nothing in the table says all of it ("2 packet, 200 gram wale"): her words stay
    fill = table.FILL_WORDS.get(amount.fill.value) if amount.fill is not Fill.UNKNOWN else None
    return AmountFact(format_range(amount.low, amount.high), tuple(dict.fromkeys(forms)),
                      table.SIZE_WORDS.get(amount.unit_size or ""), fill)


@dataclass(frozen=True)
class EnglishLine:
    """One ingredient line in English, with her words beside it."""

    name: str  # English name, or her word when it could not be translated
    translated: bool
    amount: AmountFact | None
    her_name: str
    her_amount: str | None  # her amount words, exactly
    prep: tuple[str, ...] = ()  # how it comes ("uble hue"): entries of english_words.PARTICIPLES
    her_prep: str | None = None  # her prep words, when the table cannot say all of them
    # "Ek chutki hing", with no verb: the rule labeller read it as an add and marked it verb_elided.
    # Only that mark lets the English say "add" for it (user, 2026-12-20)
    add_inferred: bool = False
    more: bool = False  # "namak aur daalo"

    @property
    def text(self) -> str:
        name = self.name if self.translated else f'"{self.name}" ({NAME_NOT_TRANSLATED})'
        name = " ".join([*(table.PARTICIPLES[prep][0] for prep in self.prep), name])
        if self.amount:
            if self.translated and not self.amount.unit_forms and self.amount.number != "1":
                name = _several(name)
            return f"{self.amount.text} {name}"
        return f'{name} (she said: "{self.her_amount}")' if self.her_amount else name

    @property
    def her_words(self) -> str:
        return " ".join(part for part in (self.her_amount, self.her_name) if part)


def _several(name: str) -> str:
    """ "2 tomatoes". Only for things she counted, which have no unit."""
    if name.endswith("s"):
        return name
    return f"{name}es" if name.endswith(("o", "sh", "ch")) else f"{name}s"


def english_ingredient(her_name: str, aliases: Mapping[str, str] | None = None) -> tuple[str, bool]:
    """(name, translated). Her dictionary is read first: her own meaning wins."""
    alias = {match_key(word): name for word, name in (aliases or {}).items()}.get(match_key(her_name))
    if alias:
        found = table.english_for(alias) or (alias if alias.isascii() else None)
        return (found, True) if found else (her_name, False)
    found = (None if table.is_entry(her_name) else _described(her_name, aliases)) or table.english_for(her_name)
    return (found, True) if found else (her_name, False)


def _described(her_name: str, aliases: Mapping[str, str] | None) -> str | None:
    """ "Chhote aloo" is small potato, "nimbu jitni imli" is lemon-sized tamarind."""
    given = her_name.split()
    if len(given) > 2 and match_key(given[0]) in table.LEMON_SIZED[0] and match_key(given[1]) in table.LEMON_SIZED[1]:
        word, rest = "lemon-sized", " ".join(given[2:])
    else:
        row = next((row for row in table.QUALIFIERS if len(given) > 1 and match_key(given[0]) in row[0]
                    and row[1] and row[0] != table.A_LITTLE), None)  # "thoda" is how much, no name
        if row is None:
            return None
        word, rest = row[1][0], " ".join(given[1:])
    name, translated = english_ingredient(rest, aliases)
    return f"{word} {name}" if translated else None


def english_line(line: Line, aliases: Mapping[str, str] | None = None) -> EnglishLine | None:
    """None for a line with no ingredient (a cue, a pan, a serve line)."""
    if not line.ingredient or line.replaced_by is not None:
        return None
    name, translated = english_ingredient(line.ingredient, aliases)
    amount = None if line.amount_answer else english_amount(line.amount)
    prep, all_of_it = _prep(line.prep or "")
    return EnglishLine(name, translated, amount, line.ingredient, line.amount_answer or line.amount_text,
                       prep, None if all_of_it else line.prep,
                       LabelFlag.VERB_ELIDED in line.flags and line.vessel_event is VesselEvent.ADD)


def _prep(her_words: str) -> tuple[tuple[str, ...], bool]:
    """ "Kate hue" -> chop. The second value: whether the table could say every word of it."""
    found: list[str] = []
    all_of_it = True
    for word in her_words.split():
        # "Garam doodh" is hot milk. Whether she heated it is not said, so it stays in her words
        names = [name for name in sorted(table.verb_names(word)) if table.PARTICIPLES[name]
                 and name not in {"heat", "cool"}
                 and name not in table.LIGHT_VERBS]
        found += names[:1]
        all_of_it &= bool(names) or match_key(word) in numbers.HUI
    return tuple(dict.fromkeys(found)), all_of_it


@dataclass(frozen=True)
class StepFacts:
    """What a step of hers says, as code read it. The English sentence may use these and nothing else."""

    step_number: int
    her_sentences: tuple[str, ...]  # what she said, cues included
    lines: tuple[EnglishLine, ...] = ()
    only_if: tuple[str, ...] = ()  # her condition, said just before a pause (conditions.py)
    once: tuple[str, ...] = ()  # "namak swaad anusaar, main ek chammach daalti hoon" is one salt, not two
    named: tuple[str, ...] = ()  # the foods in her words, in English, each as often as she named it
    mentioned: tuple[str, ...] = ()  # English names of foods she named that are not lines of this step
    measures: tuple[AmountFact, ...] = ()  # "3 whistles", "5 minutes": never an ingredient's amount
    verb_names: tuple[str, ...] = ()  # entries of english_words.VERBS
    add_said: bool = False  # she said it herself. If not, "add" is for the add_inferred lines alone
    cue_names: tuple[str, ...] = ()  # entries of english_words.CUE_FORMS
    heat: tuple[str, ...] = ()  # low, medium, high, off
    # The English names of each pan, place, time word and "also" she said. One row is one thing
    said: tuple[tuple[str, ...], ...] = ()
    qualifiers: tuple[Qualifier, ...] = ()  # "small kadhai", "lightly": each must be said
    choices: tuple[Choice, ...] = ()  # "kadhai or tadka pan"
    must_phrases: tuple[str, ...] = ()  # "let it crackle"
    may_phrases: tuple[str, ...] = ()  # "let it cook"
    condition: str | None = None  # "if the dal looks too thick": the sentence starts with it
    negated: bool = False
    quotes: tuple[str, ...] = ()  # her words that must stay, quoted exactly
    # Why no rewording of this step can be proved right. Her own sentence is shown then, always
    only_her_words: str | None = None

    @property
    def can_be_reworded(self) -> bool:
        """Whether there is anything to say, and a proof could hold."""
        says_something = self.verb_names or self.must_phrases or any(one.lead for one in self.measures)
        return bool(says_something) and self.only_her_words is None

    @property
    def ingredients(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(line.name for line in self.lines if line.translated))

    @property
    def untranslated(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(line.name for line in self.lines if not line.translated))

    @property
    def amounts(self) -> tuple[AmountFact, ...]:
        return tuple(line.amount for line in self.lines if line.amount)

    def to_plain(self) -> dict:
        """Everything a sentence is made from or checked against, in a fixed order."""
        return {
            "her_sentences": list(self.her_sentences),
            "lines": [[line.name, line.translated, line.amount.text if line.amount else None,
                       list(line.prep), line.her_prep, line.add_inferred, line.more, line.her_words]
                      for line in self.lines],
            "only_if": list(self.only_if), "once": list(self.once), "named": list(self.named),
            "mentioned": list(self.mentioned),
            "measures": [[measure.text, measure.more] for measure in self.measures],
            "verbs": list(self.verb_names), "add_said": self.add_said, "cues": list(self.cue_names),
            "heat": list(self.heat), "said": [list(row) for row in self.said],
            "qualifiers": [[list(one.english), list(one.things)] for one in self.qualifiers],
            "choices": [[list(one.one), list(one.other)] for one in self.choices],
            "must_phrases": list(self.must_phrases), "may_phrases": list(self.may_phrases),
            "condition": self.condition, "negated": self.negated, "quotes": list(self.quotes),
            "only_her_words": self.only_her_words,
        }

    @property
    def facts_hash(self) -> str:
        """A saved English sentence is shown only while this is what it was made from."""
        text = json.dumps(self.to_plain(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def step_facts(view: RecipeView, lines: Iterable[Line], step: Step,
               aliases: Mapping[str, str] | None = None) -> StepFacts:
    wanted = set(step.line_numbers)
    in_step = [line for line in lines if line.line_number in wanted and line.replaced_by is None]
    ids = [full_id for full_id in dict.fromkeys((*step.segment_ids, *step.moved_here, *step.cue_segments))
           if full_id in view.segments]
    english = tuple(replace(made, more=_more_of(view, line)) for line in in_step
                    if (made := english_line(line, aliases)))
    names = {made.her_name: made.name for made in english}
    english, once = _one_salt(view, in_step, english)
    keys = {key for full_id in ids for key in view.keys(full_id)}
    cue_names, cue_quotes = _cues(view, ids)
    measures, unread = _measures(view, ids)
    only_if = tuple(dict.fromkeys(line.only_if for line in in_step if line.only_if))
    unclear = [line.her_amount for line in english if line.her_amount and line.amount is None]
    untranslated = [line.name for line in english if not line.translated]
    said_verbs = _verb_names(view, ids)
    add_said = ADD in said_verbs
    untold_prep = [line.her_prep for line in english if line.her_prep]
    negated = any(set(view.keys(full_id)) & table.HER_NEGATIONS and not _is_until(view, full_id)
                  for full_id in ids)
    condition, condition_words, in_one_segment = _condition(view, ids, in_step)
    found_qualifiers, unclear_qualifier = _qualifiers(view, ids, english, condition_words)
    choices, unclear_choice = _choices(view, ids, names, condition_words)
    let = [let_it(view, full_id) for full_id in ids]
    if any(one.must or one.units for one in let):  # "aane dijiye" is in the phrase
        said_verbs = tuple(name for name in said_verbs if name not in table.LIGHT_VERBS)
    said = _said(view, ids, english, measures)
    return StepFacts(
        step_number=step.step_number,
        her_sentences=tuple(view.segments[full_id].text for full_id in ids),
        lines=english, once=once, named=_named(view, ids, names), only_if=only_if, mentioned=_mentioned(view, ids, english), measures=measures,
        verb_names=_with_inferred_add(said_verbs, english), add_said=add_said, cue_names=cue_names,
        heat=_heat(view, ids), said=said, qualifiers=found_qualifiers, choices=choices,
        must_phrases=tuple(dict.fromkeys(phrase for one in let for phrase in one.must)),
        may_phrases=tuple(dict.fromkeys(phrase for one in let for phrase in one.may)),
        condition=None if condition == NOT_IN_TABLE else condition, negated=negated,
        quotes=tuple(dict.fromkeys([*untranslated, *untold_prep, *cue_quotes, *unclear])),
        only_her_words=_why_only_her_words(view, ids, keys, unread, negated or in_one_segment)
        or (NOT_IN_TABLE if condition == NOT_IN_TABLE else None)
        or (UNCLEAR_QUALIFIER if unclear_qualifier else UNCLEAR_CHOICE if unclear_choice else None),
    )


def _one_salt(view: RecipeView, in_step: list[Line],
              english: tuple[EnglishLine, ...]) -> tuple[tuple[EnglishLine, ...], tuple[str, ...]]:
    """ "Salt to taste", and then how much she takes herself: the same salt. Named twice it is doubled."""
    with_lines = list(zip([line for line in in_step if line.ingredient], english, strict=True))
    measured = {made.name for _, made in with_lines if made.amount}
    to_taste = [made for line, made in with_lines if made.name in measured and not made.her_amount
                and table.TASTE_CUE in map(table.cue_english, view.words(line.segment_id))]
    kept = tuple(made for made in english if not any(made is other for other in to_taste))
    return kept, tuple(dict.fromkeys(made.name for made in to_taste))


def _condition(view: RecipeView, ids: list[str], in_step: list[Line]) -> tuple[str | None, dict[str, int], bool]:
    """(English or NOT_IN_TABLE, words it takes in each segment, whether it is inside one segment).

    The English sentence starts with it, so it must hold for the whole step: one condition, on every
    ingredient, from the first thing she says in it."""
    said_before = {line.only_if for line in in_step if line.ingredient or line.only_if}
    inside: dict[str, tuple[str, int]] = {}
    for full_id in ids:
        label = view.trusted.get(full_id)
        condition, taken = condition_of_segment(
            view, full_id, label is not None and LabelFlag.OPTIONAL in label.flags)
        if condition:
            inside[full_id] = condition, taken
    words_taken = {full_id: taken for full_id, (_, taken) in inside.items()}
    if not said_before - {None}:
        return next((condition for condition, _ in inside.values()), None), words_taken, bool(inside)
    first = next(line for line in in_step if line.only_if)
    if inside or len(said_before) > 1 or first.segment_id != ids[0]:
        return NOT_IN_TABLE, words_taken, bool(inside)
    return condition_in(first.only_if.split()) or NOT_IN_TABLE, {}, False


def _qualifiers(view: RecipeView, ids: list[str], english: Iterable[EnglishLine],
                condition_words: dict[str, int]) -> tuple[tuple[Qualifier, ...], bool]:
    names = {line.her_name: line.name for line in english}
    found: list[Qualifier] = []
    for full_id in ids:
        here, unclear = qualifiers(view, full_id, view.trusted.get(full_id), names,
                                   condition_words.get(full_id, 0))
        found += here
        if unclear:
            return tuple(found), True
    return tuple(dict.fromkeys(found)), False


def _choices(view: RecipeView, ids: list[str], names: dict[str, str],
             condition_words: dict[str, int]) -> tuple[tuple[Choice, ...], bool]:
    found: list[Choice] = []
    for full_id in ids:
        here, unclear = choices_in(view, full_id, view.trusted.get(full_id), names, condition_words.get(full_id, 0))
        found += here
        if unclear:
            return tuple(found), True
    return tuple(found), False


def _said(view: RecipeView, ids: list[str], english: Iterable[EnglishLine],
          measures: Iterable[AmountFact]) -> tuple[tuple[str, ...], ...]:
    rows: list[tuple[str, ...]] = []
    for full_id in ids:
        pairs, _ = pairs_said(view, full_id)
        rows += pairs
        rows += [names for hers, names in table.SAID_WORDS if hers & set(view.keys(full_id))]
    if any(line.more for line in english) or any(measure.more for measure in measures):
        rows.append(("more",))
    return tuple(dict.fromkeys(rows))


def _more_of(view: RecipeView, line: Line) -> bool:
    """Whether the "aur" of her sentence is more of this very thing."""
    label = view.trusted.get(line.segment_id)
    position = more_after(view, line.segment_id, label)
    return position is not None and any(
        max((*item.ingredient_words, *item.amount_words)) == position - 1
        and view.said(line.segment_id, item.ingredient_words) == line.ingredient for item in label.items)


def _is_until(view: RecipeView, full_id: str) -> bool:
    """"Jab tak sunehra na ho": the "na" belongs to "until", nothing is forbidden."""
    keys = set(view.keys(full_id))
    return bool(keys & table.UNTIL_JAB and keys & table.UNTIL_TAK)


def _why_only_her_words(view: RecipeView, ids: list[str], keys: set[str], unread: bool,
                        has_a_scope: bool) -> str | None:
    if keys & table.ONLY_HER_WORDS_WILL_DO:
        return "shown_not_said"
    if unread:
        return "unclear_number"
    if any(_band_is_not_the_gas(view, full_id) for full_id in ids):
        return "band"
    if any(set(view.keys(full_id)) & table.HER_NA and not _is_until(view, full_id) for full_id in ids):
        return "lone_na"  # "daal do na" asks for it, "na daalo" forbids it
    if has_a_scope and len(ids) > 1:
        return "which_sentence"  # a "not" or an "if" of one sentence could end up on another
    return None


def _band_is_not_the_gas(view: RecipeView, full_id: str) -> bool:
    keys = set(view.keys(full_id))
    levels = [level for hers, level in table.HEAT_LEVELS if keys & hers]
    return bool(keys & table.BAND) and (
        not keys & table.HEAT_SOURCES or bool(keys & table.COVERS) or len(levels) > 1)


def _positions_of_items(view: RecipeView, full_id: str) -> set[int]:
    label = view.trusted.get(full_id)
    return {position for item in (label.items if label else ())
            for position in (*item.ingredient_words, *item.amount_words, *item.prep_words)}


def _mentioned(view: RecipeView, ids: list[str], english: Iterable[EnglishLine]) -> tuple[str, ...]:
    """A food she named without it being a line of this step ("pyaaz sunehra hone tak", "dal mein").
    Not read from a line's own words ("shimla mirch" names no chilli) or from a verb ("daal do")."""
    shown = {line.name for line in english}
    found: list[str] = []
    for full_id in ids:
        label = view.trusted.get(full_id)
        if label is None:
            continue
        taken = _positions_of_items(view, full_id) | set(label.action_words) | pairs_said(view, full_id)[1]
        found += [table.english_for(word) for position, word in enumerate(view.words(full_id), start=1)
                  if position not in taken]
    return tuple(dict.fromkeys(name for name in found if name and name not in shown))


def _named(view: RecipeView, ids: list[str], names: Mapping[str, str]) -> tuple[str, ...]:
    """Every time she named a food. `names`: her ingredient -> its English."""
    found: list[str | None] = []
    for full_id in ids:
        label = view.trusted.get(full_id)
        if label is None:
            continue
        taken = _positions_of_items(view, full_id) | set(label.action_words) | pairs_said(view, full_id)[1]
        found += [names.get(view.said(full_id, item.ingredient_words)) for item in label.items]
        found += [names.get(word) or table.english_for(word)
                  for position, word in enumerate(view.words(full_id), start=1) if position not in taken]
    return tuple(name for name in found if name)


def _measures(view: RecipeView, ids: list[str]) -> tuple[tuple[AmountFact, ...], bool]:
    """Times, whistles and the like, and whether some number of hers is neither those nor an amount of
    a line. The readings are the checker's, so a doubted number has no value here either."""
    found: list[AmountFact] = []
    unread = False
    for full_id in ids:
        taken = _positions_of_items(view, full_id)
        more = more_after(view, full_id, view.trusted.get(full_id))
        let = let_it(view, full_id)
        for reading in view.readings(full_id):
            if reading.status is ReadingStatus.NOT_AMOUNT or taken & set(reading.positions):
                continue
            fact = english_amount(reading) if reading.unit_kind in MEASURES else None
            if fact is None:
                unread = True
                continue
            fact = replace(fact, more=more is not None and max(reading.positions) == more - 1,
                           lead=table.LET_UNITS[reading.unit] if reading.unit in let.units else None)
            if fact not in found:
                found.append(fact)
    return tuple(found), unread


def _verb_names(view: RecipeView, ids: list[str]) -> tuple[str, ...]:
    """Her action words. A helper verb ("daal do") counts only when it is alone."""
    names: list[str] = []
    for full_id in ids:
        label = view.trusted.get(full_id)
        if label is not None:
            said = view.segments[full_id].words_at(tuple(label.action_words))
            names += [name for word in said for name in sorted(table.verb_names(word.text))]
    names = list(dict.fromkeys(names))
    return tuple([name for name in names if name not in table.LIGHT_VERBS] or names)


def _with_inferred_add(said: tuple[str, ...], english: Iterable[EnglishLine]) -> tuple[str, ...]:
    if ADD in said or not any(line.add_inferred for line in english):
        return said
    return (ADD, *(name for name in said if name not in table.LIGHT_VERBS))


def _heat(view: RecipeView, ids: list[str]) -> tuple[str, ...]:
    """Only beside the gas or the flame: "namak kam" is not low heat."""
    found: list[str] = []
    for full_id in ids:
        keys = set(view.keys(full_id))
        if keys & table.HEAT_SOURCES:
            found += [level for hers, level in table.HEAT_LEVELS if keys & hers]
    return tuple(dict.fromkeys(found))


def _cues(view: RecipeView, ids: list[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """English names of her cue words, and her words that the table cannot say, to be quoted."""
    names: list[str] = []
    quotes: list[str] = []
    for full_id in ids:
        label = view.trusted.get(full_id)
        if label is None:
            continue
        for word in view.segments[full_id].words_at(tuple(label.cue_words)):
            english = table.cue_english(word.text)
            if english:
                names.append(english)
            elif match_key(word.text) not in table.CUE_SKIPPED and not table.verb_names(word.text) \
                    and not table.english_for(word.text) \
                    and match_key(word.text) not in numbers.UNITS and not word.text[0].isdigit():
                quotes.append(word.text)
    return tuple(dict.fromkeys(names)), tuple(dict.fromkeys(quotes))


def fallback_step(facts: StepFacts) -> str:
    """Layer 4, always works: English ingredients and amounts from the tables, and her sentence."""
    made = "; ".join(line.text for line in facts.lines)
    parts = [f"{made}."] if made else []
    parts += [f'Only if she said: "{condition}".' for condition in facts.only_if]
    if facts.condition:
        parts.insert(0, f"{facts.condition[0].upper()}{facts.condition[1:]}:")
    said = " / ".join(facts.her_sentences)
    return " ".join([*parts, f'She said: "{said}"'])
