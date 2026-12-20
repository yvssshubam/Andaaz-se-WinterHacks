"""Which questions she is asked: the choice code makes, and how a choice by the model is read.

A question she is not asked is treated as skipped: her words and clip, no grams, marked unconfirmed,
and she can still tap it to answer (user's decision, 2026-12-20). Nothing is left out silently.

The code's choice is always made and saved first. The model's choice only takes its place when it
passes every check here, so without a model, or with a bad answer, she is still asked.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from andaaz.checker.report import AMOUNT_QUESTIONS
from andaaz.contracts import Question
from andaaz.findings import MAX_CORRECTION_QUESTIONS, TARGET_CORRECTION_QUESTIONS
from andaaz.numbers import read_amounts
from andaaz.text import match_key
from andaaz.timeline import STEP_QUESTIONS
from andaaz.utensil_links import WHICH_UTENSIL

MAX_TIPS = 3
BY_CODE, BY_MODEL = "rules", "model"
# One tap may answer these for several lines at once: the same choices, the same kind of question.
# Never an amount: each amount is heard, asked and confirmed on its own.
CAN_SHARE_A_CARD = frozenset({"which_pan", "forgot_where", "when_added", "recap_only",
                              "prep_never_added"})
# Where a guess may be pre-filled for her to confirm. Never an amount, a pinch, a fill or a title.
CAN_BE_PREFILLED = frozenset({*STEP_QUESTIONS, "prep_never_added", "which_pan", "transfer_source",
                              WHICH_UTENSIL})


ENGLISH_NUMBERS = frozenset(map(match_key, ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "fifteen", "twenty", "thirty", "half", "quarter", "double", "triple", "dozen"]))


class PlanRefused(ValueError):
    """Why the model's plan is not used, in words it can act on. Never her words."""


@dataclass(frozen=True)
class Card:
    """One question on the review screen, by question key."""

    question: str
    also: tuple[str, ...] = ()  # answered by the same tap
    prefill: str | None = None  # a guess, shown as one: the app's, or one of the choices


@dataclass(frozen=True)
class QuestionPlan:
    cards: tuple[Card, ...]
    tips: tuple[str, ...] = ()  # question keys
    chosen_by: str = BY_CODE
    note: str = ""  # why, in the model's words. For the builder only, never shown to her

    @property
    def asked(self) -> tuple[str, ...]:
        return tuple(key for card in self.cards for key in (card.question, *card.also))


def choose(questions: Sequence[Question], tips: Sequence[Question],
           closed: Collection[str] = (), cards_before: Sequence[Sequence[str]] = (),
           tips_before: Collection[str] = ()) -> QuestionPlan:
    """The code's choice: what she was asked and has not answered; then, up to the limit, questions
    that publishing waits for and unclear amounts; then others up to the target. questions come in
    the order to ask (view.Priority), and the cards keep it.

    closed: questions she skipped, or that were left out before. The checker itself stops raising the
    answered ones.
    cards_before: every card this recipe has shown her, each with the keys it asked about. A "nahi"
    that leads to "how much was it?" is the same question, so it takes no new place."""
    asked_before = {key for card in cards_before for key in card}
    open_now = [question for question in questions if question.key not in closed]
    new = [question for question in open_now if question.key not in asked_before]
    room = max(0, MAX_CORRECTION_QUESTIONS - len(cards_before))
    target = max(0, TARGET_CORRECTION_QUESTIONS - len(cards_before))
    needed = [question for question in new if question.blocking]
    needed = (needed + [question for question in new if not question.blocking and is_amount(question)])[:room]
    others = [question for question in new if not question.blocking and not is_amount(question)]
    chosen = {question.key for question in (*needed, *others[:max(0, target - len(needed))])}
    tip_room = max(0, MAX_TIPS - len(tips_before))
    open_tips = [tip.key for tip in tips if tip.key not in closed]
    return QuestionPlan(
        cards=tuple(Card(question.key, prefill=question.prefilled) for question in open_now
                    if question.key in asked_before or question.key in chosen),
        tips=(*(key for key in open_tips if key in tips_before),
              *[key for key in open_tips if key not in tips_before][:tip_room]))


def is_amount(question: Question) -> bool:
    """About how much. These may go past the target, up to the limit (user, 2026-12-20)."""
    return question.answer_to is not None or question.kind in AMOUNT_QUESTIONS


def must_ask(questions: Sequence[Question], ours: QuestionPlan) -> frozenset[str]:
    """Blocking questions the code asks. With more than six, the later ones find no room, and are
    published in her words, marked unconfirmed."""
    return frozenset(question.key for question in questions if question.blocking) & frozenset(ours.asked)


def nothing_to_decide(questions: Sequence[Question], tips: Sequence[Question], plan: QuestionPlan) -> bool:
    """The code's choice asks everything already, so a request to the model would be wasted."""
    return len(plan.asked) == len(questions) and len(plan.tips) == len(tips)


def read_plan(answer: Mapping, questions: Sequence[Question], tips: Sequence[Question],
              must: Collection[str] = ()) -> QuestionPlan:
    """The model's ask_cook call, refused unless it keeps to every limit. It points at question
    numbers; every text and choice is ours, and so is the order she sees them in."""
    by_number = {question.question_number: question for question in questions}
    tips_by_number = {tip.question_number: tip for tip in tips}
    cards, seen = [], set()
    for row in answer["questions"]:
        first = _known(by_number, row["question"], "question")
        also = [_known(by_number, number, "question") for number in row["also"]]
        for one in (first, *also):
            if one.key in seen:
                raise PlanRefused(f"question {one.question_number} is in the plan twice")
            seen.add(one.key)
        _check_sharing(first, also)
        place = min(one.question_number for one in (first, *also))
        cards.append((place, Card(first.key, tuple(one.key for one in also),
                                  _prefill(first, row["prefill"]))))
    if len(cards) > MAX_CORRECTION_QUESTIONS:
        raise PlanRefused(f"{len(cards)} questions are too many: at most {MAX_CORRECTION_QUESTIONS}")
    missing = sorted(question.question_number for question in questions
                     if question.key in must and question.key not in seen)
    if missing:
        raise PlanRefused(f"questions that must be asked are missing: {', '.join(map(str, missing))}")
    chosen_tips = [_known(tips_by_number, number, "tip").key for number in answer["tips"]]
    if len(set(chosen_tips)) < len(chosen_tips):
        raise PlanRefused("a tip is in the plan twice")
    if len(chosen_tips) > MAX_TIPS:
        raise PlanRefused(f"{len(chosen_tips)} tips are too many: at most {MAX_TIPS}")
    in_order = [card for _, card in sorted(cards, key=lambda row: row[0])]
    return QuestionPlan(tuple(in_order), tuple(chosen_tips), BY_MODEL, _note(answer["note"]))


def _note(note: str) -> str:
    """Only the builder reads it. The note is the one place where the model writes freely, so a note
    with a number in it is not kept: that number would trace to nothing."""
    words = note.split()
    has_number = any(letter.isdigit() for letter in note) or bool(read_amounts(words)) or \
        any(match_key(word) in ENGLISH_NUMBERS for word in words)
    return "" if has_number else " ".join(words)[:300]


def _known(by_number: Mapping[int, Question], number: int, what: str) -> Question:
    if number not in by_number:
        raise PlanRefused(f"there is no {what} {number}")
    return by_number[number]


def _check_sharing(first: Question, also: Sequence[Question]) -> None:
    for other in also:
        if first.kind not in CAN_SHARE_A_CARD or other.kind != first.kind or \
                not first.choices or other.choices != first.choices:
            raise PlanRefused(f"question {other.question_number} cannot share a card with question "
                              f"{first.question_number}: not the same kind with the same choices")


def _prefill(question: Question, wanted: str | None) -> str | None:
    """The app's own guess stays unless the model gives another one she can see and change."""
    if wanted is None:
        return question.prefilled
    if question.kind not in CAN_BE_PREFILLED:
        raise PlanRefused(f"question {question.question_number} may not be pre-filled")
    if wanted not in question.choices:
        raise PlanRefused(f"the prefill of question {question.question_number} is not one of its choices")
    return wanted
