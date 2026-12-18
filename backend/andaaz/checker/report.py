"""Runs every rule over one part or the whole recipe."""

from collections.abc import Iterable
from dataclasses import dataclass

from andaaz.checker import dropped, heard, invented
from andaaz.checker.extensions import NOT_BUILT
from andaaz.checker.lines import check_lines
from andaaz.checker.view import CheckSettings, Issue, LabelledPart, Level, RecipeView
from andaaz.contracts import Line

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
)
# A missing link may still be added by the join, so these know which check it is
LINK_RULES = (
    invented.cues_follow_their_step,
    invented.corrections_replace_the_same_ingredient,
)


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
    return Report(tuple(issues))
