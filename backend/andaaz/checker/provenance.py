"""Every number in the finished recipe traces to her recording, to a tool result or to her answer.

The last check of every build, on the recipe as it would be shown. It trusts no step before it: each
number is looked up again at its source. Grams and their ranges are worked out again in checker/grams.py.
"""

from collections.abc import Iterable, Mapping
from typing import Protocol

from andaaz import answers as her
from andaaz.amount_answers import AMOUNT_UNCLEAR, guess_for
from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import Line, ReadingStatus
from andaaz.servings import Servings, answered_servings, stated_servings


class Shown(Protocol):
    """The parts of a draft that hold numbers (draft.Draft)."""

    lines: tuple[Line, ...]
    grams: Mapping
    servings: Servings | None
    cooks_tips: Mapping[str, str]


def check_provenance(view: RecipeView, draft: Shown, answers: Iterable[her.HerAnswer],
                     tapped_servings: int | None = None) -> list[Issue]:
    answers = [given for given in answers if given.given]
    issues = [_failed(view, "number_has_no_source", line.segment_id, f"line {line.line_number}: {why}")
              for line in draft.lines for why in _line_problems(view, line, answers)]
    known = {line.line_number for line in draft.lines if line.amount or line.amount_answer}
    issues += [_failed(view, "number_has_no_source", None, f"grams for line {number}, which has no amount")
               for number in draft.grams if number not in known]
    if draft.servings and not _servings_are_hers(view, draft.servings, answers, tapped_servings):
        issues.append(_failed(view, "number_has_no_source", None, "nobody gave this number of people"))
    if dict(draft.cooks_tips) != her.cooks_tips(answers):
        issues.append(_failed(view, "number_has_no_source", None, "a cook's tip is not what she answered"))
    issues += [_failed(view, "answer_is_hers", None, f"a {kind} answer that she never gave")
               for kind in _answers_she_never_gave(view, answers)]
    return issues


def _failed(view: RecipeView, rule: str, full_id: str | None, message: str) -> Issue:
    if full_id in view.segments:
        return view.issue(rule, Level.FAILED, full_id, message)
    return Issue(rule, Level.FAILED, message)


def _line_problems(view: RecipeView, line: Line, answers: list[her.HerAnswer]) -> Iterable[str]:
    readings = view.readings(line.segment_id) if line.segment_id in view.segments else ()
    amount = line.amount
    if amount is not None and amount.status is ReadingStatus.PARSED and not any(
            (amount.low, amount.high, amount.unit) == (reading.low, reading.high, reading.unit)
            and set(amount.positions) <= set(reading.positions) for reading in readings):
        yield "the amount is not what the number parser reads in her words"
    if line.amount_text and (amount is None or line.amount_text != view.said(line.segment_id, amount.positions)):
        yield "the amount is not in her words"
    if line.amount_answer not in {None, AMOUNT_UNCLEAR}:
        typed = {given.value for given in answers if given.place and given.place.startswith(f"{line.segment_id}/")}
        confirmed = guess_for(view, line.segment_id, amount) if amount else None
        if line.amount_answer not in typed and not (typed and line.amount_answer == confirmed):
            yield "the amount is not what she answered"


def _servings_are_hers(view: RecipeView, shown: Servings, answers: list[her.HerAnswer],
                       tapped: int | None) -> bool:
    sources = [(said.low, said.high) for said in stated_servings(view)]
    sources += [(said.low, said.high) for given in answers if given.kind == her.SERVINGS_NOT_CLEAR
                for said in [answered_servings(given.value)]]
    sources += [(tapped, tapped)] if tapped is not None else []
    return (shown.low, shown.high) in sources


def _answers_she_never_gave(view: RecipeView, answers: list[her.HerAnswer]) -> Iterable[str]:
    """What the build used as her answer, against what she really answered."""
    settings = view.settings
    places = {(given.place, given.value) for given in answers}
    values = {(given.key, given.value) for given in answers}
    if not set(settings.amount_answers.items()) <= places:
        yield "amount"
    if not set(settings.her_answers.items()) <= values:
        yield "step or pan"
    if not {(name, answer) for name, answer in settings.sensitive_answers.items()} <= {
            (given.about, given.value) for given in answers}:
        yield "pinch"
