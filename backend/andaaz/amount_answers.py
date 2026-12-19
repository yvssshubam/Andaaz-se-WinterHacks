"""Her answer to "did you say this?" and to "how much was it?" (user's decision, 2026-12-19).

Her recorded words never change. An answer is kept beside them in CheckSettings.amount_answers,
under the answer_to key of the question:
- "haan, yahi kaha tha": the amount in the question is hers;
- "nahi, kuchh aur kaha tha": the heard amount is never shown or used again, and she is asked
  how much it was, with her clip, until she says. A skip must not overwrite this answer;
- anything else is the amount she typed, shown exactly as she wrote it.
So a line is never left without an amount and without an open question.
"""

from andaaz.contracts import AmountReading, Line, ReadingStatus
from andaaz.numbers import read_amounts
from andaaz.rules import number_words as numbers
from andaaz.rules.question_words import BUTTONS
from andaaz.text import match_key
from andaaz.view import RecipeView

SAID_IT, NOT_THIS = "haan, yahi kaha tha", "nahi, kuchh aur kaha tha"
DID_YOU_SAY_THIS = (SAID_IT, NOT_THIS)
SKIP = "skip"
# What the card shows, next to her clip, while the real amount is not known
AMOUNT_UNCLEAR = "amount unclear"
YES_NO_WORDS = frozenset(map(match_key, ("हाँ", "नहीं", "haan", "nahi", "yes", "no")))


def answer_key(full_id: str, positions: tuple[int, ...]) -> str:
    """One line may hold two amounts, so the first word of the amount is part of the key. For
    an ingredient with no amount it is the first word of its name."""
    return f"{full_id}/{positions[0]}"


def her_answer(view: RecipeView, full_id: str, positions: tuple[int, ...]) -> str | None:
    """None: not answered. A typed "haan", or the value of another button, is no amount, so it
    counts as "not this" and the question stays open."""
    answer = view.settings.amount_answers.get(answer_key(full_id, positions), "").strip()
    if answer in {"", SKIP}:
        return None
    if answer not in DID_YOU_SAY_THIS and (answer in BUTTONS or match_key(answer) in YES_NO_WORDS):
        return NOT_THIS
    return answer


def is_denied(view: RecipeView, full_id: str, reading: AmountReading) -> bool:
    return her_answer(view, full_id, reading.positions) == NOT_THIS


def is_settled(view: RecipeView, full_id: str, reading: AmountReading) -> bool:
    """She confirmed this amount, or typed the real one."""
    answer = her_answer(view, full_id, reading.positions)
    if answer == SAID_IT:  # a "yes" settles only an amount that was in the question
        return reading.status is ReadingStatus.PARSED or guess_for(view, full_id, reading) is not None
    return answer not in {None, NOT_THIS}


def waits_for_her_amount(view: RecipeView, full_id: str) -> bool:
    """An amount on this line is misheard, unclear or "not this", and not settled yet."""
    return any(
        is_denied(view, full_id, reading)
        or (reading.status in {ReadingStatus.SUSPECT, ReadingStatus.UNPARSED}
            and not is_settled(view, full_id, reading))
        for reading in view.readings(full_id))


def answer_for_card(view: RecipeView, line: Line) -> str | None:
    """What the card shows instead of the heard amount. None when the heard one stands."""
    positions = line.amount.positions if line.amount else line.ingredient_words
    if not positions or line.segment_id not in view.segments:
        return None
    answer = her_answer(view, line.segment_id, positions)
    if answer == NOT_THIS:
        return AMOUNT_UNCLEAR
    if answer == SAID_IT:
        return guess_for(view, line.segment_id, line.amount) if line.amount else None
    return answer


def amount_in(text: str | None) -> AmountReading | None:
    """The one amount in words she typed or confirmed, read by the number parser. None for
    "thoda sa" or anything unclear: the card keeps her words, and nothing is worked out."""
    readings = [reading for reading in read_amounts((text or "").split())
                if reading.status is not ReadingStatus.NOT_AMOUNT]
    return readings[0] if len(readings) == 1 and readings[0].is_ingredient_amount else None


def guess_for(view: RecipeView, full_id: str, reading: AmountReading) -> str | None:
    """ "35 katori" is asked as "saadhe teen katori?": the likely number with her unit. "Ek
    chhutti" is the other way round: her number with the likely unit."""
    likely = reading.suggested_words
    if likely is None:
        return None
    said = view.said(full_id, reading.positions).split()
    if match_key(likely) in numbers.UNITS:
        return " ".join([*(word for word in said if match_key(word) not in
                           numbers.MIXED_UP_CHUTKI), likely])
    return " ".join([likely, *(word for word in said if match_key(word) in numbers.UNITS
                               or match_key(word) in numbers.UNIT_SIZES)])
