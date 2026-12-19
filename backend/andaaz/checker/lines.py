"""Checks the recipe lines themselves, after they are built or edited.

Labels cannot hold a number, but lines can. This is where "2 katori" is caught
when she said "dedh", or "to taste: 1 tsp" when she gave no amount.
"""

from collections.abc import Iterable

from andaaz.amount_answers import answer_for_card
from andaaz.checker.invented import ingredients_corrected
from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.conditions import condition_before
from andaaz.contracts import CueSense, Line, Segment, UnitKind
from andaaz.corrections import versions
from andaaz.numbers import variable_letter


def check_lines(
    view: RecipeView, lines: Iterable[Line], held_back: Iterable[str] = ()
) -> list[Issue]:
    """Compare every line with her words. held_back: segments already sent to review."""
    issues = []
    lines_by_segment: dict[str, list[Line]] = {}
    for line in lines:
        if line.segment_id not in view.segments:
            issues.append(Issue("line_is_hers", Level.FAILED,
                                f"line {line.line_number} comes from no segment."))
            continue
        lines_by_segment.setdefault(line.segment_id, []).append(line)
        issues.extend(_check_line(view, line))

    held_back = set(held_back)
    for full_id, _, label in view.labelled():
        if full_id in held_back:
            continue
        found = lines_by_segment.get(full_id, [])
        if not found:
            issues.append(view.issue("line_for_every_segment", Level.FAILED, full_id,
                                     "this segment has no line in the recipe."))
            continue
        pairs = [(line.ingredient_words, _positions(line), line.prep_words) for line in found]
        for item in label.items:
            reading = view.amount(full_id, item.amount_words)
            expected = (item.ingredient_words, reading.positions if reading else (), item.prep_words)
            if expected in pairs:
                pairs.remove(expected)
            else:
                issues.append(view.issue(
                    "line_for_every_item", Level.FAILED, full_id,
                    "an ingredient, amount or prep word she said is missing from the recipe.",
                    item.ingredient_words or item.amount_words,
                ))
        if any(ingredient or amount or prep for ingredient, amount, prep in pairs):
            issues.append(view.issue(
                "line_counted_once", Level.FAILED, full_id,
                "the recipe has an ingredient or amount here that no label points at.",
            ))
    issues.extend(_replaced_lines(view, lines_by_segment))
    return issues


def _replaced_lines(view: RecipeView, lines_by_segment: dict[str, list[Line]]) -> Iterable[Issue]:
    """A corrected line must point at the line with her final amount, and no other line
    may be hidden that way. Lines that fit no item are reported above."""
    found = versions(view)
    line_of = {}
    for full_id, _, label in view.labelled():
        for index, item in enumerate(label.items):
            reading = view.amount(full_id, item.amount_words)
            said = (item.ingredient_words, reading.positions if reading else (), item.prep_words)
            line = next((line for line in lines_by_segment.get(full_id, []) if
                         (line.ingredient_words, _positions(line), line.prep_words) == said), None)
            if line is not None:
                line_of[(full_id, index)] = line
    for item, line in line_of.items():
        final = line_of.get(found.current(item))
        if final is None:
            continue  # reported as a missing line
        expected = None if found.is_current(item) else final.line_number
        if line.replaced_by != expected:
            yield view.issue("replaced_line_is_marked", Level.FAILED, line.segment_id,
                             f"line {line.line_number} says it was replaced by "
                             f"{line.replaced_by}, but by her words it is {expected}.")


def _positions(line: Line) -> tuple[int, ...]:
    return line.amount.positions if line.amount else ()


def _check_line(view: RecipeView, line: Line) -> Iterable[Issue]:
    full_id = line.segment_id
    segment = view.segments[full_id]

    def failed(rule: str, message: str) -> Issue:
        return view.issue(rule, Level.FAILED, full_id, f"line {line.line_number}: {message}")

    if line.her_words != segment.text:
        yield failed("her_words_unchanged", "her words are not as recorded.")
    if line.amount is not None and line.amount not in view.readings(full_id):
        to_taste = line.cue_sense is CueSense.TASTE
        yield failed(
            "to_taste_has_no_number" if to_taste else "amount_from_parser",
            "this amount is not what the parser reads in her words.",
        )
    elif line.amount is not None:
        said = " ".join(word.text for word in segment.words_at(line.amount.positions))
        if line.amount_text != said:
            yield failed("her_words_unchanged", f"her amount was {said!r}.")
    answer = answer_for_card(view, line)
    if line.amount_answer != answer:
        yield failed("her_answer_is_on_the_line",
                     f"it carries the answer {line.amount_answer!r}, but hers was {answer!r}.")
    condition = condition_before(view, full_id)
    if line.only_if != condition:
        yield failed("her_condition_is_on_the_line",
                     f"its condition is {line.only_if!r}, but hers was {condition!r}.")
    if not _prep_was_said(segment, line):
        yield failed("her_words_unchanged", f"her prep words are not as recorded: {line.prep!r}.")
    if line.variable is not None and not _variable_fits(line):
        yield failed("amount_from_parser", f"variable {line.variable} does not fit her unit.")
    if not _ingredient_was_said(view, line):
        yield failed("ingredient_in_her_words", f"she did not say {line.ingredient!r}.")


def _variable_fits(line: Line) -> bool:
    if line.amount is None or line.amount.unit_kind is None:
        return False
    if line.amount.unit_kind is UnitKind.COUNT:
        return line.variable == "count"
    letter = variable_letter(line.amount.unit) if line.amount.unit else None
    return letter is not None and line.variable.rstrip("0123456789") == letter


def _prep_was_said(segment: Segment, line: Line) -> bool:
    """The prep text is exactly the words her positions point at, or both are empty."""
    if not line.prep_words:
        return line.prep is None
    if any(not 1 <= position <= len(segment.words) for position in line.prep_words):
        return False
    return line.prep == " ".join(word.text for word in segment.words_at(line.prep_words))


def _ingredient_was_said(view: RecipeView, line: Line) -> bool:
    if line.ingredient is None:
        return not line.ingredient_words
    name = view.ingredient_name(line.ingredient)
    if line.ingredient_words:
        count = len(view.segments[line.segment_id].words)
        if any(not 1 <= position <= count for position in line.ingredient_words):
            return False
        return name == view.ingredient(line.segment_id, line.ingredient_words)
    # A correction may take its ingredient from the line it corrects
    return line.segment_id in view.labels and name in ingredients_corrected(view, line.segment_id)
