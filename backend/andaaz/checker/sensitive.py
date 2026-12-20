"""Sensitive amounts: every one is flagged, and each ingredient gets one blocking question."""

from collections.abc import Iterable

from andaaz.amount_answers import DID_YOU_SAY_THIS
from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import ReadingStatus
from andaaz.sensitive import (
    CHANGE_IT,
    YES,
    Sensitive,
    SensitiveLine,
    her_amount,
    is_pinch,
    unsure_words,
)

PINCH_CHOICES = ("chhoti chutki (a few grains)", "poori chutki")
AMOUNT_CHOICES = (YES, CHANGE_IT)
NOTES = {
    "confirmed": "she confirmed this amount.",
    "saved": "she confirmed the same amount in an earlier recipe: {answer}.",
    "real_amount": "she gave it in real units.",
    "her_amount": "she confirmed or gave this amount in her answer.",
    "amount_question": "the question about this amount comes first.",
    "same_question": "the question on its first line covers this one.",
    "not_added_here": "named here, but not added in this line.",
    "not_understood": "in a line that was not understood.",
}


def sensitive_amounts(view: RecipeView, sensitive: Sensitive) -> Iterable[Issue]:
    for line in sensitive.lines:
        if line.ask:
            yield _question(view, line)
        else:
            reason = NOTES[line.why_not].format(answer=line.saved_answer)
            yield view.issue("sensitive_line", Level.NOTE, line.segment_id,
                             f"{line.ingredient} is sensitive here ({line.reason}): {reason}")


def _question(view: RecipeView, line: SensitiveLine) -> Issue:
    """How much, when she gave no amount or wants to change it. "Did you say this?" first
    when Transcribe was unsure: a yes to a pinch then asks which pinch."""
    amount = her_amount(view, line.segment_id, line.item)
    reading = amount.reading
    positions = () if amount.answered or reading is None else reading.positions
    unsure = () if amount.answered else unsure_words(view, line.segment_id, reading)
    answer_to = None  # "which pinch" and "just this much" are saved by ingredient instead
    if reading is None or reading.status is not ReadingStatus.PARSED or _wants_change(view, line):
        said, choices, variant, answer_to = f"how much {line.ingredient}?", (), "", amount.key
    elif unsure and not line.ingredient.strip():
        # No ingredient to name: the plain "did you say this?" question, never a guessed one
        return view.issue("low_confidence_amount", Level.QUESTION, line.segment_id,
                          f"Transcribe was unsure of {amount.words}; no ingredient named.", unsure,
                          blocking=True, choices=DID_YOU_SAY_THIS, answer_to=amount.key,
                          words={"amount": amount.words})
    elif unsure:
        said = f"{amount.words} {line.ingredient}: Transcribe was unsure of this amount."
        choices, variant, positions, answer_to = DID_YOU_SAY_THIS, "unsure", unsure, amount.key
    elif is_pinch(reading):
        said = f"{amount.words} {line.ingredient}: which chutki?"
        choices, variant = PINCH_CHOICES, "pinch"
    else:
        said = f"{amount.words} {line.ingredient}: is this right?"
        choices, variant = AMOUNT_CHOICES, "amount"
    return view.issue("sensitive_amount", Level.QUESTION, line.segment_id,
                      f"Small but important: {said}", positions, blocking=True, choices=choices,
                      variant=variant, words={"amount": amount.words, "thing": line.ingredient},
                      answer_to=answer_to, about=line.ingredient)


def _wants_change(view: RecipeView, line: SensitiveLine) -> bool:
    """ "Nahi, badlo": she must be able to say how much, not read the same question again."""
    return any(answer == CHANGE_IT and view.ingredient_name(word) == line.name
               for word, answer in view.settings.sensitive_answers.items())
