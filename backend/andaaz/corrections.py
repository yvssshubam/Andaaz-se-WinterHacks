"""Which line holds her final amount after "sorry, nahi nahi, dedh chammach".

A corrected line is replaced by the newest correction of the same ingredient. When a
correction cannot be tied to one line (no link, two ingredients, or a "sorry" line
nobody understood), every line it might mean is doubtful, and a doubtful line never
gets grams.
"""

from dataclasses import dataclass, field

from andaaz.contracts import ReadingStatus, SegmentType
from andaaz.doubted import amounts_taken_back
from andaaz.numbers import is_the_amount_taken_back
from andaaz.rules import number_words as numbers
from andaaz.view import RecipeView

ItemId = tuple[str, int]  # (full segment id, index in label.items)


def first_version(view: RecipeView, full_id: str) -> str:
    """Follow "sorry... nahi nahi..." chains back to the line they correct."""
    seen = set()
    while full_id not in seen and is_correction(view, full_id):
        seen.add(full_id)
        full_id = view.link(full_id) or full_id
    return full_id


def is_correction(view: RecipeView, full_id: str) -> bool:
    label = view.trusted.get(full_id)
    return label is not None and label.type is SegmentType.CORRECTION


@dataclass
class Versions:
    newest: dict[ItemId, ItemId] = field(default_factory=dict)  # original -> its last correction
    original: dict[ItemId, ItemId] = field(default_factory=dict)  # correction -> original
    doubtful: set[ItemId] = field(default_factory=set)

    def current(self, item: ItemId) -> ItemId:
        return self.newest.get(self.original.get(item, item), item)

    def is_current(self, item: ItemId) -> bool:
        return self.current(item) == item


def versions(view: RecipeView) -> Versions:
    found = Versions()
    for full_id in view.ids:
        label = view.trusted.get(full_id)
        if label is None:
            if _sounds_like_a_correction(view.keys(full_id)) and \
                    not _took_back_something_else(view, full_id):
                _doubt(view, found, full_id, None)
        elif label.type is SegmentType.CORRECTION:
            _read_correction(view, found, full_id)
    return found


def _took_back_something_else(view: RecipeView, full_id: str) -> bool:
    """ "Nahi nahi, 2.5 nahi" leaves no line in doubt when the line after it corrects the
    amount, or when the last amount placed before it was another number."""
    taken = amounts_taken_back(view.words(full_id))
    if not taken:
        return False
    following = view.ids[view.index(full_id) + 1:][:1]
    if following and is_correction(view, following[0]):
        return True
    last = _last_amount_before(view, full_id)
    return last not in view.trusted or not any(
        is_the_amount_taken_back(reading, back)
        for reading in view.readings(last) for back in taken)


def _read_correction(view: RecipeView, found: Versions, full_id: str) -> None:
    label = view.trusted[full_id]
    original = first_version(view, full_id)
    linked = original in view.trusted and view.is_before(original, full_id) \
        and not is_correction(view, original)
    if not label.items:
        _doubt(view, found, full_id, None)
        return
    for index, item in enumerate(label.items):
        name = view.ingredient(full_id, item.ingredient_words) if item.ingredient_words else None
        target = _corrected_item(view, original, name) if linked and item.amount_words else None
        if target is None:
            found.doubtful.add((full_id, index))
            _doubt(view, found, full_id, name)
            continue
        found.original[(full_id, index)] = target
        found.newest[target] = (full_id, index)


def _corrected_item(view: RecipeView, original: str, name: frozenset[str] | None) -> ItemId | None:
    items = view.trusted[original].items
    if name is None:
        return (original, 0) if len(items) == 1 else None
    fits = [index for index, item in enumerate(items)
            if item.ingredient_words and _related(name, view.ingredient(original, item.ingredient_words))]
    return (original, fits[0]) if len(fits) == 1 else None


def _doubt(view: RecipeView, found: Versions, full_id: str, name: frozenset[str] | None) -> None:
    """Mark what this correction may mean: earlier lines with the ingredient it names,
    or else the last line before it that had an amount."""
    earlier = [(other, index, item) for other, label in view.trusted.items()
               if view.is_before(other, full_id) for index, item in enumerate(label.items)]
    keys = frozenset(view.keys(full_id))
    named = [
        (other, index) for other, index, item in earlier if item.ingredient_words
        and (_related(name, view.ingredient(other, item.ingredient_words)) if name
             else view.ingredient(other, item.ingredient_words) <= keys)
    ]
    if not named:
        with_amounts = [(other, index) for other, index, item in earlier if item.amount_words]
        if with_amounts:
            last = max(with_amounts, key=lambda pair: view.index(pair[0]))[0]
            named = [pair for pair in with_amounts if pair[0] == last]
    for item in named:
        found.doubtful |= {item, found.original.get(item, item)}


def _related(first: frozenset[str], second: frozenset[str]) -> bool:
    return first <= second or second <= first


def _sounds_like_a_correction(keys: list[str]) -> bool:
    return any(
        key in numbers.CORRECTIONS
        or (key in numbers.NAHI and keys[index + 1:index + 2] == [key])
        for index, key in enumerate(keys)
    )


def may_be_corrected(view: RecipeView, full_id: str) -> bool:
    """A "sorry" after this line may mean it: linked to it, or tied to no line at all
    while this was the last amount she had said."""
    for other in view.ids[view.index(full_id) + 1:]:
        linked = None
        if is_correction(view, other):
            first = first_version(view, other)
            linked = first if first != other and not is_correction(view, first) else None
        elif other in view.trusted or not _sounds_like_a_correction(view.keys(other)):
            continue
        if full_id == (linked or _last_amount_before(view, other)):
            return True
    return False


def _last_amount_before(view: RecipeView, full_id: str) -> str | None:
    return next((other for other in reversed(view.ids[:view.index(full_id)])
                 if has_open_amount(view, other)
                 or any(reading.is_ingredient_amount for reading in view.readings(other))), None)


def has_open_amount(view: RecipeView, full_id: str) -> bool:
    """A misheard or unclear amount on this line is already a question."""
    return any(reading.status in {ReadingStatus.SUSPECT, ReadingStatus.UNPARSED}
               for reading in view.readings(full_id))
