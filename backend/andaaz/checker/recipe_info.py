"""A title or a number of people about to be saved is worked out again here."""

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.recipe_info import recipe_info
from andaaz.servings import Servings


def check_saved_info(
    view: RecipeView, title: str | None, servings: Servings | None
) -> list[Issue]:
    """Both must be what she said clearly, or her own answer. Anything else was made up, or
    picked for her ("My Recipe", the first of two dishes, 34 for "3-4")."""
    expected = recipe_info(view)
    issues = []
    if title != expected.title:
        issues.append(Issue("title_is_hers", Level.FAILED,
                            f"the title is {title!r}, but by her words it is {expected.title!r}."))
    if _numbers(servings) != _numbers(expected.servings):
        issues.append(Issue("servings_are_hers", Level.FAILED,
                            f"the servings are {_numbers(servings)}, but by her words they are "
                            f"{_numbers(expected.servings)}."))
    return issues


def _numbers(servings: Servings | None) -> tuple[str, str, str] | None:
    return (str(servings.low), str(servings.high), servings.unit) if servings else None
