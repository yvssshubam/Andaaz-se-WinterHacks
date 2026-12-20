"""Builds the whole recipe after the join, and lets nothing unchecked through.

Plain code, no model. A label that fails a whole-recipe check is taken out and its line goes back to
"We didn't understand" with a question. If anything still fails after that, the build stops with
DraftFailedItsCheck and the recipe is marked finish_failed: it is never shown half right.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace

from andaaz import answers as her
from andaaz import cooks_tips, utensil_links
from andaaz.card import CardAmount, card_amount
from andaaz.checker.grams import check_grams
from andaaz.checker.phases import check_phases
from andaaz.checker.provenance import check_provenance
from andaaz.checker.recipe_info import check_saved_info
from andaaz.checker.report import Report, check_recipe
from andaaz.checker.view import Issue, Level
from andaaz.contracts import Line, Question, Vessel, to_plain
from andaaz.cook_memory import EMPTY, CookMemory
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
    tips: tuple[Question, ...] = ()  # cook's-tip questions that could be asked, numbered after questions
    cooks_tips: dict[str, str] = field(default_factory=dict)  # her answers to them, by question key
    utensils: tuple[utensil_links.Group, ...] = ()
    view: RecipeView | None = None  # for the agent's tools. Never saved
    # What the card says for the amount of each line it may show, by line number (card.py)
    card_amounts: dict[int, CardAmount] = field(default_factory=dict)
    # The English of each step, by step number (translate.py). Saved with the STEP# items only, where a
    # model's sentence can take the place of the code's later
    english: dict[int, dict] = field(default_factory=dict)


def build_draft(recipe: SavedRecipe, edited: bool = False, tapped_servings: int | None = None,
                answers: Iterable[her.HerAnswer] = (), memory: CookMemory = EMPTY,
                recipe_id: str = "", held: Sequence[utensil_links.Held] = ()) -> Draft:
    """answers: hers in this recipe. memory: her utensils, words and earlier answers. held: her
    utensils measured against her hand in this recording. None before S14."""
    answers = tuple(answers)
    settings = her.with_answers(her.with_memory(
        replace(settings_for(recipe), tapped_servings=tapped_servings), memory, recipe_id), answers)
    parts, settings, report, lines = _checked(recipe, settings)
    view = RecipeView(parts, settings)
    state = work_out(view)
    the_plan = plan(view, state, lines)
    _must_pass(check_phases(view, state, lines, the_plan))
    info = report.recipe_info
    _must_pass(check_saved_info(view, info.title, info.servings))
    phase_of = {number: step.phase for step in the_plan.steps for number in step.line_numbers}
    utensils = utensil_links.group(view, lines, recipe_id, memory.kitchen, [
        *(tap for row in memory.earlier(recipe_id) for tap in row.utensils),
        *her.confirmations(answers, recipe_id)], held, memory.palms(recipe_id))
    which_utensil = list(utensil_links.questions(view, lines, utensils, memory.kitchen))
    questions = tuple(_questions(report, which_utensil))
    tips = _numbered(cooks_tips.candidates(view, {question.segment_id for question in questions}),
                     first=len(questions) + 1)
    grams, card_amounts = _grams(view, state, report, lines, utensils)
    draft = Draft(
        lines=tuple(replace(line, phase=phase_of.get(line.line_number)) for line in lines),
        grams=grams, card_amounts=card_amounts,
        vessels=tuple(as_vessels(state.kitchen, lines)),
        plan=the_plan,
        questions=questions, tips=tuple(tips), cooks_tips=her.cooks_tips(answers),
        utensils=tuple(utensils), view=view,
        title=info.title, servings=info.servings,
        durations=in_her_recording(view, state.done_moments, recipe.times, recipe.missing_parts, edited),
        not_understood=tuple(
            {"segment_id": full_id, "her_words": segment.text, "start": segment.start, "end": segment.end}
            for full_id, segment in view.segments.items() if full_id not in view.labels),
        missing_parts=tuple(recipe.missing_parts),
    )
    _must_pass(check_provenance(view, draft, answers, tapped_servings))
    return draft


def _checked(recipe: SavedRecipe, settings: CheckSettings
             ) -> tuple[list[LabelledPart], CheckSettings, Report, list[Line]]:
    parts = [part for part in recipe.parts if part.segments]
    if not parts:
        raise DraftFailedItsCheck("no words in any part")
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


def _grams(view: RecipeView, state: RecipeState, report: Report, lines: list[Line],
           utensils: Iterable[utensil_links.Group]
           ) -> tuple[dict[int, GramRange], dict[int, CardAmount]]:
    """for_line refuses a link that is not confirmed, so a guess never gives grams."""
    engine = GramsEngine(view, state, report.questions)
    link_of = {number: group.link for group in utensils for number in group.line_numbers}
    on_card = lines_for_card(lines)
    links = {line.line_number: link_of[line.line_number].for_grams(engine.food_of(line))
             for line in on_card if line.line_number in link_of}
    found = {line.line_number: engine.for_line(line, links.get(line.line_number)) for line in on_card}
    grams = {number: result for number, result in found.items() if isinstance(result, GramRange)}
    _must_pass(check_grams(GramsEngine(view, state, report.questions), lines, grams, links))
    return grams, {line.line_number: card_amount(engine, line, found[line.line_number]) for line in on_card}


def _questions(report: Report, which_utensil: list[Issue]) -> Iterable[Question]:
    """All of them, in the order they are asked. question_plan.py keeps to the limit; nothing is left
    out here. An empty title points at no line, so it is added last."""
    issues = sorted([*report.questions_by_priority, *which_utensil], key=lambda issue: issue.priority)
    info = report.recipe_info
    issues += [issue for issue in (info.title_question, info.servings_question)
               if issue and not issue.segment_id]
    return _numbered(issues)


def _numbered(issues: Iterable[Issue], first: int = 1) -> Iterable[Question]:
    for number, issue in enumerate(issues, start=first):
        yield Question(
            question_number=number, kind=issue.rule, segment_id=issue.segment_id, text=issue.message,
            choices=issue.choices, prefilled=issue.suggested_words, blocking=issue.blocking,
            priority=issue.priority or int(Priority.OPTIONAL),
            buttons=issue.buttons, answer_to=issue.answer_to, log_detail=issue.log_detail,
            clip_start=issue.clip_start, clip_end=issue.clip_end, about=issue.about,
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
        "tips": to_plain(draft.tips),
        "cooks_tips": draft.cooks_tips,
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
