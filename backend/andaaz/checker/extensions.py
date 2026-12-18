"""Rule areas that are planned but not built yet.

Each one becomes a module in this package with a function of the same shape:
take the RecipeView, return Issues. Then add it to RULES in __init__.py and
remove it from here. Until then, every report lists it under not_checked, so
nobody can mistake "not built" for "passed".
"""

from collections.abc import Iterable

from andaaz.checker.view import Issue, RecipeView


def texture(view: RecipeView) -> Iterable[Issue]:
    """S08: target words exist, and "aise" is never published as a bare "like this"."""
    raise NotImplementedError("texture rules are not built yet (S08)")


def sensitive_amounts(view: RecipeView) -> Iterable[Issue]:
    """S08: fixed rule tables. Also fills CheckSettings.careful_segments, which turns a
    low-confidence note into a question."""
    raise NotImplementedError("sensitive amount rules are not built yet (S08)")


def pictures(view: RecipeView) -> Iterable[Issue]:
    """S13: frames only from the confirmed moment, each with its evidence level."""
    raise NotImplementedError("picture rules are not built yet (S13)")


NOT_BUILT = {rule.__name__: rule for rule in (texture, sensitive_amounts, pictures)}
