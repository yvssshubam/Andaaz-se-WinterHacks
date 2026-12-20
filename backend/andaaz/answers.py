"""Her answers on the review screen, and what each one changes.

An answer is saved under the key of its question (contracts.question_key), which stays the same when
the recipe is built again. Answers never touch the recording or her words: they become CheckSettings,
the recipe is built again from the saved labels, and the checker runs on it. One answer can settle
several lines, because the same build reads it everywhere.

| Question | Her answer becomes |
| --- | --- |
| about an amount (it has answer_to) | amount_answers, read by the number parser |
| sensitive amount: "chhoti / poori chutki", "haan, itna hi" | sensitive_answers, by ingredient |
| "aise", how full, same fill, title, servings | their own field |
| which step, which pan | the ingredient moves there, the pan is confirmed |
| which of her utensils | a confirmed link, the only kind that may lead to grams |
| anything code cannot read as a value | her words, shown beside the line. That line gets no grams |

A skip changes nothing and never replaces an answer she gave before.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from andaaz.contracts import Fill, Line, Question, from_plain, to_plain
from andaaz.cook_memory import CookMemory, Learned
from andaaz.fill_habit import CHOICES as FILLS
from andaaz.grams import FILL_NOT_SAID, SAME_FILL
from andaaz.kitchen_set import Confirmation
from andaaz.palm import PalmRatio
from andaaz.recipe_info import SERVINGS_NOT_CLEAR, TITLE_NOT_CLEAR
from andaaz.sensitive import NOT_A_YES
from andaaz.servings import answered_servings
from andaaz.utensil_links import WHICH_UTENSIL
from andaaz.view import CheckSettings, FillPick, SavedAnswer

LONGEST_ANSWER = 300
TIP_KINDS = ("tip_how_long", "tip_how_much")
# Only a tap can answer these: a typed sentence would have to be guessed at
TAP_ONLY = frozenset({FILL_NOT_SAID, SAME_FILL, WHICH_UTENSIL})


class NotAnAnswer(ValueError):
    """The answer does not fit its question. The message never holds her words."""


@dataclass(frozen=True)
class HerAnswer:
    key: str
    kind: str
    value: str | None = None  # a button's value, or what she typed, exactly
    typed: bool = False
    skipped: bool = False
    place: str | None = None  # answer_to, or the full id of the line
    about: str | None = None
    offered: tuple[str, ...] = ()  # the choices she had
    # For a typed answer about a step or a pan: the choice the model thinks she means. It is shown
    # to her for one tap and changes nothing until then.
    suggestion: str | None = None

    @property
    def given(self) -> bool:
        return self.value is not None


def answer(question: Question, tapped: str | None = None, typed: str | None = None) -> HerAnswer:
    """One of the two. A tap must be one of the choices she was shown."""
    if (tapped is None) == (typed is None):
        raise NotAnAnswer("give one tapped or one typed answer")
    if tapped is not None and tapped not in question.choices:
        raise NotAnAnswer("not one of the choices of this question")
    value = tapped if tapped is not None else typed.strip()
    if typed is not None:
        if question.kind in TAP_ONLY or (question.kind == "sensitive_amount" and not question.answer_to):
            raise NotAnAnswer("this question has buttons only")
        if not value or len(value) > LONGEST_ANSWER:
            raise NotAnAnswer("the answer is empty or too long")
        if question.kind == SERVINGS_NOT_CLEAR:
            _number_of_people(value)
    return HerAnswer(question.key, question.kind, value, typed is not None,
                     place=question.answer_to or question.segment_id, about=question.about,
                     offered=question.choices)


def skip(question: Question, before: HerAnswer | None = None) -> HerAnswer:
    """A "no, that is not what I said" stays, so the heard amount never comes back."""
    if before is not None:
        return replace(before, skipped=True)
    return HerAnswer(question.key, question.kind, skipped=True,
                     place=question.answer_to or question.segment_id, about=question.about)


def _number_of_people(value: str) -> None:
    try:
        answered_servings(value)
    except (ValueError, ZeroDivisionError):
        raise NotAnAnswer("not a number of people") from None


def with_answers(settings: CheckSettings, answers: Iterable[HerAnswer]) -> CheckSettings:
    amounts, sensitive = dict(settings.amount_answers), dict(settings.sensitive_answers)
    textures, fills = dict(settings.texture_answers), dict(settings.fill_answers)
    same_fill, hers = dict(settings.same_fill_answers), dict(settings.her_answers)
    title, servings = settings.title_answer, settings.servings_answer
    for given in answers:
        if not given.given or given.kind in TIP_KINDS or given.kind == WHICH_UTENSIL:
            continue  # tips stand on their own; a utensil is a link (confirmations)
        if given.key.split("|")[1].partition("/")[2]:  # "P1S2/1": an amount
            amounts[given.place] = given.value
        elif given.kind == "sensitive_amount":
            sensitive[given.about] = given.value
        elif given.kind == "aise_needs_an_answer":
            textures[given.place] = given.value
        elif given.kind == FILL_NOT_SAID:
            fills[given.about] = Fill(given.value)
        elif given.kind == SAME_FILL:
            same_fill[given.place] = given.value == "haan"
        elif given.kind == TITLE_NOT_CLEAR:
            title = given.value
        elif given.kind == SERVINGS_NOT_CLEAR:
            servings = given.value
        else:
            hers[given.key] = given.value
    return replace(settings, amount_answers=amounts, sensitive_answers=sensitive,
                   texture_answers=textures, fill_answers=fills, same_fill_answers=same_fill,
                   her_answers=hers, title_answer=title, servings_answer=servings)


def with_memory(settings: CheckSettings, memory: CookMemory, recipe_id: str) -> CheckSettings:
    """What she taught in her other recipes. It can save a question; it never allows grams."""
    earlier = memory.earlier(recipe_id)
    return replace(
        settings, aliases={**settings.aliases, **memory.aliases},
        saved_sensitive=tuple(saved for row in earlier for saved in row.sensitive),
        fill_picks=tuple(pick for row in earlier for pick in row.fills))


def confirmations(answers: Iterable[HerAnswer], recipe_id: str) -> list[Confirmation]:
    """Her taps on "which utensil?" in this recipe."""
    return [Confirmation(recipe_id, given.about, given.value, frozenset(given.offered))
            for given in answers if given.kind == WHICH_UTENSIL and given.given]


def cooks_tips(answers: Iterable[HerAnswer]) -> dict[str, str]:
    """Her words, shown apart from what the recording showed. Never turned into a time or an amount."""
    return {given.key: given.value for given in answers if given.kind in TIP_KINDS and given.given}


def learned_from(answers: Iterable[HerAnswer], recipe_id: str, dish_kind: str,
                 lines: Iterable[Line], palms: tuple[tuple[str, PalmRatio], ...] = ()) -> Learned:
    """What her answers here say about her other recipes. Only taps: typed words stay here.
    palms: from utensil_links.taught."""
    answers = [given for given in answers if given.given]
    amounts = {(line.segment_id, line.ingredient): line.amount_text for line in lines}
    return Learned(
        sensitive=tuple(
            SavedAnswer(given.about, dish_kind, amounts[given.place, given.about], given.value)
            for given in answers if given.kind == "sensitive_amount" and not given.typed
            and given.value not in NOT_A_YES and amounts.get((given.place, given.about))),
        fills=tuple(FillPick(recipe_id, given.about, Fill(given.value)) for given in answers
                    if given.kind == FILL_NOT_SAID and given.value in FILLS),
        utensils=tuple(confirmations(answers, recipe_id)), palms=palms)


def to_saved(answers: Mapping[str, HerAnswer]) -> dict:
    return {key: to_plain(given) for key, given in answers.items()}


def from_saved(saved: Mapping[str, dict]) -> dict[str, HerAnswer]:
    return {key: from_plain(HerAnswer, dict(row)) for key, row in saved.items()}


def asked_again(before: HerAnswer) -> Question:
    """The question as it was, for an answer she changes. The build may not raise it any more."""
    is_amount = "/" in (before.place or "")
    return Question(0, before.kind, None if is_amount else before.place, "", choices=before.offered,
                    answer_to=before.place if is_amount else None, about=before.about)


def question_from_item(item: Mapping) -> Question:
    """What an answer needs of a saved QUESTION# or TIP# item."""
    return Question(int(item["question_number"]), item["kind"], item.get("segment_id"), "",
                    choices=tuple(item.get("choices") or ()), blocking=bool(item.get("blocking")),
                    answer_to=item.get("answer_to"), about=item.get("about"))
