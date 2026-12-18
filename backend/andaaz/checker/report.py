"""Runs every rule over one part or the whole recipe."""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from andaaz.checker import dropped, heard, invented, time_tags, vessels
from andaaz.checker.extensions import NOT_BUILT
from andaaz.checker.lines import check_lines
from andaaz.checker.view import CheckSettings, Issue, LabelledPart, Level, RecipeView
from andaaz.contracts import Line, SegmentType
from andaaz.findings import Finding, is_risky

RULES = (
    dropped.every_segment_has_one_label,
    dropped.every_number_is_used,
    invented.positions_exist,
    invented.label_is_complete,
    invented.amounts_come_from_the_parser,
    invented.ingredients_are_her_words,
    invented.prep_words_describe,
    invented.amounts_sit_by_their_ingredient,
    invented.adds_are_not_hidden_in_a_cue,
    invented.links_exist,
    heard.unclear_numbers,
    heard.low_confidence_amounts,
    heard.labeller_was_unsure,
    time_tags.labels_place_nothing_twice,
    vessels.pan_letters_agree,
    vessels.transfers_name_what_moves,
)
# A missing link may still be added by the join, so these know which check it is
LINK_RULES = (
    invented.cues_follow_their_step,
    invented.corrections_replace_the_same_ingredient,
)
# Questions that always block publishing: corrections, and a suspected misheard amount
# ("35 katori"; skipped, the card shows "amount unclear" with her clip, never the number).
# S07 findings carry their own.
BLOCKING_RULES = frozenset({"correction_target", "low_confidence_amount", "misheard_amount"})
# Questions that block only on a risky line (hing, salt, chilli)
BLOCKING_WHEN_RISKY = frozenset({"unclear_amount", "amount_shared"})


@dataclass(frozen=True)
class Report:
    issues: tuple[Issue, ...]
    not_checked: tuple[str, ...] = tuple(NOT_BUILT)  # rule areas that are not built yet

    def _at(self, level: Level) -> tuple[Issue, ...]:
        return tuple(issue for issue in self.issues if issue.level is level)

    @property
    def failures(self) -> tuple[Issue, ...]:
        return self._at(Level.FAILED)

    @property
    def questions(self) -> tuple[Issue, ...]:
        return self._at(Level.QUESTION)

    @property
    def notes(self) -> tuple[Issue, ...]:
        return self._at(Level.NOTE)


def check_part(part: LabelledPart, settings: CheckSettings | None = None) -> Report:
    """One part, before the join. A cue or correction may still wait for its link."""
    return _run(RecipeView([part], settings), whole_recipe=False)


def check_recipe(
    parts: Iterable[LabelledPart],
    lines: Iterable[Line] | None = None,
    held_back: Iterable[str] = (),
    settings: CheckSettings | None = None,
) -> Report:
    """All parts after the join, and the recipe lines once they exist.

    held_back lists the segments already on the "We didn't understand" list, so
    their missing labels are not reported twice.
    """
    view = RecipeView(parts, settings)
    held_back = set(held_back)
    issues = [
        issue for issue in _run(view, whole_recipe=True).issues
        if not (issue.segment_id in held_back and issue.rule == "one_label_each")
    ]
    if lines is not None:
        issues.extend(check_lines(view, lines, held_back))
    return Report(tuple(issues))


def _run(view: RecipeView, whole_recipe: bool) -> Report:
    issues = [issue for rule in RULES for issue in rule(view)]
    issues.extend(issue for rule in LINK_RULES for issue in rule(view, whole_recipe))
    issues = [_mark_blocking(view, issue) for issue in issues]
    if whole_recipe:
        issues.extend(recipe_state_issues(view))
    return Report(tuple(issues))


def recipe_state_issues(view: RecipeView) -> list[Issue]:
    """S07 across the whole recipe: placements, pans and done moments, with their
    questions and notes, then the checks on that state."""
    from andaaz.state import work_out  # the state modules import the checker's view

    state = work_out(view)
    issues = [_from_finding(view, finding) for finding in state.findings]
    issues.extend(time_tags.check_timeline(view, state.timeline))
    issues.extend(vessels.check_kitchen(view, state.kitchen))
    issues.extend(vessels.check_done_moments(view, state.kitchen, state.done_moments))
    return issues


def _from_finding(view: RecipeView, finding: Finding) -> Issue:
    level = Level.QUESTION if finding.level == "question" else Level.NOTE
    prefilled = view.segments[finding.prefilled].text if finding.prefilled in view.segments \
        else finding.prefilled
    return view.issue(finding.kind, level, finding.segment_id, finding.message,
                      suggested_words=prefilled, blocking=finding.blocking)


def _mark_blocking(view: RecipeView, issue: Issue) -> Issue:
    if issue.level is not Level.QUESTION or issue.segment_id not in view.segments:
        return issue
    if issue.rule in BLOCKING_RULES:
        return replace(issue, blocking=True)
    if issue.rule in BLOCKING_WHEN_RISKY and _risky_line(view, issue.segment_id):
        return replace(issue, blocking=True)
    return issue


def _risky_line(view: RecipeView, full_id: str) -> bool:
    label = view.trusted.get(full_id)
    if label is None:
        return is_risky(frozenset(view.keys(full_id)))
    names = [view.ingredient(full_id, item.ingredient_words)
             for item in label.items if item.ingredient_words]
    if label.type is SegmentType.CORRECTION:
        return True
    return any(is_risky(name) for name in names)
