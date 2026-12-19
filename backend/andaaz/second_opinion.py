"""The second opinion asked before an ingredient is moved to an earlier step.

Rule 12: a move needs quoted words that exist in her sentence, an earlier target
step, and a second opinion that agrees. The opinion sees only her sentence, the
quoted words and one question (backend/prompts/second_opinion.md). Anything but a
clear yes means she is asked instead: a wrong answer, an error or a broken reply
all count as unsure.

SECOND_OPINION (environment variable) picks the answerer:
- unsure: always unsure, so every move becomes a question (default; the user's decision
  D1 in S07).
- rules: a word-rule reading. It shares word tables with the rule labeller, so it
  is not an independent opinion. For tests and demos only.
- model: the model set in model_client.py. No answer from it counts as unsure.
- bedrock: Nova Micro. NOT BUILT YET: it raises.
"""

import os
from enum import StrEnum
from typing import Protocol

from andaaz import model_client
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.text import match_key

SETTING = "SECOND_OPINION"
DEFAULT = "unsure"
CHOICES = ("unsure", "rules", "model", "bedrock")
ALSO = frozenset(match_key(word) for word in ("भी", "bhi"))


class Answer(StrEnum):
    YES = "yes"
    NO = "no"
    UNSURE = "unsure"


class SecondOpinion(Protocol):
    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str: ...


def asked_as(ingredient: str) -> str:
    return f"Does this mean she forgot to add {ingredient} earlier?"


def safely_ask(opinion: SecondOpinion, sentence: str, quoted_words: str, ingredient: str) -> Answer:
    """Never lets an error or an odd answer move anything."""
    try:
        reply = opinion.ask(sentence, quoted_words, ingredient)
    except Exception:  # noqa: BLE001 - any failure is "unsure", never a move
        return Answer.UNSURE
    try:
        return Answer(str(reply).strip().lower())
    except ValueError:
        return Answer.UNSURE


class AlwaysUnsure:
    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str:
        return Answer.UNSURE


class FixedAnswers:
    """For tests: the answer for each sentence, and one for every other sentence."""

    def __init__(self, answers: dict[str, str] | None = None, default: str = Answer.UNSURE):
        self.answers = answers or {}
        self.default = default
        self.asked: list[tuple[str, str, str]] = []

    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str:
        self.asked.append((sentence, quoted_words, ingredient))
        return self.answers.get(sentence, self.default)


class RuleOpinion:
    """Yes only for "should have added" with "pehle" or "bhool" and no "ab/abhi" or
    negation ("jeera to pehle daalna tha"). No for a plain "now" add ("abhi hum isme
    jeera daalenge"). Otherwise unsure ("chalo ab jeera bhi daal dete hain")."""

    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str:
        texts = sentence.split()
        keys = [match_key(text) for text in texts]
        should_have = any(
            _is_verbal_noun(texts[n]) and n + 1 < len(keys) and keys[n + 1] in words.WAS
            for n in range(len(keys))
        )
        forgot = any(key.startswith(stem) for key in keys for stem in words.FORGOT)
        earlier = any(key in words.EARLIER for key in keys)
        now = any(key in words.NOW for key in keys)
        negated = any(key in words.NEGATION for key in keys)
        if (should_have or forgot) and (earlier or forgot) and not now and not negated:
            return Answer.YES
        also = any(key in ALSO for key in keys)  # "jeera bhi": maybe a late addition
        if now and not should_have and not forgot and not also:
            return Answer.NO
        return Answer.UNSURE


class ModelOpinion:
    """One small question per move: her sentence, the quoted words and the ingredient. An error is
    not caught here: safely_ask turns it into unsure, so she is asked instead."""

    WAIT_SECONDS = 60  # for all the questions of one recipe
    MAX_OUTPUT_TOKENS = 300

    def __init__(self, make_client=model_client.from_settings):
        self._make_client, self._client, self._deadline = make_client, None, 0.0

    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str:
        if self._client is None:
            self._client = self._make_client()
            self._deadline = self._client.deadline(self.WAIT_SECONDS)
        text = f"Sentence: {sentence}\nQuoted words: {quoted_words}\nQuestion: {asked_as(ingredient)}"
        return self._client.ask(
            "second_opinion", model_client.read_prompt("second_opinion"), text,
            model_client.read_schema("second_opinion"), self.MAX_OUTPUT_TOKENS, self._deadline,
        )["answer"]


class BedrockOpinion:
    def ask(self, sentence: str, quoted_words: str, ingredient: str) -> str:
        raise NotImplementedError("the Bedrock second opinion is not built yet; Bedrock is blocked")


def _is_verbal_noun(text: str) -> bool:
    """ "Daalna", "daalni": a verb stem with -na or -ni."""
    key = match_key(text)
    for ending in ("ना", "नि", "na", "ni"):  # keys write the long i short
        if key.endswith(ending) and key[: -len(ending)] in numbers.VERB_STEMS:
            return True
    return False


def chosen() -> str:
    choice = os.environ.get(SETTING, DEFAULT).strip().lower()
    if choice not in CHOICES:
        raise ValueError(f"{SETTING} is {choice!r}; it must be one of {', '.join(CHOICES)}")
    return choice


def from_setting() -> SecondOpinion:
    return {"unsure": AlwaysUnsure, "rules": RuleOpinion, "model": ModelOpinion,
            "bedrock": BedrockOpinion}[chosen()]()
