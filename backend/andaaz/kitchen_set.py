"""Her kitchen set: which of her utensils "katori" means in this recipe (measuring doc,
"Her kitchen set" and "Matching to her kitchen set").

| What is known | Link | Grams |
| --- | --- | --- |
| Her tap in this recipe | confirmed | yes |
| A name that is one vessel's own ("badi katori") | automatic | yes |
| The name confirmed in 3 or more earlier recipes, always for the same vessel, with today's set | automatic | yes |
| Ever confirmed for different vessels | asked every time, pre-filled | no |
| Confirmed in 1 or 2, and it is the only vessel of its kind | confirmed earlier | yes |
| Confirmed in 1 or 2, and her set has several katoris | asked, pre-filled | no |
| Never confirmed, one katori in her set | assumed | no |
| A vessel of this kind was added after her confirmations | asked, pre-filled | no |
| Anything else | asked | no |

Her hand in the video then narrows it down (with_palm, palm_match.py):

| Palm ratio | Link so far | Link | Grams |
| --- | --- | --- | --- |
| sure | asked or assumed | by palm ratio, not asked | no |
| agrees, or cannot tell | her tap, or a name | stays | yes |
| rules it out | a name | asked, nothing pre-filled | no |
| rules it out | assumed | asked, with "another one" | no |
| unsure | asked | asked, the nearest pre-filled | no |
| anything | her tap in this recipe | stays: she knows | yes |

Every link is shown with "tap to change". The size is the vessel's, not the recipe's: it is
read from her kitchen set each time, so sizing a vessel once gives grams everywhere.
Saved answers about a sensitive or misheard amount are another matter: they never allow
grams (sensitive.py), also when the vessel link is confirmed.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction

from andaaz.contracts import Fill, UtensilSize
from andaaz.palm import Range
from andaaz.palm_match import Matched, PalmMatch
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules.weight_per_ml import plain_name
from andaaz.sizes import UtensilLink, one_utensil
from andaaz.text import match_key
from andaaz.view import RecipeView

# The design says "after 2 to 3 confirmations": the careful end. Counted in recipes, so
# five lines of one recipe are one confirmation, and only her final pick in it counts.
AUTOMATIC_AFTER = 3


class LinkState(StrEnum):
    CONFIRMED = "confirmed"  # her tap in this recipe
    CONFIRMED_EARLIER = "confirmed_earlier"
    AUTOMATIC = "automatic"
    ASSUMED = "assumed"  # her only katori: shown, but no grams
    BY_PALM = "by_palm"  # measured against her hand, and sure. A suggestion: never grams
    ANOTHER = "another"  # she said it is none of those she set up
    ASK = "ask"


ANOTHER_ONE = "another_one"  # her tap on "another one", where a vessel id would be

CONFIRMED_STATES = frozenset({
    LinkState.CONFIRMED, LinkState.CONFIRMED_EARLIER, LinkState.AUTOMATIC,
})


@dataclass(frozen=True)
class WeighedFood:
    """One of this vessel, full of this food, on her kitchen scale."""

    food: frozenset[str]
    grams: Fraction
    fill: Fill = Fill.UNKNOWN  # level or heaped when she weighed it


@dataclass(frozen=True)
class KitchenVessel:
    """One of her utensils (UTENSIL#)."""

    vessel_id: str
    unit: str  # "katori", "spoon"
    names: tuple[str, ...] = ()  # her names for it: "badi katori"
    size: UtensilSize = field(default_factory=UtensilSize)
    food: frozenset[str] | None = None  # a size in grams holds for this food only
    fill: Fill = Fill.UNKNOWN
    weighed: tuple[WeighedFood, ...] = ()  # oldest first
    width_cm: Range | None = None  # across the rim, from the AR capture


@dataclass(frozen=True)
class Confirmation:
    """Her tap: in this recipe, this name is that vessel. Automatic links are not taps."""

    recipe_id: str
    name: str
    vessel_id: str
    offered: frozenset[str]  # every vessel of this kind in her set when she tapped


@dataclass(frozen=True)
class VesselLink:
    state: LinkState
    vessel: KitchenVessel | None = None  # for ASK, only the pre-filled choice

    @property
    def confirmed(self) -> bool:
        return self.state in CONFIRMED_STATES

    def for_grams(self, food: frozenset[str] | None = None) -> UtensilLink | None:
        """For GramsEngine.for_line, which refuses a link that is not confirmed. food: what
        is in the line. If she weighed this vessel with that very food, that is used."""
        if self.vessel is None:
            return None
        vessel = self.vessel
        weighed = [w for w in vessel.weighed if food and plain_name(w.food) == plain_name(food)]
        if weighed:
            last = weighed[-1]
            return UtensilLink(vessel.unit, UtensilSize.weighed(last.grams), self.confirmed,
                               plain_name(last.food), last.fill, last.grams)
        return UtensilLink(vessel.unit, vessel.size, self.confirmed, vessel.food, vessel.fill)


def link_vessel(
    view: RecipeView,
    recipe_id: str,
    name: str,
    unit: str,
    kitchen: Iterable[KitchenVessel],
    confirmations: Sequence[Confirmation] = (),
) -> VesselLink:
    """name: her words for the utensil in this recipe ("katori", "badi katori").
    confirmations: every saved tap of hers, oldest first."""
    key = name_key(name)
    same_kind = {vessel.vessel_id: vessel for vessel in kitchen if vessel.unit == unit}
    all_taps = _final_picks(tap for tap in confirmations if name_key(tap.name) == key)
    if any(tap.recipe_id == recipe_id and tap.vessel_id == ANOTHER_ONE for tap in all_taps):
        return VesselLink(LinkState.ANOTHER)
    taps = [tap for tap in all_taps if tap.vessel_id in same_kind]
    here = [tap for tap in taps if tap.recipe_id == recipe_id]
    if here:
        return VesselLink(LinkState.CONFIRMED, same_kind[here[-1].vessel_id])

    only_kind = key == {unit}  # just "katori": it does not say which one
    if not only_kind:
        named = [vessel for vessel in same_kind.values()
                 if key in {name_key(other) for other in vessel.names}]
        if len(named) == 1:
            return VesselLink(LinkState.AUTOMATIC, named[0])
    # A final pick of a vessel she has removed since counts here too
    always_the_same = len({tap.vessel_id for tap in all_taps}) == 1
    return _from_earlier_taps(view, unit, only_kind, same_kind, taps, always_the_same)


def _from_earlier_taps(view, unit, only_kind, same_kind, taps, always_the_same) -> VesselLink:
    last = same_kind[taps[-1].vessel_id] if taps else None
    if only_kind and not one_utensil(view, unit):
        return VesselLink(LinkState.ASK, last)  # "doosri katori": never quietly the same one
    if last is None:
        if only_kind and len(same_kind) == 1:
            return VesselLink(LinkState.ASSUMED, next(iter(same_kind.values())))
        return VesselLink(LinkState.ASK)
    if not always_the_same:
        return VesselLink(LinkState.ASK, last)  # she uses this name for more than one
    # Taps from before a vessel was added say nothing about the choice she has now
    knew_them_all = [tap for tap in taps if tap.offered >= same_kind.keys()]
    if len(knew_them_all) >= AUTOMATIC_AFTER:
        return VesselLink(LinkState.AUTOMATIC, last)
    if not knew_them_all or (only_kind and len(same_kind) > 1):
        return VesselLink(LinkState.ASK, last)
    return VesselLink(LinkState.CONFIRMED_EARLIER, last)


def with_palm(link: VesselLink, found: PalmMatch, vessels: Iterable[KitchenVessel],
              one_name_one_utensil: bool) -> VesselLink:
    """The link by her words, after looking at her hand. one_name_one_utensil: she uses one katori
    in this recipe. With a "doosri katori" a clip of one line says nothing about the others."""
    if link.state in {LinkState.CONFIRMED, LinkState.ANOTHER}:
        return link
    by_id = {vessel.vessel_id: vessel for vessel in vessels}
    if link.state in CONFIRMED_STATES:
        fits = found.result is not Matched.NO_MATCH and \
            (not found.could_be or link.vessel.vessel_id in found.could_be)
        return link if fits else VesselLink(LinkState.ASK)
    if found.result is Matched.SURE and one_name_one_utensil:
        return VesselLink(LinkState.BY_PALM, by_id[found.vessel_id])
    if link.state is LinkState.ASSUMED and found.result is not Matched.NO_MATCH:
        return link
    if found.result is Matched.NO_MATCH:
        return VesselLink(LinkState.ASK)
    return VesselLink(LinkState.ASK, by_id[found.vessel_id]) if found.vessel_id else link


def _final_picks(taps: Iterable[Confirmation]) -> list[Confirmation]:
    """Her last tap in each recipe. A mis-tap she fixed there does not count."""
    final: dict[str, Confirmation] = {}
    for tap in taps:
        final.pop(tap.recipe_id, None)
        final[tap.recipe_id] = tap
    return list(final.values())


def name_key(name: str) -> frozenset[str]:
    """ "Choti katori" and "छोटी कटोरी" are one name; so are "katori" and "कटोरी"."""
    keys = [match_key(word) for word in name.split()]
    return frozenset(
        numbers.UNITS.get(key) or numbers.UNIT_SIZES.get(key) or key
        for key in keys if key not in words.FUNCTION_WORDS
    )
