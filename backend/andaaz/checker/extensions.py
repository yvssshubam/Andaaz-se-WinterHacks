"""Rule areas that are planned but not built yet.

Each one becomes a module in this package with a function of the same shape:
take the RecipeView, return Issues. Then add it to RULES in __init__.py and
remove it from here. Until then, every report lists it under not_checked, so
nobody can mistake "not built" for "passed".

Empty since S13: the picture rules (andaaz/pictures.py, check_pictures) need the done moments and
the pictures the finish run cuts, so they run in the pictures step and again when she publishes.
"""

from collections.abc import Callable, Iterable

from andaaz.checker.view import Issue, RecipeView

NOT_BUILT: dict[str, Callable[[RecipeView], Iterable[Issue]]] = {}
