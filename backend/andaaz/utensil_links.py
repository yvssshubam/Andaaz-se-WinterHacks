"""Which of her own utensils is behind each "katori" in this recipe, by her names for them.

The rules are in kitchen_set.link_vessel (S08). This module applies them to the lines of a recipe and
asks her once for each name that stays open. How a utensil looks, or its size against her hand, is not
used yet (S13 and S15).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from andaaz.contracts import Button, Line, ReadingStatus
from andaaz.kitchen_set import (
    Confirmation,
    KitchenVessel,
    LinkState,
    VesselLink,
    link_vessel,
    name_key,
)
from andaaz.rules import number_words as numbers
from andaaz.rules.fill_factors import SHAPE_OF_UNIT
from andaaz.text import match_key
from andaaz.view import Issue, Level, Priority, RecipeView

WHICH_UTENSIL = "which_utensil"


@dataclass(frozen=True)
class Group:
    """Lines that name the same utensil in the same words: "do katori", "ek katori"."""

    name: str  # her words for it: "बड़ी कटोरी"
    unit: str
    line_numbers: tuple[int, ...]
    link: VesselLink


def group(view: RecipeView, lines: Iterable[Line], recipe_id: str, kitchen: Sequence[KitchenVessel],
          confirmations: Sequence[Confirmation]) -> list[Group]:
    """In the order she first used them. Only units one of her utensils can measure."""
    found: dict[frozenset[str], list] = {}
    for line in lines:
        name = utensil_name(line)
        if name and line.replaced_by is None:
            row = found.setdefault(name_key(name), [name, line.amount.unit, []])
            row[2].append(line.line_number)
    return [Group(name, unit, tuple(numbers_),
                  link_vessel(view, recipe_id, name, unit, kitchen, confirmations))
            for name, unit, numbers_ in found.values()]


def utensil_name(line: Line) -> str | None:
    """ "दो बड़ी कटोरी चावल": "बड़ी कटोरी". None without a utensil in her amount, or when she said
    it was another amount."""
    if line.amount is None or line.amount.status is not ReadingStatus.PARSED or \
            line.amount.unit not in SHAPE_OF_UNIT or line.amount_answer is not None:
        return None
    said = [word for word in (line.amount_text or "").split()
            if match_key(word) in numbers.UNITS or match_key(word) in numbers.UNIT_SIZES]
    return " ".join(said) or None


def questions(view: RecipeView, lines: Sequence[Line], groups: Iterable[Group],
              kitchen: Iterable[KitchenVessel]) -> Iterable[Issue]:
    """One for each open name. With none of that kind in her set, or two she calls the same, there is
    nothing to pick from, so nothing is asked and her units stay."""
    by_number = {line.line_number: line for line in lines}
    for one in groups:
        if one.link.state is not LinkState.ASK:
            continue
        vessels = [vessel for vessel in kitchen if vessel.unit == one.unit]
        names = [vessel.names[0] if vessel.names else None for vessel in vessels]
        if not vessels or None in names or len(set(names)) < len(names):
            continue
        first = by_number[one.line_numbers[0]]
        issue = view.issue(
            WHICH_UTENSIL, Level.QUESTION, first.segment_id, f"which of her {one.unit}s?",
            first.amount.positions, one.link.vessel.vessel_id if one.link.vessel else None,
            choices=tuple(vessel.vessel_id for vessel in vessels),
            buttons=tuple(Button(vessel.vessel_id, name, name)
                          for vessel, name in zip(vessels, names, strict=True)),
            words={"amount": first.amount_text}, about=one.name)
        yield replace(issue, priority=int(Priority.NORMAL))
