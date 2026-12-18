"""What the S07 state logic hands to the checker and the agent: a question or a note."""

from dataclasses import dataclass
from enum import StrEnum

from andaaz.rules.kitchen_words import RISKY_INGREDIENTS

# The agent stand-in (S11) asks at most this many correction questions per recipe,
# aiming for three, plus at most three cook's-tip questions.
MAX_CORRECTION_QUESTIONS = 6
TARGET_CORRECTION_QUESTIONS = 3


class FindingLevel(StrEnum):
    QUESTION = "question"
    NOTE = "note"


@dataclass(frozen=True)
class Finding:
    kind: str
    level: FindingLevel
    segment_id: str  # full id, "P1S9"
    message: str
    ingredient: str | None = None  # her words
    choices: tuple[str, ...] = ()  # full segment ids of the steps she can pick
    prefilled: str | None = None  # a guess, shown as one; never an answer
    blocking: bool = False  # publishing waits for her answer


def is_risky(name: frozenset[str] | None) -> bool:
    """Hing, salt and chilli lines block publishing until she answers."""
    return bool(name and name & RISKY_INGREDIENTS)


def question(kind: str, segment_id: str, message: str, **fields) -> Finding:
    return Finding(kind, FindingLevel.QUESTION, segment_id, message, **fields)


def note(kind: str, segment_id: str, message: str, **fields) -> Finding:
    return Finding(kind, FindingLevel.NOTE, segment_id, message, **fields)
