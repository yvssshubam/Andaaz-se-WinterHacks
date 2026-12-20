"""What the recipe card shows for an amount (user's decision, 2026-12-19).

Her words always. Grams beside them only when the final range is within 10 percent of its
middle; otherwise her words with the utensil and fill, and how to get grams. A range is
never narrowed to fit, and the middle itself is never shown.
"""

from dataclasses import dataclass, replace
from fractions import Fraction

from andaaz.amount_answers import answer_for_card
from andaaz.contracts import Fill, Line, ReadingStatus
from andaaz.english import english_ingredient
from andaaz.grams import WEIGHED, GramRange, GramsEngine, NoGrams, Why
from andaaz.lines import ReplacedLine, amount_for_card

NEAR_ITS_MIDDLE = Fraction(10, 100)
FILL_WORDS = {Fill.LEVEL: "level", Fill.HEAPED: "heaped", Fill.HALF: "half full"}
# Reasons that weighing one katori of the food would solve
HELPED_BY_WEIGHING = frozenset({Why.UTENSIL, Why.SIZE_UNKNOWN, Why.FOOD_UNKNOWN, Why.OTHER_FOOD})


@dataclass(frozen=True)
class CardAmount:
    words: str | None  # "दो कटोरी, level"
    grams: str | None = None  # "about 290 to 370 g"
    hint: str | None = None  # "Weigh one katori of rice once to get grams."


def fits_the_card(grams: GramRange) -> bool:
    """High over low of at most 1.1 / 0.9, about 1.22."""
    return grams.high * (1 - NEAR_ITS_MIDDLE) <= grams.low * (1 + NEAR_ITS_MIDDLE)


def shown_fits_the_card(low: int, high: int) -> bool:
    """The same rule on the rounded ends the card would print: rounding outward can widen a small
    scaled range past it ("about 40 to 50 g" from 43 to 47 g), and then no grams are shown."""
    return low > 0 and high * (1 - NEAR_ITS_MIDDLE) <= low * (1 + NEAR_ITS_MIDDLE)


def card_amount(engine: GramsEngine, line: Line, result: GramRange | NoGrams) -> CardAmount:
    """result: what engine.for_line gave for this line. Give it lines_for_card only: a
    line she corrected raises, so its old amount can never reach the card."""
    if engine.is_replaced(line):
        raise ReplacedLine(f"line {line.line_number} was replaced by a correction")
    # Her answer is read again: the line may have lost it, or carry one she never gave
    answer = answer_for_card(engine.view, line)
    if answer is not None:
        return CardAmount(answer)
    words = amount_for_card(replace(line, amount_answer=None))
    if words is None or line.amount.status is not ReadingStatus.PARSED:
        return CardAmount(words)
    fill = FILL_WORDS.get(engine.fill_of(line))
    words = f"{words}, {fill}" if fill else words
    if isinstance(result, GramRange):
        if fits_the_card(result):
            return CardAmount(words, grams=result.text)
        if result.source == WEIGHED:
            return CardAmount(words)  # weighed already: "same as your katori?" is open
    elif result.reason not in HELPED_BY_WEIGHING:
        return CardAmount(words)
    if line.ingredient is None:
        return CardAmount(words)
    food, _ = english_ingredient(line.ingredient, engine.view.settings.aliases)
    return CardAmount(words, hint=f"Weigh one {line.amount.unit} of {food} once to get grams.")
