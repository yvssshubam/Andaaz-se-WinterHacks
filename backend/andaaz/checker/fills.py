"""Questions about how full a utensil was. Never blocking: the wide range stays meanwhile."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.fill_habit import CHOICES, fill_habit
from andaaz.grams import FILL_NOT_SAID, SAME_FILL, GramsEngine
from andaaz.lines import build_lines
from andaaz.sizes import UtensilLink, plain_number
from andaaz.state import RecipeState

YES, NO = "haan", "nahi"


def fill_questions(view: RecipeView, state: RecipeState) -> Iterable[Issue]:
    engine = GramsEngine(view, state, ())
    asked: set[str] = set()
    for line in build_lines(view.parts):
        if not engine.fill_matters(line):
            continue
        link = engine.link_in_her_words(line)
        if link is not None and link.size.measure == "gram":
            if line.segment_id not in view.settings.same_fill_answers:
                yield same_fill_question(view, line.segment_id, link)
            continue
        unit = line.amount.unit
        habit = fill_habit(view.settings, unit)
        if unit in asked or not habit.needs_asking:
            continue
        asked.add(unit)
        yield view.issue(FILL_NOT_SAID, Level.QUESTION, line.segment_id,
                         f"Level or heaped? You did not say how full your {unit} was.",
                         line.amount.positions, habit.last_pick, choices=CHOICES)


def same_fill_question(view: RecipeView, full_id: str, link: UtensilLink) -> Issue:
    """For a gram size she stated. A weighed katori asks "level or heaped?" instead."""
    return view.issue(SAME_FILL, Level.QUESTION, full_id,
                      f"Same as your {plain_number(link.stated)} g {link.unit}?",
                      suggested_words=YES, choices=(YES, NO))
