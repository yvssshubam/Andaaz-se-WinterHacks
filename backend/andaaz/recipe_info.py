"""The recipe's title and servings, read by code from her words (issues 20 and 21).

A title is set only from "aaj ... banayenge", "aaj ki recipe hai ..." or "aaj ki recipe
... hai", in her exact words. Several dish names, "ke saath", a named pan or any other shape leaves the title
empty and only asks. Nothing is ever made up: with no words of hers, the title stays
empty and she may type one. Title and servings are separate, and neither blocks publishing.
"""

from dataclasses import dataclass

from andaaz.contracts import (
    AmountReading,
    Button,
    ReadingStatus,
    SegmentType,
    UnitKind,
    VesselEvent,
)
from andaaz.numbers import read_amounts
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules import question_words
from andaaz.rules.size_words import MINE, is_supposing
from andaaz.rules.title_words import (
    DESCRIBES,
    FRAME,
    IS,
    MAKE_ENDINGS,
    NOT_A_NAME,
    RECIPE,
    SAATH,
    SAYS_MORE,
    SHOW_STEMS,
    STEP_NOT_TITLE,
    TIME_OF_DAY,
    TITLE_VERB_STEMS,
)
from andaaz.servings import (
    Servings,
    answered_servings,
    base_servings,
    servings_in,
    stated_servings,
)
from andaaz.text import EDGE_PUNCTUATION, match_key
from andaaz.view import Issue, Level, RecipeView

TITLE_NOT_CLEAR, SERVINGS_NOT_CLEAR = "title_not_clear", "servings_not_clear"
MOST_TITLE_WORDS = 5
JOINS = numbers.AND | numbers.YA
GOING_ON = frozenset(map(match_key, ("रहा", "रही", "रहे", "raha", "rahi", "rahe")))


@dataclass(frozen=True)
class TitleReading:
    """What one line says about the dish name, always in her words."""

    choices: tuple[str, ...]  # one name, or several to pick from
    prefilled: str | None  # a guess for the question, shown as one
    clear: bool  # one name, in an approved sentence shape
    approved_shape: bool  # "aaj ... bana...", "aaj ki recipe hai ..." or "aaj ki recipe ... hai"


@dataclass(frozen=True)
class RecipeInfo:
    title: str | None = None  # None: left empty, never a made-up or general name
    servings: Servings | None = None  # None: the card scales only relatively
    title_question: Issue | None = None  # always there while the title is empty
    servings_question: Issue | None = None  # only when she said something unclear


# Reading one line

def read_title(said: list[str]) -> TitleReading | None:
    """None when the line names no dish, or says what she is not making."""
    keys = [match_key(word) for word in said]
    if set(keys) & words.NEGATION:
        return None
    found = _after_recipe_is(keys) or _around_the_verb(keys)
    if found is None:
        return None
    positions, approved, certain = found
    dropped = _servings_and_for_whom(said, keys)
    runs = _runs([p for p in positions if p not in dropped], said, keys)
    if not runs:
        return None
    names = [_name(said, run) for run in runs]
    prefilled = names[-1]  # the words right beside "banayenge"
    whole = range(runs[0][0], runs[-1][-1] + 1)
    between = {keys[p] for p in whole if not any(p in run for run in runs)}
    listed = any(said[p].endswith(",") for p in whole[:-1])  # "matar pulao, raita"
    if len(runs) > 1 and (between & JOINS or listed):
        one_phrase = between <= numbers.AND  # "aaloo aur gobhi ki sabzi" may be one dish
        choices = (*names, _name(said, whole)) if one_phrase else tuple(names)
        return TitleReading(choices, None, False, approved)
    split = _split_point(keys, runs[-1])
    if split:
        before, joiner, after = split
        if not after:
            return TitleReading((prefilled,), prefilled, False, approved)
        guess = _name(said, after)
        with_it = (_name(said, before), prefilled) if joiner in SAATH and before else ()
        return TitleReading((guess, *with_it), guess, False, approved)
    clear = (
        approved and certain and len(runs) == 1 and len(runs[0]) <= MOST_TITLE_WORDS
        and not any(_is_a_hedge(said[p]) for p in range(len(said)) if p not in dropped)
        and not set(keys) & STEP_NOT_TITLE
        and not {keys[p] for p in runs[0]} & (MINE | numbers.COOKWARE)
        and not any(_is_an_action(keys[p]) for p in runs[0])
        and not _other_numbers(said)
    )
    return TitleReading((prefilled,), prefilled, clear, approved)


def gives_recipe_info(said: list[str]) -> bool:
    """A line about the title, the servings or both, and nothing that goes in the pan.
    One strict reader for the labeller and the checker."""
    if _other_numbers(said):
        return False
    title = read_title(said)
    if title and title.approved_shape:
        return True
    if not servings_in(said):
        return False
    keys = [match_key(word) for word in said]
    served = _servings_and_for_whom(said, keys)
    frame = words.FUNCTION_WORDS | FRAME | RECIPE | numbers.AFTER_SERVING
    return title is not None or all(keys[p] in frame or is_supposing(said[p])
                                    for p in range(len(keys)) if p not in served)


def _after_recipe_is(keys: list[str]) -> tuple[list[int], bool, bool] | None:
    """ "Aaj ki recipe hai matar pulao". With "hai" at the end,
    see _recipe_then_is."""
    recipe = next((p for p, key in enumerate(keys) if key in RECIPE), None)
    if recipe is None or not set(keys[:recipe]) & words.TODAY or not keys[recipe + 1:]:
        return None
    if keys[recipe + 1] not in words.COPULA:
        return _recipe_then_is(keys, recipe)
    rest = _without_frame(keys, range(recipe + 2, len(keys)))
    return rest, True, not (rest and keys[rest[-1]] in numbers.KA)


def _recipe_then_is(keys: list[str], recipe: int) -> tuple[list[int], bool, bool] | None:
    """ "Aaj ki recipe matar pulao hai". "Aaj ki recipe bahut aasaan hai" has the same shape
    and names no dish, so one word alone ("poha", or a describing word missing from the
    table) only pre-fills the question."""
    is_at = next((p for p in range(recipe + 1, len(keys)) if keys[p] in IS), None)
    if is_at is None or keys[recipe + 1] in numbers.KA | numbers.INSIDE or \
            set(keys[recipe + 1:is_at]) & SAYS_MORE:
        return None  # "aaj ki recipe mein paneer hai", "aaj ki recipe jaldi ban jaati hai"
    named = _without_frame(keys, range(recipe + 1, is_at))
    after = [p for p in _without_frame(keys, range(is_at + 1, len(keys)))
             if keys[p] not in numbers.PARTICLES]
    if after and set(keys[is_at + 1:]) & JOINS:
        return [*named, *after], True, False  # "matar pulao hai aur raita bhi"
    own_words = [p for p in named
                 if keys[p] not in DESCRIBES | NOT_A_NAME | numbers.KA | numbers.PARTICLES]
    certain = not after and len(own_words) > 1 and keys[named[-1]] not in numbers.KA | DESCRIBES
    return named, True, certain


def _around_the_verb(keys: list[str]) -> tuple[list[int], bool, bool] | None:
    """ "Aaj hum matar pulao banayenge", "aaj hum banayenge matar pulao"."""
    verbs = [p for p, key in enumerate(keys) if _makes(key)]
    if not verbs:
        return None
    verb = verbs[-1]  # "banana shake banayenge": the last one is the verb
    if numbers.is_command(keys[verb]) or (
            keys[verb] in words.MAKE_STEMS and not set(keys[verb + 1:verb + 2]) & GOING_ON):
        return None  # "paste bana lo" is a step
    before = _without_frame(keys, range(verb))
    after = _without_frame(keys, [p for p in range(verb + 1, len(keys))
                                  if keys[p] not in words.AUX | numbers.KA | numbers.PARTICLES])
    finite = keys[verb][-2:] not in {"ना", "na"} or _shows(keys[verb + 1:verb + 2])
    today = bool(set(keys[:verb]) & words.TODAY)
    if before and any(keys[p] not in JOINS for p in after):
        return [*before, *after], today, False  # "pulao banayenge aur raita bhi"
    if before:
        return before, today, True
    return (after, today, finite) if finite else None


def _makes(key: str) -> bool:
    return any(key.startswith(stem) and key[len(stem):] in MAKE_ENDINGS
               for stem in words.MAKE_STEMS)


def _shows(keys: list[str]) -> bool:
    return any(key.startswith(tuple(SHOW_STEMS)) for key in keys)


def _without_frame(keys: list[str], positions) -> list[int]:
    """Leaves out "aaj hum aapko", greetings, "ki recipe" and "seekhenge"."""
    kept = []
    for p in positions:
        recipe_after = keys[p] in numbers.KA and keys[p + 1:p + 2] and keys[p + 1] in RECIPE
        inside_recipe = keys[p] in numbers.INSIDE and p and keys[p - 1] in RECIPE
        since_morning = keys[p] in TIME_OF_DAY and set(keys[p + 1:p + 2]) & numbers.SE
        if not (keys[p] in FRAME | RECIPE or recipe_after or inside_recipe
                or since_morning or _shows([keys[p]])):
            kept.append(p)
    return kept


def _servings_and_for_whom(said: list[str], keys: list[str]) -> set[int]:
    """Positions of "4 logon ke liye" and "sabke liye"."""
    dropped = {p - 1 for reading in read_amounts(said)
               if reading.unit_kind is UnitKind.PEOPLE for p in reading.positions}
    dropped |= {p - 1 for p in dropped if p and p - 1 not in dropped and _is_a_hedge(said[p - 1])}
    for p, key in enumerate(keys):
        if key in words.FOR and p:
            dropped |= {p, p - 1}
            if keys[p - 1] in numbers.KA and p > 1 and p - 2 not in dropped:
                dropped.add(p - 2)
            if keys[p - 1] in numbers.KA and p > 2 and is_supposing(said[p - 2]):
                dropped.add(p - 3)  # "4 logon ke aaspaas ke liye"
    return dropped


def _runs(positions: list[int], said: list[str], keys: list[str]) -> list[list[int]]:
    """Names split at "aur", "ya", commas and gaps, without "kuchh", "ek" or "jaldi se" around them."""
    runs: list[list[int]] = []
    for p in positions:
        if keys[p] in JOINS:
            runs.append([])
        elif runs and runs[-1] and runs[-1][-1] == p - 1 and not said[p - 1].endswith(","):
            runs[-1].append(p)
        else:
            runs.append([p])
    for run in runs:
        while run and keys[run[0]] in NOT_A_NAME | numbers.KA | numbers.SE | numbers.PARTICLES:
            run.pop(0)
        while run and keys[run[-1]] in NOT_A_NAME | numbers.KA | numbers.PARTICLES:
            run.pop()
    nothing = DESCRIBES | NOT_A_NAME | numbers.KA | numbers.PARTICLES
    return [run for run in runs if any(keys[p] not in nothing for p in run)]


def _split_point(keys: list[str], run: list[int]):
    """ "Chai ke saath pakode" and "cooker mein pulao": what is before and after."""
    for index, p in enumerate(run):
        if keys[p] in SAATH | words.PLACE_AFTER:
            before = run[:index]
            while before and keys[before[-1]] in numbers.KA:
                before = before[:-1]
            return before, keys[p], run[index + 1:]
    return None


def _is_an_action(key: str) -> bool:
    """ "Pyaaz kaatkar pulao": a verb, so this is more than a name. "Bhuna chicken" is one."""
    if key in words.NOT_VERBS:
        return False
    return key in words.KAR or not words.is_participle(key) and any(
        key.startswith(stem) and key[len(stem):] in words.ENDINGS for stem in TITLE_VERB_STEMS)


def _is_a_hedge(word: str) -> bool:
    return is_supposing(word) or match_key(word) in words.HEDGES


def _other_numbers(said: list[str]) -> list[AmountReading]:
    """Amounts, times and unclear numbers: such a line is about more than the dish."""
    return [reading for reading in read_amounts(said)
            if reading.unit_kind is not UnitKind.PEOPLE
            and reading.status is not ReadingStatus.NOT_AMOUNT]


def _name(said: list[str], positions) -> str:
    return " ".join(said[p] for p in positions).strip(EDGE_PUNCTUATION)


# The whole recipe

def recipe_info(view: RecipeView) -> RecipeInfo:
    title, title_question = _title(view)
    servings, servings_question = _servings(view)
    return RecipeInfo(title, servings, title_question, servings_question)


def _title(view: RecipeView) -> tuple[str | None, Issue | None]:
    answer = (view.settings.title_answer or "").strip()
    if answer:
        return answer, None  # typed or picked by her
    readings = _title_lines(view)
    names = {tuple(match_key(word) for word in reading.choices[0].split())
             for _, reading in readings}
    if readings and len(names) == 1 and all(reading.clear for _, reading in readings):
        return readings[0][1].choices[0], None
    if not readings:
        return None, _empty_title()
    choices = tuple(dict.fromkeys(name for _, reading in readings for name in reading.choices))
    prefilled = readings[0][1].prefilled if len(readings) == 1 or len(choices) == 1 else None
    return None, view.issue(
        TITLE_NOT_CLEAR, Level.QUESTION, readings[0][0], "no single clear dish name in her words",
        suggested_words=prefilled, choices=choices,
        buttons=tuple(Button(name, name, name) for name in choices))


def _title_lines(view: RecipeView) -> list[tuple[str, TitleReading]]:
    """Lines labelled recipe_info. With none, "matar pulao banayenge" said before any
    cooking, in a line nobody placed, may pre-fill the question."""
    labelled, loose = [], []
    cooking = False
    for full_id in view.ids:
        label = view.trusted.get(full_id)
        cooking = cooking or (label is not None and label.vessel_event is VesselEvent.ADD)
        is_info = label is not None and label.type is SegmentType.RECIPE_INFO
        if not is_info and (label is not None or cooking):
            continue
        reading = read_title(view.words(full_id))
        if reading:
            (labelled if is_info else loose).append((full_id, reading))
    return labelled or [(full_id, TitleReading(reading.choices, reading.prefilled, False, False))
                        for full_id, reading in loose]


def _empty_title() -> Issue:
    """She named no dish. The field stays empty, with nothing pre-filled."""
    hindi, hinglish = question_words.wording(TITLE_NOT_CLEAR)
    return Issue(TITLE_NOT_CLEAR, Level.QUESTION, hindi, hinglish=hinglish,
                 log_detail="she named no dish")


def _servings(view: RecipeView) -> tuple[Servings | None, Issue | None]:
    if view.settings.servings_answer:
        return answered_servings(view.settings.servings_answer), None
    tapped = view.settings.tapped_servings
    base, stated = base_servings(view, tapped), stated_servings(view)
    if base is not None or not stated:
        return base, None
    choices = tuple(dict.fromkeys(choice for said in stated for choice in said.choices))
    if tapped is not None:
        choices = tuple(dict.fromkeys((*choices, str(tapped))))
    first = stated[0]
    agreed = tapped is None and len({(said.low, said.high, said.unit) for said in stated}) == 1
    return None, view.issue(
        SERVINGS_NOT_CLEAR, Level.QUESTION, first.segment_id,
        f"servings not set: {', '.join(said.doubt or 'clear' for said in stated)}",
        suggested_words=first.prefilled if agreed else None, choices=choices,
        buttons=tuple(Button(choice, choice, choice) for choice in choices),
        words={"her_words": " ".join(view.words(first.segment_id))})
