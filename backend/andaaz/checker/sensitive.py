"""Sensitive amounts: every one is flagged, and each ingredient gets one blocking question."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import ReadingStatus, UnitKind
from andaaz.sensitive import (
    CHANGE_IT,
    YES,
    Sensitive,
    SensitiveLine,
    amount_of,
    unsure_words,
)

PINCH_CHOICES = ("chhoti chutki (a few grains)", "poori chutki")
AMOUNT_CHOICES = (YES, CHANGE_IT)
NOTES = {
    "confirmed": "she confirmed this amount.",
    "saved": "she confirmed the same amount in an earlier recipe: {answer}.",
    "real_amount": "she gave it in real units.",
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
    amount = amount_of(view, line.segment_id, line.item)
    if amount is None or amount.status is not ReadingStatus.PARSED:
        said, choices = f"how much {line.ingredient}?", ()
    else:
        words = view.segments[line.segment_id].words_at(amount.positions)
        her_amount = " ".join(word.text for word in words)
        if amount.unit_kind is UnitKind.PINCH:
            said, choices = f"{her_amount} {line.ingredient}: which chutki?", PINCH_CHOICES
        else:
            said, choices = f"{her_amount} {line.ingredient}: is this right?", AMOUNT_CHOICES
    unsure = unsure_words(view, line.segment_id, amount)
    if unsure:
        said += " Check this word too: Transcribe was unsure."
    return view.issue("sensitive_amount", Level.QUESTION, line.segment_id,
                      f"Small but important: {said}", unsure or (amount.positions if amount else ()),
                      blocking=True, choices=choices)
