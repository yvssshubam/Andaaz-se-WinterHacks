"""Runs every rule over one part or the whole recipe."""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from andaaz import sensitive, sizes
from andaaz.checker import dropped, heard, invented, time_tags, vessels
from andaaz.checker.extensions import NOT_BUILT
from andaaz.checker.fills import fill_questions
from andaaz.checker.invented import ingredients_corrected
from andaaz.checker.lines import check_lines
from andaaz.checker.sensitive import sensitive_amounts
from andaaz.checker.texture import texture
from andaaz.checker.view import CheckSettings, Issue, LabelledPart, Level, RecipeView
from andaaz.contracts import Button, Line, ReadingStatus, SegmentType
from andaaz.doubted import TOO_MUCH_SPICE
from andaaz.findings import Finding, is_risky, sentence_is_risky
from andaaz.grams import FILL_NOT_SAID, SAME_FILL
from andaaz.recipe_info import (
    SERVINGS_NOT_CLEAR,
    TITLE_NOT_CLEAR,
    RecipeInfo,
    recipe_info,
)
from andaaz.rules.question_words import ASKS_IF_PLACED_RIGHT, RIGHT_HERE
from andaaz.rules.spice_words import is_spice_or_salt
from andaaz.rules.weight_per_ml import plain_name
from andaaz.state import work_out
from andaaz.timeline import Timeline
from andaaz.view import Priority

RULES = (
    dropped.every_segment_has_one_label,
    dropped.every_number_is_used,
    invented.positions_exist,
    invented.label_is_complete,
    invented.size_statements_are_read,
    invented.recipe_info_is_read,
    invented.amounts_come_from_the_parser,
    invented.ingredients_are_her_words,
    invented.prep_words_describe,
    invented.amounts_sit_by_their_ingredient,
    invented.adds_are_not_hidden_in_a_cue,
    invented.links_exist,
    heard.unclear_numbers,
    heard.low_confidence_amounts,
    heard.low_confidence_mix_ups,
    heard.labeller_was_unsure,
    heard.lines_nobody_placed,
    time_tags.labels_place_nothing_twice,
    vessels.pan_letters_agree,
    vessels.transfers_name_what_moves,
    texture,
)
# A missing link may still be added by the join, so these know which check it is
LINK_RULES = (
    invented.cues_follow_their_step,
    invented.corrections_replace_the_same_ingredient,
)
# Questions that always block publishing: corrections, and a suspected misheard amount
# ("35 katori"; skipped, the card shows "amount unclear" with her clip, never the number).
# S07 findings carry their own.
BLOCKING_RULES = frozenset({"correction_target", "low_confidence_amount", "misheard_amount",
                            "low_confidence_mix_up"})
# Questions that block only on a risky line (hing, salt, chilli) or a sensitive one (soda)
BLOCKING_WHEN_RISKY = frozenset({"unclear_amount", "amount_shared"})
# Questions about how much of something. They may go past the target of three, up to the limit
AMOUNT_QUESTIONS = frozenset({"misheard_amount", "low_confidence_amount", "unclear_amount",
                              "amount_shared", "correction_target"})
# The recipe cooks the same without these answers, so S11 may leave them out first
OPTIONAL_QUESTIONS = frozenset({"aise_needs_an_answer", "done_not_shown", "role_mismatch",
                                "pan_left_over", "too_many_pans", "size_needs_a_food",
                                FILL_NOT_SAID, SAME_FILL, TITLE_NOT_CLEAR, SERVINGS_NOT_CLEAR})


@dataclass(frozen=True)
class Report:
    issues: tuple[Issue, ...]
    not_checked: tuple[str, ...] = tuple(NOT_BUILT)  # rule areas that are not built yet
    # The title and the servings, for S10 to save. None for one part: two parts may disagree.
    # An empty title keeps its own optional question in here, because it points at no line.
    recipe_info: RecipeInfo | None = None

    def _at(self, level: Level) -> tuple[Issue, ...]:
        return tuple(issue for issue in self.issues if issue.level is level)

    @property
    def failures(self) -> tuple[Issue, ...]:
        return self._at(Level.FAILED)

    @property
    def questions(self) -> tuple[Issue, ...]:
        return self._at(Level.QUESTION)

    @property
    def questions_by_priority(self) -> tuple[Issue, ...]:
        """Safety first, optional last, and recipe order within each. All of them: only
        S11 applies the limit (MAX_CORRECTION_QUESTIONS)."""
        return tuple(sorted(self.questions, key=lambda issue: issue.priority))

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
    report = _run(view, whole_recipe=True)
    issues = [
        issue for issue in report.issues
        if not (issue.segment_id in held_back and issue.rule == "one_label_each")
    ]
    if lines is not None:
        issues.extend(check_lines(view, lines, held_back))
    return replace(report, issues=tuple(issues))


def _run(view: RecipeView, whole_recipe: bool) -> Report:
    issues = [issue for rule in RULES for issue in rule(view)]
    issues.extend(issue for rule in LINK_RULES for issue in rule(view, whole_recipe))
    matters: set[str] = set()
    info = None
    if whole_recipe:
        state = work_out(view)
        found = sensitive.find(view, state.timeline)
        matters = found.segments()
        issues.extend(recipe_state_issues(view, state))
        issues.extend(sensitive_amounts(view, found))
        issues.extend(size_issues(view, state.timeline))
        issues.extend(fill_questions(view, state))
        info = recipe_info(view)
        issues.extend(issue for issue in (info.title_question, info.servings_question)
                      if issue and issue.segment_id)
    issues = [_closed_by_her(view, _mark_blocking(view, issue, matters)) for issue in issues]
    return Report(tuple(_with_priority(view, issue, matters) for issue in issues),
                  recipe_info=info)


def _closed_by_her(view: RecipeView, issue: Issue) -> Issue:
    """She answered in words code cannot turn into a value. Her words stand beside the line, and it
    gets no grams (GramsEngine). Amount questions never end here: they close only on an amount."""
    if issue.level is Level.QUESTION and issue.key in view.settings.her_answers:
        return replace(issue, level=Level.NOTE, blocking=False)
    return issue


def size_issues(view: RecipeView, timeline: Timeline) -> Iterable[Issue]:
    """ "Ek katori chawal matlab 200 gram" is saved. One question when she named no food,
    or a food that goes in nowhere (she may have meant that she added it)."""
    for said in sizes.said_sizes(view):
        if said.in_doubt:
            yield view.issue("size_said", Level.NOTE, said.segment_id,
                             f"Her {said.unit} is not used: she corrected it, not settled yet.")
        elif said.needs_food:
            yield view.issue("size_needs_a_food", Level.QUESTION, said.segment_id,
                             f"Your {said.unit} is {sizes.size_text(said.size)}: of which food?",
                             suggested_words=sizes.water_guess(said),
                             words={"her_words": view.segments[said.segment_id].text})
        else:
            yield view.issue("size_said", Level.NOTE, said.segment_id,
                             f"Her {said.unit}: {sizes.size_text(said.size)}.")
            if said.food and not said.usual and not _goes_in(timeline, said.food):
                yield view.issue("size_food_never_added", Level.QUESTION, said.segment_id,
                                 "Did you also add this, or only say what your "
                                 f"{said.unit} holds?",
                                 words={"her_words": view.segments[said.segment_id].text})


def _goes_in(timeline: Timeline, food: frozenset[str]) -> bool:
    return any(placement.name and (plain_name(placement.name) <= food
                                   or food <= plain_name(placement.name))
               for placement in timeline.placements)


def recipe_state_issues(view: RecipeView, state=None) -> list[Issue]:
    """S07 across the whole recipe: placements, pans and done moments, with their
    questions and notes, then the checks on that state."""
    state = state or work_out(view)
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
                      suggested_words=prefilled, blocking=finding.blocking,
                      choices=finding.choices, buttons=_buttons(view, finding),
                      variant=finding.variant, words=_her_words(view, finding),
                      about=finding.ingredient)


def _her_words(view: RecipeView, finding: Finding) -> dict:
    sentence = view.segments[finding.segment_id].text
    return {"thing": finding.ingredient or f'"{sentence}"', "her_words": sentence,
            **finding.words}


def _buttons(view: RecipeView, finding: Finding) -> tuple[Button, ...]:
    """A step is shown as her sentence, never as its id."""
    if finding.buttons or not set(finding.choices) <= set(view.segments):
        return finding.buttons
    return tuple(
        Button(step, *(RIGHT_HERE if step == finding.segment_id
                       and finding.kind in ASKS_IF_PLACED_RIGHT
                       else (view.segments[step].text,) * 2))
        for step in finding.choices)


def _with_priority(view: RecipeView, issue: Issue, matters: set[str]) -> Issue:
    if issue.level is not Level.QUESTION:
        return issue
    if issue.blocking:
        risky = issue.segment_id in view.segments and (
            _risky_ingredient(view, issue.segment_id, matters) or _too_much_spice(view, issue))
        priority = Priority.SAFETY if risky else Priority.BLOCKING
        if not risky and _is_a_main_amount(view, issue):
            priority = Priority.MAIN_AMOUNT
    elif _is_a_main_amount(view, issue):
        priority = Priority.MAIN_AMOUNT
    else:
        priority = Priority.OPTIONAL if issue.rule in OPTIONAL_QUESTIONS else Priority.NORMAL
    return replace(issue, priority=int(priority))


def _is_a_main_amount(view: RecipeView, issue: Issue) -> bool:
    """An unclear amount of anything but a spice or salt. Not known of what: it counts as main,
    because it may be the rice."""
    if issue.rule not in AMOUNT_QUESTIONS or issue.segment_id not in view.segments:
        return False
    if issue.rule == "correction_target" and not any(
            reading.status is not ReadingStatus.NOT_AMOUNT for reading in view.readings(issue.segment_id)):
        return False  # she corrected something else
    label = view.trusted.get(issue.segment_id)
    names = [view.ingredient(issue.segment_id, item.ingredient_words) for item in label.items
             if set(item.amount_words) & set(issue.positions)] if label else \
        [frozenset(view.keys(issue.segment_id))]
    names = [name for name in names if name] or ingredients_corrected(view, issue.segment_id)
    return not names or any(not is_spice_or_salt(name) for name in names)


def _too_much_spice(view: RecipeView, issue: Issue) -> bool:
    """ "12 chammach jeera" is asked with the safety questions, so S11's limit never drops it."""
    return issue.rule == "misheard_amount" and any(
        reading.reason == TOO_MUCH_SPICE and reading.positions == issue.positions
        for reading in view.readings(issue.segment_id))


def _mark_blocking(view: RecipeView, issue: Issue, matters: set[str]) -> Issue:
    if issue.level is not Level.QUESTION or issue.segment_id not in view.segments:
        return issue
    if issue.rule in BLOCKING_RULES:
        return replace(issue, blocking=True)
    if issue.rule in BLOCKING_WHEN_RISKY and _risky_line(view, issue.segment_id, matters):
        return replace(issue, blocking=True)
    return issue


def _risky_line(view: RecipeView, full_id: str, matters: set[str]) -> bool:
    """matters: the sensitive lines of the whole recipe. In one part, before the dish is
    known, only what is sensitive in every dish counts (soda, hing, yeast)."""
    if full_id in matters:
        return True
    label = view.trusted.get(full_id)
    if label is None:
        return sentence_is_risky(view.keys(full_id))
    if label.type is SegmentType.CORRECTION:
        return True  # a correction always blocks, whatever it corrects
    return _risky_ingredient(view, full_id, matters)


def _risky_ingredient(view: RecipeView, full_id: str, matters: set[str]) -> bool:
    """Only for the order of blocking questions: a salt correction before a rice one."""
    if full_id in matters:
        return True
    if full_id not in view.trusted:
        return sentence_is_risky(view.keys(full_id))
    return any(is_risky(name) or sensitive.why_sensitive(name)
               for name in ingredients_corrected(view, full_id))
