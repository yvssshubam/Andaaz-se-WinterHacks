"""What the recipe card shows for an amount (user's decision, 2026-12-19).

Her words always. Grams beside them only when the final range is within 10 percent of its
middle; otherwise her words with the utensil and fill, and how to get grams. A range is
never narrowed to fit, and the middle itself is never shown.
"""

from dataclasses import dataclass
from fractions import Fraction

from andaaz.contracts import Fill, Line, ReadingStatus
from andaaz.grams import WEIGHED, GramRange, GramsEngine, NoGrams, Why
from andaaz.lines import amount_for_card

NEAR_ITS_MIDDLE = Fraction(10, 100)
FILL_WORDS = {Fill.LEVEL: "level", Fill.HEAPED: "heaped", Fill.HALF: "half full"}
# Reasons that weighing one katori of the food would solve
HELPED_BY_WEIGHING = frozenset({Why.UTENSIL, Why.SIZE_UNKNOWN, Why.FOOD_UNKNOWN, Why.OTHER_FOOD})


@dataclass(frozen=True)
class CardAmount:
    words: str | None  # "दो कटोरी, level"
    grams: str | None = None  # "about 290 to 370 g"
    hint: str | None = None  # "Weigh one katori of चावल once to get grams."


def fits_the_card(grams: GramRange) -> bool:
    """High over low of at most 1.1 / 0.9, about 1.22."""
    return grams.high * (1 - NEAR_ITS_MIDDLE) <= grams.low * (1 + NEAR_ITS_MIDDLE)


def card_amount(engine: GramsEngine, line: Line, result: GramRange | NoGrams) -> CardAmount:
    """result: what engine.for_line gave for this line."""
    words = amount_for_card(line)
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
    return CardAmount(words, hint=f"Weigh one {line.amount.unit} of {line.ingredient} once "
                                  "to get grams.")
