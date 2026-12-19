"""Builds the whole recipe after the join, and lets nothing unchecked through.

Plain code, no model. A label that fails a whole-recipe check is taken out and its line goes back to
"We didn't understand" with a question. If anything still fails after that, the build stops with
DraftFailedItsCheck and the recipe is marked finish_failed: it is never shown half right.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from andaaz.checker.grams import check_grams
from andaaz.checker.phases import check_phases
from andaaz.checker.recipe_info import check_saved_info
from andaaz.checker.report import Report, check_recipe
from andaaz.checker.view import Issue, Level
from andaaz.contracts import Line, Question, Vessel, to_plain
from andaaz.durations import in_her_recording
from andaaz.grams import GramRange, GramsEngine
from andaaz.lines import build_lines, lines_for_card
from andaaz.phases import Plan, plan
from andaaz.saved_parts import SavedRecipe, settings_for
from andaaz.servings import Servings
from andaaz.state import RecipeState, work_out
from andaaz.vessels import as_vessels
from andaaz.view import CheckSettings, LabelledPart, Priority, RecipeView

MOST_ROUNDS = 5


class DraftFailedItsCheck(RuntimeError):
    """The message has rule names and line ids only, never her words."""


@dataclass(frozen=True)
class Draft:
    lines: tuple[Line, ...]
    grams: dict[int, GramRange]  # by line number
    vessels: tuple[Vessel, ...]
    plan: Plan
    questions: tuple[Question, ...]
    title: str | None
    servings: Servings | None
    durations: dict[str, float]
    not_understood: tuple[dict, ...]
    missing_parts: tuple[int, ...]


def build_draft(recipe: SavedRecipe, edited: bool = False, tapped_servings: int | None = None) -> Draft:
    parts, settings, report, lines = _checked(recipe, tapped_servings)
    view = RecipeView(parts, settings)
    state = work_out(view)
    the_plan = plan(view, state, lines)
    _must_pass(check_phases(view, state, lines, the_plan))
    info = report.recipe_info
    _must_pass(check_saved_info(view, info.title, info.servings))
    phase_of = {number: step.phase for step in the_plan.steps for number in step.line_numbers}
    return Draft(
        lines=tuple(replace(line, phase=phase_of.get(line.line_number)) for line in lines),
        grams=_grams(view, state, report, lines),
        vessels=tuple(as_vessels(state.kitchen, lines)),
        plan=the_plan,
        questions=tuple(_questions(report)),
        title=info.title, servings=info.servings,
        durations=in_her_recording(view, state.done_moments, recipe.times, recipe.missing_parts, edited),
        not_understood=tuple(
            {"segment_id": full_id, "her_words": segment.text, "start": segment.start, "end": segment.end}
            for full_id, segment in view.segments.items() if full_id not in view.labels),
        missing_parts=tuple(recipe.missing_parts),
    )


def _checked(recipe: SavedRecipe, tapped_servings: int | None
             ) -> tuple[list[LabelledPart], CheckSettings, Report, list[Line]]:
    parts = [part for part in recipe.parts if part.segments]
    if not parts:
        raise DraftFailedItsCheck("no words in any part")
    settings = replace(settings_for(recipe), tapped_servings=tapped_servings)
    for _ in range(MOST_ROUNDS):
        unlabelled = _unlabelled(parts)
        lines = build_lines(parts, settings)
        report = check_recipe(parts, lines, unlabelled, settings)
        if not report.failures:
            return parts, settings, report, lines
        failed = {issue.segment_id for issue in report.failures} - {None} - set(unlabelled)
        if not failed:
            _must_pass(report.failures)
        parts = [replace(part, labels=tuple(label for label in part.labels
                                            if part.full_id(label.segment_id) not in failed))
                 for part in parts]
        settings = replace(settings, ask_about=settings.ask_about | failed)
    _must_pass(report.failures)
    raise AssertionError("unreachable")


def _unlabelled(parts: Iterable[LabelledPart]) -> list[str]:
    view = RecipeView(parts)
    return [full_id for full_id in view.ids if full_id not in view.labels]


def _must_pass(issues: Iterable[Issue]) -> None:
    failures = [issue for issue in issues if issue.level is Level.FAILED]
    if failures:
        raise DraftFailedItsCheck("; ".join(f"{i.segment_id or '-'} [{i.rule}]" for i in failures[:10]))


def _grams(view: RecipeView, state: RecipeState, report: Report, lines: list[Line]
           ) -> dict[int, GramRange]:
    engine = GramsEngine(view, state, report.questions)
    found = {line.line_number: engine.for_line(line) for line in lines_for_card(lines)}
    grams = {number: result for number, result in found.items() if isinstance(result, GramRange)}
    _must_pass(check_grams(GramsEngine(view, state, report.questions), lines, grams))
    return grams


def _questions(report: Report) -> Iterable[Question]:
    """All of them, in the order they are asked. S11 keeps to its limit; nothing is left out here.
    An empty title points at no line, so it is added last."""
    issues = list(report.questions_by_priority)
    info = report.recipe_info
    issues += [issue for issue in (info.title_question, info.servings_question)
               if issue and not issue.segment_id]
    for number, issue in enumerate(issues, start=1):
        yield Question(
            question_number=number, kind=issue.rule, segment_id=issue.segment_id, text=issue.message,
            choices=issue.choices, prefilled=issue.suggested_words, blocking=issue.blocking,
            priority=issue.priority or int(Priority.OPTIONAL), hinglish=issue.hinglish,
            buttons=issue.buttons, answer_to=issue.answer_to, log_detail=issue.log_detail,
            clip_start=issue.clip_start, clip_end=issue.clip_end,
        )


def to_saved(draft: Draft) -> dict:
    """The whole draft as one JSON file, for the page and for looking at it later."""
    return {
        "title": draft.title or "",
        "servings": servings_to_plain(draft.servings),
        "missing_parts": list(draft.missing_parts),
        "lines": to_plain(draft.lines),
        "grams": {str(number): grams_to_plain(grams) for number, grams in draft.grams.items()},
        "vessels": to_plain(draft.vessels),
        "phases": to_plain(draft.plan.phases),
        "steps": to_plain(draft.plan.steps),
        "waiting": to_plain(draft.plan.waiting),
        "said_done": list(draft.plan.said_done),
        "questions": to_plain(draft.questions),
        "seconds_in_her_recording": draft.durations,
        "not_understood": list(draft.not_understood),
    }


def servings_to_plain(servings: Servings | None) -> dict | None:
    if servings is None:
        return None
    return {"low": str(servings.low), "high": str(servings.high), "unit": servings.unit,
            "her_words": servings.her_words}


def grams_to_plain(grams: GramRange) -> dict:
    return {"low": str(grams.low), "high": str(grams.high), "source": grams.source}
