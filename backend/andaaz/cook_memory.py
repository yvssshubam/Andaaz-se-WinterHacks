"""What one cook has taught the app: her utensils, her words and her earlier answers.

| Item (under COOK#{id}) | Holds | Written by |
| --- | --- | --- |
| UTENSIL#{id} | one utensil: her names for it, its size, what she weighed in it | S12a |
| DICT#{word} | {"means": name}: a word of hers that she said means this ingredient | S12a |
| PROFILE.learned | recipe id -> what her answers in that recipe taught (learn) | S11 |

Nothing here is ever made up: a cook with no items has an empty memory. What she taught in one
recipe is replaced as a whole when she changes an answer there, so a mis-tap is not remembered.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from boto3.dynamodb.conditions import Key

from andaaz import store
from andaaz.contracts import Fill, UtensilSize, from_plain, to_plain
from andaaz.kitchen_set import Confirmation, KitchenVessel, WeighedFood
from andaaz.palm import PalmRatio, Range
from andaaz.view import FillPick, SavedAnswer


@dataclass(frozen=True)
class Learned:
    """What her answers in one recipe say about later ones."""

    sensitive: tuple[SavedAnswer, ...] = ()
    fills: tuple[FillPick, ...] = ()
    utensils: tuple[Confirmation, ...] = ()
    palms: tuple[tuple[str, PalmRatio], ...] = ()  # vessel id, and how it looked in her hand


@dataclass(frozen=True)
class CookMemory:
    kitchen: tuple[KitchenVessel, ...] = ()
    aliases: Mapping[str, str] = field(default_factory=dict)  # her word -> ingredient name
    learned: Mapping[str, Learned] = field(default_factory=dict)  # recipe id -> Learned, oldest first

    def earlier(self, recipe_id: str) -> list[Learned]:
        return [learned for recipe, learned in self.learned.items() if recipe != recipe_id]

    def palms(self, recipe_id: str) -> dict[str, list[PalmRatio]]:
        """Her utensils in her hand, in her other recipes, oldest first."""
        found: dict[str, list[PalmRatio]] = {}
        for learned in self.earlier(recipe_id):
            for vessel_id, ratio in learned.palms:
                found.setdefault(vessel_id, []).append(ratio)
        return found


EMPTY = CookMemory()


def read_memory(table, cook_id: str) -> CookMemory:
    items = _items(table, cook_id)
    profile = next((item for item in items if item["sk"] == store.PROFILE_SK), {})
    saved = sorted(profile.get("learned", {}).items(), key=lambda row: row[1]["at"])
    return CookMemory(
        kitchen=tuple(vessel_from_item(item) for item in items if item["sk"].startswith("UTENSIL#")),
        aliases={item["sk"].removeprefix("DICT#"): item["means"]
                 for item in items if item["sk"].startswith("DICT#") and item.get("means")},
        learned={recipe_id: _learned_from(row) for recipe_id, row in saved},
    )


def learn(table, cook_id: str, recipe_id: str, learned: Learned, now: str) -> None:
    """Replaces what this recipe taught. now keeps the recipes in order."""
    key = {"pk": store.cook_pk(cook_id), "sk": store.PROFILE_SK}
    table.update_item(Key=key, UpdateExpression="SET learned = if_not_exists(learned, :none)",
                      ExpressionAttributeValues={":none": {}})
    table.update_item(
        Key=key, UpdateExpression="SET learned.#recipe = :row",
        ExpressionAttributeNames={"#recipe": recipe_id},
        ExpressionAttributeValues={":row": {
            "at": now, "sensitive": to_plain(learned.sensitive), "fills": to_plain(learned.fills),
            "utensils": [{"name": tap.name, "vessel_id": tap.vessel_id, "offered": sorted(tap.offered)}
                         for tap in learned.utensils],
            "palms": [{"vessel_id": vessel_id, "low": str(ratio.palms.low), "high": str(ratio.palms.high),
                       "shape_doubt": str(ratio.shape_doubt), "usual_grip": ratio.usual_grip}
                      for vessel_id, ratio in learned.palms],
            "recipe_id": recipe_id}})


def _learned_from(row: dict) -> Learned:
    return Learned(
        sensitive=tuple(from_plain(SavedAnswer, dict(saved)) for saved in row["sensitive"]),
        fills=tuple(from_plain(FillPick, dict(pick)) for pick in row["fills"]),
        utensils=tuple(Confirmation(row["recipe_id"], tap["name"], tap["vessel_id"],
                                    frozenset(tap["offered"])) for tap in row["utensils"]),
        # Saved before S15: none
        palms=tuple((seen["vessel_id"], PalmRatio(Range(float(seen["low"]), float(seen["high"])),
                                                  float(seen["shape_doubt"]), seen["usual_grip"]))
                    for seen in row.get("palms", ())))


def vessel_to_item(cook_id: str, vessel: KitchenVessel) -> dict:
    return {
        "pk": store.cook_pk(cook_id), "sk": store.utensil_sk(vessel.vessel_id),
        "unit": vessel.unit, "names": list(vessel.names), "size": to_plain(vessel.size),
        "food": sorted(vessel.food) if vessel.food else None, "fill": vessel.fill.value,
        "weighed": [{"food": sorted(row.food), "grams": str(row.grams), "fill": row.fill.value}
                    for row in vessel.weighed],
        "width_cm": [str(vessel.width_cm.low), str(vessel.width_cm.high)] if vessel.width_cm else None,
    }


def vessel_from_item(item: dict) -> KitchenVessel:
    return KitchenVessel(
        vessel_id=item["sk"].removeprefix("UTENSIL#"), unit=item["unit"], names=tuple(item["names"]),
        size=from_plain(UtensilSize, dict(item["size"])),
        food=frozenset(item["food"]) if item.get("food") else None, fill=Fill(item["fill"]),
        weighed=tuple(WeighedFood(frozenset(row["food"]), Fraction(row["grams"]), Fill(row["fill"]))
                      for row in item["weighed"]),
        width_cm=Range(*map(float, item["width_cm"])) if item.get("width_cm") else None)


def _items(table, cook_id: str) -> list[dict]:
    found: list[dict] = []
    start: dict = {}
    while True:
        page = table.query(KeyConditionExpression=Key("pk").eq(store.cook_pk(cook_id)),
                           ConsistentRead=True, **start)
        found += page["Items"]
        if not page.get("LastEvaluatedKey"):
            return found
        start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}
