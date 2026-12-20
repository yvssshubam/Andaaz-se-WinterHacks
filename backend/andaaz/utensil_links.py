"""Which of her own utensils is behind each "katori" in this recipe, by her names for them.

The rules are in kitchen_set (link_vessel, and with_palm for her hand in the video). This module applies
them to the lines of a recipe and asks her once for each name that stays open. How a utensil looks is
not used yet (S13). No recipe has palm readings until S14 measures frames.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from andaaz.contracts import Button, Line, ReadingStatus
from andaaz.kitchen_set import (
    ANOTHER_ONE,
    CONFIRMED_STATES,
    Confirmation,
    KitchenVessel,
    LinkState,
    VesselLink,
    link_vessel,
    name_key,
    with_palm,
)
from andaaz.palm import PalmRatio
from andaaz.palm_match import KnownKatori, Matched, PalmMatch, guess_by_order, match
from andaaz.rules import number_words as numbers
from andaaz.rules.fill_factors import SHAPE_OF_UNIT
from andaaz.rules.question_words import ANOTHER_UTENSIL
from andaaz.sizes import one_utensil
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
    palm: PalmMatch | None = None  # what her hand says. None when no clip of it could be read
    by_words: LinkState | None = None  # the link before that


@dataclass(frozen=True)
class Held:
    """The utensil she holds just before one line, measured against her hand (S14, palm.read_clip)."""

    line_number: int
    ratio: PalmRatio


def group(view: RecipeView, lines: Iterable[Line], recipe_id: str, kitchen: Sequence[KitchenVessel],
          confirmations: Sequence[Confirmation], held: Sequence[Held] = (),
          learned: Mapping[str, Sequence[PalmRatio]] | None = None) -> list[Group]:
    """In the order she first used them. Only units one of her utensils can measure.
    learned: by vessel id, her utensils as they looked in her hand in other recipes."""
    found: dict[frozenset[str], list] = {}
    for line in lines:
        name = utensil_name(line)
        if name and line.replaced_by is None:
            row = found.setdefault(name_key(name), [name, line.amount.unit, []])
            row[2].append(line.line_number)
    groups = [Group(name, unit, tuple(numbers_),
                    link_vessel(view, recipe_id, name, unit, kitchen, confirmations))
              for name, unit, numbers_ in found.values()]
    return _looked_at(view, groups, kitchen, held, learned or {})


def _looked_at(view: RecipeView, groups: list[Group], kitchen: Sequence[KitchenVessel],
               held: Sequence[Held], learned: Mapping[str, Sequence[PalmRatio]]) -> list[Group]:
    readings = [[one.ratio for one in held if one.line_number in group.line_numbers] for group in groups]
    matched = [match(mine, _known(kitchen, group.unit, learned)) if mine else None
               for group, mine in zip(groups, readings, strict=True)]
    # Her first video: which of two is bigger can at least pre-fill the question
    for unit in {group.unit for group in groups}:
        known = _known(kitchen, unit, learned)
        here = [at for at, group in enumerate(groups) if group.unit == unit and len(readings[at]) == 1]
        if known and not any(one.seen for one in known):
            for at, name in zip(here, guess_by_order([readings[at][0] for at in here], known),
                                strict=True):
                matched[at] = replace(matched[at], vessel_id=name)
    return [by_palm(view, group, found, kitchen) if found else group
            for group, found in zip(groups, matched, strict=True)]


def by_palm(view: RecipeView, group: Group, found: PalmMatch, kitchen: Sequence[KitchenVessel]) -> Group:
    vessels = [vessel for vessel in kitchen if vessel.unit == group.unit]
    if not vessels:
        return group  # nothing to compare with
    only_kind = name_key(group.name) == {group.unit}
    link = with_palm(group.link, found, vessels, not only_kind or one_utensil(view, group.unit))
    return replace(group, link=link, palm=found, by_words=group.link.state)


def _known(kitchen: Iterable[KitchenVessel], unit: str,
           learned: Mapping[str, Sequence[PalmRatio]]) -> list[KnownKatori]:
    return [KnownKatori(vessel.vessel_id, tuple(learned.get(vessel.vessel_id, ())), vessel.width_cm)
            for vessel in kitchen if vessel.unit == unit]


def taught(groups: Iterable[Group], held: Iterable[Held]) -> tuple[tuple[str, PalmRatio], ...]:
    """What this recipe says about how her utensils look in her hand: only where she said which one it
    was. A link made by palm ratio teaches nothing, or one mistake would go on proving itself."""
    vessel_of = {number: group.link.vessel.vessel_id for group in groups
                 if group.link.state in CONFIRMED_STATES for number in group.line_numbers}
    return tuple((vessel_of[one.line_number], one.ratio) for one in held if one.line_number in vessel_of)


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
        buttons = [Button(vessel.vessel_id, name, name)
                   for vessel, name in zip(vessels, names, strict=True)]
        variant, words = _why_asked(one)
        if one.palm:
            buttons.append(Button(ANOTHER_ONE, *ANOTHER_UTENSIL))
        issue = view.issue(
            WHICH_UTENSIL, Level.QUESTION, first.segment_id, f"which of her {one.unit}s?",
            first.amount.positions, one.link.vessel.vessel_id if one.link.vessel else None,
            choices=tuple(button.value for button in buttons), buttons=tuple(buttons),
            words={"amount": first.amount_text, **words}, about=one.name, variant=variant)
        yield replace(issue, priority=int(Priority.NORMAL))


def _why_asked(group: Group) -> tuple[str, dict[str, str]]:
    """The wording, by what her hand said. A name that does not fit is never told to her as a mistake."""
    if group.palm is None:
        return "", {}
    if group.by_words in CONFIRMED_STATES:
        return "check", {}
    if group.palm.result is Matched.NO_MATCH:
        return "none_fits", {}
    if group.link.vessel and group.palm.vessel_id == group.link.vessel.vessel_id:
        return "nearest", {"guess": group.link.vessel.names[0]}
    return "", {}
