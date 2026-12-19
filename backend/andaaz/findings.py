"""What the S07 state logic hands to the checker and the agent: a question or a note."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from andaaz.contracts import Button
from andaaz.rules.kitchen_words import CHILLI, NOT_CHILLI_BEFORE, RISKY_INGREDIENTS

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
    message: str  # for logs: she reads the wording of this kind (rules/question_words.py)
    ingredient: str | None = None  # her words
    choices: tuple[str, ...] = ()  # full segment ids of the steps she can pick
    prefilled: str | None = None  # a guess, shown as one; never an answer
    blocking: bool = False  # publishing waits for her answer
    variant: str = ""  # which wording, where a kind has several
    words: Mapping[str, object] = field(default_factory=dict)  # what fills it
    buttons: tuple[Button, ...] = ()  # for pans. Step buttons come from the report


def is_risky(name: frozenset[str] | None) -> bool:
    """Hing, salt and chilli lines block publishing until she answers."""
    return bool(name and without_pepper(name) & RISKY_INGREDIENTS)


def without_pepper(name: frozenset[str]) -> frozenset[str]:
    """An ingredient name with its "mirch" taken out when it is shimla or kali mirch."""
    return name - CHILLI if name & NOT_CHILLI_BEFORE else name


def sentence_is_risky(keys: list[str]) -> bool:
    """The same for a whole sentence in order: "kali mirch aur laal mirch" has a chilli."""
    return any(
        key in RISKY_INGREDIENTS
        and not (key in CHILLI and index and keys[index - 1] in NOT_CHILLI_BEFORE)
        for index, key in enumerate(keys)
    )


def question(kind: str, segment_id: str, message: str, **fields) -> Finding:
    return Finding(kind, FindingLevel.QUESTION, segment_id, message, **fields)


def note(kind: str, segment_id: str, message: str, **fields) -> Finding:
    return Finding(kind, FindingLevel.NOTE, segment_id, message, **fields)
