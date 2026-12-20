"""The small words of a step that change its meaning: conditions, qualifiers, "more" and "let it".

Plain code, read word by word from what she said (S12d). Each reader gives English from the tables in
rules/english_words.py, or says that the words are not clear, and then no model may reword the step.
"""

from dataclasses import dataclass
from itertools import pairwise

from andaaz.contracts import Label, ReadingStatus, UnitKind
from andaaz.rules import english_words as table
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.text import match_key
from andaaz.view import RecipeView

NOT_IN_TABLE = "condition_not_in_table"
UNCLEAR_QUALIFIER = "qualifier"
UNCLEAR_CHOICE = "choice"


@dataclass(frozen=True)
class Qualifier:
    """ "Chhoti kadhai": one of `english` must stand right before one of `things`. With no things
    ("halka nichod do") it says how, and may stand anywhere in the sentence."""

    english: tuple[str, ...]
    things: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        return " ".join((self.english[0], *self.things[:1]))


def condition_in(her_words: list[str]) -> str | None:
    """ "Agar dal bahut gaadhi lage" -> "if the dal looks too thick". None when any word is left over: a
    condition is never half translated."""
    keys = [match_key(word) for word in her_words]
    left = [(key, word) for key, word in zip(keys, her_words, strict=True)
            if key not in words.IF | words.TOH | table.GOING_ON]
    seems = any(key in table.SEEMS for key, _ in left)
    if not seems and not any(key in words.HO | words.COPULA for key, _ in left):
        return None
    left = [(key, word) for key, word in left if key not in table.SEEMS | words.HO | words.COPULA]
    adjectives = [(english, seen) for english, hers, seen in table.CONDITION_ADJECTIVES if left and left[-1][0] in hers]
    if not adjectives:
        return None
    (adjective, seen), left = adjectives[0], left[:-1]
    degree = ""
    while left and left[-1][0] in table.TOO | table.A_LITTLE:
        said = "too " if left.pop()[0] in table.TOO else "a little "
        if degree and said != degree:
            return None
        degree = said
    subject = _subject([word for _, word in left])
    if subject is None:
        return None
    several = subject.endswith("s")
    verb = ("look" if seen else "seem") + ("" if several else "s") if seems else ("are" if several else "is")
    return f"if {subject} {verb} {degree}{adjective}"


def _subject(her_words: list[str]) -> str | None:
    if not her_words:
        return "it"
    her_name = " ".join(her_words)
    name = table.english_for(her_name) if table.is_entry(her_name) else None  # no word may be passed over
    if name is None and len(her_words) == 1:
        name = next((noun for noun, hers in table.CONDITION_NOUNS.items() if match_key(her_words[0]) in hers), None)
    return f"the {name.lower()}" if name else None


def condition_of_segment(view: RecipeView, full_id: str, optional: bool) -> tuple[str | None, int]:
    """Her condition inside one segment ("pasand ho to kaju daalo"): the English, or NOT_IN_TABLE, or
    None when she made none. And how many of its words, from the start, the condition takes."""
    keys = view.keys(full_id)
    end = next((position for position, key in enumerate(keys) if position and key in words.TOH), None)
    # "Dahi zyada khatta ho to" needs no "agar". "Jab ghee garam ho to" is a time
    without_if = end is not None and not set(keys[:end]) & words.JAB and (
        keys[end - 1] in words.CONDITION_VERBS | table.SEEMS)
    if not optional and not without_if and not set(keys) & table.ONLY_IF:
        return None, 0
    if set(keys) & words.OPTIONAL_WORDS:
        return table.IF_YOU_LIKE, 0
    if end is None:
        return NOT_IN_TABLE, 0
    condition = condition_in(view.words(full_id)[:end])
    if condition is None and not set(keys[:end]) - _LIKING_WORDS:
        condition = table.IF_YOU_LIKE
    return condition or NOT_IN_TABLE, end + 1


_LIKING_WORDS = (table.LIKING | words.IF | words.HO | words.COPULA | words.MIND | words.MIND_VERBS | words.SEEMS
                 | frozenset(map(match_key, ["अच्छा", "अच्छी", "achha", "accha", "आपको", "आप", "aapko", "aap"])))


def qualifiers(view: RecipeView, full_id: str, label: Label | None, names: dict[str, str],
               already_read: int) -> tuple[list[Qualifier], bool]:
    """Every "chhoti", "halka", "thoda" that nothing else has read already, and whether one is unclear.
    `names`: her ingredient -> its English. The first `already_read` words belong to a condition."""
    keys = view.keys(full_id)
    on_a_flame = bool(set(keys) & words.HEAT_SOURCES)
    items = label.items if label else ()
    # An amount shows its size itself or is quoted, and a preparation is in the name or quoted. "Thoda"
    # alone is no amount that could be read, so it is still to be said
    elsewhere = {position for item in items for position in item.prep_words}
    elsewhere |= {position for reading in view.readings(full_id)
                  if reading.status is not ReadingStatus.NOT_AMOUNT for position in reading.positions}
    found: list[Qualifier] = []
    for position, key in enumerate(keys, start=1):
        row = next((row for row in table.QUALIFIERS if key in row[0]), None)
        if row is None or position <= already_read or position in elsewhere:
            continue
        if on_a_flame and any(key in hers for hers, _ in table.HEAT_LEVELS):
            continue
        if label and position in label.action_words and table.verb_names(key):
            continue
        if label and position in label.cue_words and table.cue_english(key):
            continue
        item = next((item for item in items if position in item.ingredient_words), None)
        if item and _is_in_the_name(view.said(full_id, item.ingredient_words), names, row[1]):
            continue
        made = _one_qualifier(view, full_id, position, row, item, items, names)
        if made is None:
            return found, True
        if made.english and made not in found:
            found.append(made)
    return found, False


def _is_in_the_name(her_name: str, names: dict[str, str], english: tuple[str, ...] | None) -> bool:
    """ "Garam paani" is hot water, "chhote aloo" small potato, and a name with no English is quoted whole."""
    name = names.get(her_name, "")
    return table.is_entry(her_name) or name == her_name or bool(english) and name.startswith(english[0])


def _one_qualifier(view, full_id, position, row, item, items, names) -> Qualifier | None:
    hers, before_a_thing, beside_a_verb = row
    keys = view.keys(full_id)
    after = position  # index of the next word
    while after < len(keys) and keys[after] in table.SORT_OF:
        after += 1
    following = keys[after] if after < len(keys) else ""
    if following in hers:  # "dheere dheere" is slowly, "thoda thoda" is bit by bit
        return Qualifier(()) if before_a_thing is None and beside_a_verb else None
    if following in table.CHANGES:
        verbs = table.verb_names(keys[position - 1])
        return Qualifier(tuple(sorted(verbs))) if verbs else None
    things = _things_at(view, full_id, after + 1, item, items, names)
    if things:
        return Qualifier(before_a_thing, things) if before_a_thing else None
    if not beside_a_verb or not table.verb_names(following):
        return None
    return Qualifier(beside_a_verb)


def _things_at(view, full_id, position, item, items, names) -> tuple[str, ...]:
    """The English of the ingredient, food or pan that starts at this word of hers."""
    here = item or next((item for item in items if item.ingredient_words and
                         min((*item.ingredient_words, *item.prep_words)) == position), None)
    if here:
        her_name = view.said(full_id, here.ingredient_words)
        return (names[her_name],) if her_name in names else ()
    keys = view.keys(full_id)
    if position > len(keys):
        return ()
    pair = next((english for pair, english in table.SAID_PAIRS if _is_pair(keys, position - 1, pair)), None)
    if pair:
        return pair
    pans = next((english for hers, english in table.COOKWARE
                 if keys[position - 1] in hers), None)
    food = table.english_for(view.words(full_id)[position - 1])
    return pans or ((food,) if food else ())


def _is_pair(keys: list[str], index: int, pair: tuple[frozenset[str], frozenset[str]]) -> bool:
    return index + 1 < len(keys) and keys[index] in pair[0] and keys[index + 1] in pair[1]


def pairs_said(view: RecipeView, full_id: str) -> tuple[list[tuple[str, ...]], set[int]]:
    """ "Tadka pan", "phir se": the English, and the positions of her words (counted from 1)."""
    keys = view.keys(full_id)
    found, taken = [], set()
    for index in range(len(keys)):
        for pair, english in table.SAID_PAIRS:
            if _is_pair(keys, index, pair):
                found.append(english)
                taken |= {index + 1, index + 2}
    return found, taken


@dataclass(frozen=True)
class Choice:
    """ "Chhoti kadhai ya tadka pan": the English names of the one thing, and of the other."""

    one: tuple[str, ...]
    other: tuple[str, ...]


def choices_in(view: RecipeView, full_id: str, label: Label | None, names: dict[str, str],
               already_read: int) -> tuple[list[Choice], bool]:
    """Every "ya" of hers with the two things beside it, and whether one is unclear ("kaat lo ya pees
    lo"). "Do ya teen" is a range, and an unclear amount or preparation is quoted whole."""
    keys = view.keys(full_id)
    items = label.items if label else ()
    read = {position for item in items for position in (*item.prep_words, *item.ingredient_words)}
    read |= {position for reading in view.readings(full_id) for position in reading.positions}
    things = _things_said(view, full_id, label, names)
    found: list[Choice] = []
    for position, key in enumerate(keys, start=1):
        if key not in table.OR_HERS or position <= already_read or position in read:
            continue
        before = [(start, end, english) for start, end, english in things if end < position]
        after = [(start, end, english) for start, end, english in things if start > position]
        if not before or not after:
            return found, True
        _, end, one = max(before, key=lambda thing: thing[1])
        start, _, other = min(after, key=lambda thing: thing[0])
        # Only "mein", "phir" or "chhoti" may stand between: any other word could be the choice itself
        between = [*keys[end:position - 1], *keys[position:start - 1]]
        if not all(word in numbers.INSIDE | table.OR_ELSE | table.SORT_OF or
                   any(word in row[0] and row[1] for row in table.QUALIFIERS) for word in between):
            return found, True
        found.append(Choice(one, other))
    return found, False


def _things_said(view, full_id, label, names) -> list[tuple[int, int, tuple[str, ...]]]:
    """(first word, last word, English names) of every ingredient, pan, food and cue of a sentence."""
    things, taken = [], set(label.action_words) if label else set()
    for item in label.items if label else ():
        positions = (*item.ingredient_words, *item.amount_words, *item.prep_words)
        taken |= set(positions)
        her_name = view.said(full_id, item.ingredient_words)
        if her_name in names:
            things.append((min(positions), max(positions), (names[her_name],)))
    keys = view.keys(full_id)
    for position in range(1, len(keys) + 1):
        pair = next((english for pair, english in table.SAID_PAIRS if _is_pair(keys, position - 1, pair)), None)
        if position in taken:
            continue
        if pair:
            taken.add(position + 1)
            things.append((position, position + 1, pair))
            continue
        cue = table.cue_english(keys[position - 1]) if label and position in label.cue_words else None
        english = (cue, *sorted(table.CUE_FORMS[cue] - {cue})) if cue else _things_at(view, full_id, position, None, (), names)
        if english:
            things.append((position, position, english))
    return things


def more_after(view: RecipeView, full_id: str, label: Label | None) -> int | None:
    """Where "aur" means more: after the thing, right before the verb ("namak aur daalo"). "Aur" between
    two things, or at the start of a sentence, is only "and"."""
    keys = view.keys(full_id)
    actions = set(label.action_words) if label else set()
    return next((position for position, key in enumerate(keys, start=1) if key in table.AND_OR_MORE
                 and position > 1 and position + 1 in actions), None)


@dataclass(frozen=True)
class LetIt:
    """ "Chatakne dijiye": fixed phrases with "let"."""

    must: tuple[str, ...] = ()  # nothing else in the sentence would say it
    may: tuple[str, ...] = ()  # "let it cook", where "cook" alone is right too
    units: frozenset[str] = frozenset()  # "do seeti aane do": the units that get "wait for"


def let_it(view: RecipeView, full_id: str) -> LetIt:
    keys = view.keys(full_id)
    must, may, units = [], [], set()
    measured = {reading.unit for reading in view.readings(full_id) if reading.unit_kind is UnitKind.EVENT}
    for index, (key, after) in enumerate(pairwise(keys)):
        if after not in words.GIVE_AFTER_NE:
            continue
        cues = {table.cue_english(other) for other in keys[:index]}
        if key in table.COMES:
            units |= measured & set(table.LET_UNITS)
            if "boil" in cues and "boil" not in units:
                must.append(table.LET_CUES["boil"])
        elif table.cue_english(key) in table.LET_CUES and not table.verb_names(key) & table.LET_VERBS:
            must.append(table.LET_CUES[table.cue_english(key)])
        else:
            said = table.verb_names(key) | (table.verb_names(keys[index - 1]) if index and key in words.HO else set())
            may += [table.LET_IT + verb for verb in sorted(said & table.LET_VERBS)]
    return LetIt(tuple(must), tuple(may), frozenset(units))
