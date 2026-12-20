"""Questions about how full a utensil was. Never blocking: the wide range stays meanwhile."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import Line
from andaaz.fill_habit import CHOICES, fill_habit
from andaaz.grams import FILL_NOT_SAID, SAME_FILL, GramsEngine
from andaaz.lines import build_lines
from andaaz.rules.number_words import UNITS
from andaaz.rules.question_words import in_this_utensil
from andaaz.sizes import UtensilLink, plain_number
from andaaz.state import RecipeState
from andaaz.text import match_key

YES, NO = "haan", "nahi"


def fill_questions(view: RecipeView, state: RecipeState) -> Iterable[Issue]:
    engine = GramsEngine(view, state, ())
    asked: set[str] = set()
    for line in build_lines(view.parts, view.settings):
        if not engine.fill_matters(line):
            continue
        link = engine.link_in_her_words(line)
        if link is not None and link.size.measure == "gram":
            if line.segment_id not in view.settings.same_fill_answers:
                yield same_fill_question(view, line, link)
            continue
        unit = line.amount.unit
        habit = fill_habit(view.settings, unit)
        if unit in asked or not habit.needs_asking:
            continue
        asked.add(unit)
        yield view.issue(FILL_NOT_SAID, Level.QUESTION, line.segment_id,
                         f"Level or heaped? You did not say how full your {unit} was.",
                         line.amount.positions, habit.last_pick, choices=CHOICES,
                         words={"amount": line.amount_text}, about=unit)


def same_fill_question(view: RecipeView, line: Line, link: UtensilLink) -> Issue:
    """For a gram size she stated. A weighed katori asks "level or heaped?" instead."""
    grams = plain_number(link.stated)
    her_unit = next(word for word in line.amount_text.split() if match_key(word) in UNITS)
    return view.issue(SAME_FILL, Level.QUESTION, line.segment_id,
                      f"Same as your {grams} g {link.unit}?",
                      suggested_words=YES, choices=(YES, NO),
                      words={"grams": grams, "amount": line.amount_text,
                             "in_this_utensil": in_this_utensil(her_unit)})
