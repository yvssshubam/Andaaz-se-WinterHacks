"""Her utensils and her dictionary: what the setup page saves (S12a).

Every route here belongs to a cook, not to a recipe, because setup comes before her first recipe
(the kitchen-set gate). A cook is known by a secret of her own, the cook token: the browser asks for
it once (`claim_cook`), the table keeps only its hash in PROFILE, and every write and every read of
names and sizes needs it. The cook id alone hands out only a count.

Rules kept here (CLAUDE.md section 5):
- A size is always a range. An AR result is stored as Approximate, never as a number, and a range
  narrower than AR can give is refused (a one-number claim).
- No size is ever made up from a kind: a new utensil is Unknown until a source gives a range.
- Only a measure filled level can be weighed, so the grams are good for that utensil, level, only.
"""

import math
import re
import secrets
from dataclasses import dataclass, replace
from fractions import Fraction

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz import auth, store
from andaaz.contracts import Fill, SizeState, UtensilSize
from andaaz.cook_memory import CookMemory, vessel_from_item, vessel_to_item
from andaaz.kitchen_set import KitchenVessel, LinkState, WeighedFood, link_vessel
from andaaz.palm import Range
from andaaz.sizes import size_text
from andaaz.text import match_key
from andaaz.view import RecipeView

MEASURES_WITH, COOKS_IN, OTHERS = "measures_with", "cooks_in", "others"

# What she can pick (measuring doc, "Setting up her utensils"): kind -> (group, the unit her
# words use for it). Only a measuring kind has a unit, and so only it can have a size.
KINDS: dict[str, tuple[str, str | None]] = {
    "katori": (MEASURES_WITH, "katori"), "chammach": (MEASURES_WITH, "spoon"),
    "glass": (MEASURES_WITH, "glass"), "karchi": (MEASURES_WITH, "ladle"),
    "cup": (MEASURES_WITH, "cup"),
    "kadai": (COOKS_IN, None), "tawa": (COOKS_IN, None), "pan": (COOKS_IN, None),
    "cooker": (COOKS_IN, None), "patila": (COOKS_IN, None),
    "plate": (OTHERS, None), "bowl": (OTHERS, None), "other": (OTHERS, None),
}

AR_SOURCE = "ar_capture"
# AR alone cannot be sure within 20 percent (open issue 15: best case about 1.7 high over low).
# Anything narrower did not come from the capture code, so it is refused, not stored.
AR_LEAST_SPREAD = Fraction(12, 10)
AR_MOST_ML = Fraction(20000)
SETTLED_STATES = frozenset({"unknown", "shape_known_width_unknown", "approximate"})

MAX_UTENSILS = 30
MAX_NAMES = 6
MAX_NAME_WORDS = 4
MAX_NAME_CHARS = 40
MAX_WEIGHED = 20
MAX_WEIGHED_GRAMS = Fraction(2000)
MAX_DICTIONARY = 300
MAX_PHOTO_BYTES = 4 * 1024 * 1024
PHOTO_SECONDS = 15 * 60

UTENSIL_ID = re.compile(r"^[0-9a-f]{12}$")
PHOTO_KEY = re.compile(r"^utensils/[0-9a-f]{32}\.jpg$")
NO_CHARACTERS = re.compile(r"[\x00-\x1f\x7f<>]")


class Refused(Exception):
    """A request the cook (or the page) must change. The code is for the page, never her words."""

    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


# ---- who she is ----

def claim_cook(table, cook_id: str, now: str) -> str:
    """Hands out the cook token once. A second claim is refused: the token cannot be read again."""
    token = auth.new_token()
    try:
        table.update_item(
            Key={"pk": store.cook_pk(cook_id), "sk": store.PROFILE_SK},
            UpdateExpression="SET token_hash = :hash, claimed_at = :now",
            ConditionExpression="attribute_not_exists(token_hash)",
            ExpressionAttributeValues={":hash": auth.hash_token(token), ":now": now})
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise Refused(409, "already_claimed") from error
        raise
    return token


def require_cook(table, cook_id: str, token: str | None) -> None:
    found = table.get_item(Key={"pk": store.cook_pk(cook_id), "sk": store.PROFILE_SK},
                           ConsistentRead=True).get("Item", {})
    if not auth.token_matches(token, found.get("token_hash", "")):
        raise Refused(403, "bad_token")


# ---- utensils ----

@dataclass(frozen=True)
class Utensil:
    """A KitchenVessel and what only the setup page needs."""

    vessel: KitchenVessel
    kind: str
    group: str
    photo_key: str | None = None
    ar: dict | None = None  # width, depth and shape from the capture, kept for later (S13, S14)


def list_utensils(table, cook_id: str) -> list[Utensil]:
    return sorted((_utensil_from_item(item) for item in _utensil_items(table, cook_id)), key=_order_key)


def _order_key(utensil: Utensil):
    return (list(KINDS).index(utensil.kind) if utensil.kind in KINDS else len(KINDS), utensil.vessel.vessel_id)


def add_utensil(table, cook_id: str, body: dict, now: str) -> Utensil:
    kind = _kind(body.get("kind"))
    names = _names(body.get("names", []))
    if len(_utensil_items(table, cook_id)) >= MAX_UTENSILS:
        raise Refused(422, "too_many_utensils")
    group, unit = KINDS[kind]
    vessel = KitchenVessel(secrets.token_hex(6), unit or kind, names)
    utensil = Utensil(vessel, kind, group)
    table.put_item(Item=_item(cook_id, utensil, now), ConditionExpression="attribute_not_exists(pk)")
    return utensil


def change_utensil(table, cook_id: str, utensil_id: str, body: dict) -> Utensil:
    """Her names for it, and its kind while nothing is known about its size. The kind is the
    shape model, so a size measured for a katori is never kept for a glass."""
    utensil = _one(table, cook_id, utensil_id)
    names = _names(body["names"]) if "names" in body else utensil.vessel.names
    kind = _kind(body["kind"]) if "kind" in body else utensil.kind
    vessel = replace(utensil.vessel, names=names)
    if kind != utensil.kind:
        if utensil.vessel.size != UtensilSize() or utensil.vessel.weighed or utensil.vessel.width_cm:
            raise Refused(409, "has_a_size")
        group, unit = KINDS[kind]
        utensil = replace(utensil, kind=kind, group=group)
        vessel = replace(vessel, unit=unit or kind)
    changed = replace(utensil, vessel=vessel)
    _save(table, cook_id, changed)
    return changed


def remove_utensil(table, cook_id: str, utensil_id: str) -> str | None:
    """Her taps that named it stay: a final pick of a utensil she has removed still counts
    (kitchen_set.link_vessel). Returns its photo key, for the caller to delete."""
    utensil = _one(table, cook_id, utensil_id)
    table.delete_item(Key=_key(cook_id, utensil_id))
    return utensil.photo_key


def set_ar_size(table, cook_id: str, utensil_id: str, result: dict) -> Utensil:
    """The result of the AR capture (web/setup/ar/result.js). Only a measuring kind has one."""
    utensil = _one(table, cook_id, utensil_id)
    if KINDS[utensil.kind][0] != MEASURES_WITH:
        raise Refused(409, "not_a_measuring_utensil")
    if not isinstance(result, dict) or result.get("state") not in SETTLED_STATES:
        raise Refused(400, "invalid_size")
    if result.get("utensil") != utensil.kind:
        raise Refused(409, "other_kind_measured")
    size, width, form = _size_from_result(result)
    vessel = utensil.vessel
    if size.state is not SizeState.APPROXIMATE and vessel.size.state is SizeState.APPROXIMATE:
        return utensil  # a try that failed never takes away a size she already has
    changed = replace(utensil, vessel=replace(vessel, size=size, width_cm=width, food=None,
                                              fill=Fill.UNKNOWN), ar=form)
    _save(table, cook_id, changed)
    return changed


def weigh_one(table, cook_id: str, utensil_id: str, body: dict) -> Utensil:
    """She filled one of her measures (katori, spoon, glass, cup, ladle) level with a food and weighed
    it. It holds for that food in that utensil only (WeighedFood), and only when it was level."""
    utensil = _one(table, cook_id, utensil_id)
    if utensil.group != MEASURES_WITH:
        raise Refused(409, "only_a_measure_is_weighed")
    if body.get("fill") != Fill.LEVEL.value:
        raise Refused(400, "must_be_level")
    food = _food(body.get("food"))
    grams = _grams(body.get("grams"))
    weighed = (*utensil.vessel.weighed, WeighedFood(food, grams, Fill.LEVEL))[-MAX_WEIGHED:]
    changed = replace(utensil, vessel=replace(utensil.vessel, weighed=weighed))
    _save(table, cook_id, changed)
    return changed


def photo_upload(table, s3, bucket: str, cook_id: str, utensil_id: str) -> dict:
    """A link for the browser to PUT one picture to. It is on the utensil only after photo_done."""
    _one(table, cook_id, utensil_id)
    key = f"utensils/{secrets.token_hex(16)}.jpg"
    link = s3.generate_presigned_url(
        "put_object", Params={"Bucket": bucket, "Key": key, "ContentType": "image/jpeg"},
        ExpiresIn=PHOTO_SECONDS)
    return {"key": key, "upload_url": link, "expires_in": PHOTO_SECONDS, "max_bytes": MAX_PHOTO_BYTES}


def photo_done(table, s3, bucket: str, cook_id: str, utensil_id: str, key) -> Utensil:
    """Checks that the picture arrived and is not too big, then puts it on the utensil. The picture
    it had before is deleted."""
    utensil = _one(table, cook_id, utensil_id)
    if not isinstance(key, str) or not PHOTO_KEY.match(key):
        raise Refused(400, "invalid_photo")
    try:
        head = s3.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        raise Refused(409, "photo_not_uploaded") from error
    if head["ContentLength"] > MAX_PHOTO_BYTES:
        s3.delete_object(Bucket=bucket, Key=key)
        raise Refused(413, "photo_too_big")
    if utensil.photo_key and utensil.photo_key != key:
        s3.delete_object(Bucket=bucket, Key=utensil.photo_key)
    changed = replace(utensil, photo_key=key)
    _save(table, cook_id, changed)
    return changed


# ---- how a utensil is shown ----

def utensil_to_plain(utensil: Utensil) -> dict:
    """What the page gets. A size is its state and a range, and the state is always there."""
    vessel = utensil.vessel
    size = vessel.size
    sized = size.state in {SizeState.SAID_BY_COOK, SizeState.APPROXIMATE}
    return {
        "id": vessel.vessel_id, "kind": utensil.kind, "group": utensil.group, "unit": vessel.unit,
        "names": list(vessel.names), "photo": utensil.photo_key,
        "size": {"state": size.state.value, "text": size_text(size), "measure": size.measure,
                 "source": size.source,
                 **({"low": float(size.low), "high": float(size.high)} if sized else {})},
        "width_cm": {"low": vessel.width_cm.low, "high": vessel.width_cm.high} if vessel.width_cm else None,
        "weighed": [{"food": sorted(row.food), "grams": float(row.grams), "fill": row.fill.value}
                    for row in vessel.weighed],
    }


def link_states(memory: CookMemory) -> list[dict]:
    """Every name she has confirmed, and where it would link now in a recipe where she uses one
    utensil of that kind. Shown with its state, so she can see what is automatic."""
    taps = [tap for learned in memory.learned.values() for tap in learned.utensils]
    seen: dict[tuple[str, str], dict] = {}
    for tap in taps:
        unit = next((v.unit for v in memory.kitchen if v.vessel_id == tap.vessel_id), None)
        if unit is None:
            continue
        key = (" ".join(sorted(match_key(word) for word in tap.name.split())), unit)
        if key in seen:
            continue
        link = link_vessel(RecipeView([]), "no-recipe", tap.name, unit, memory.kitchen, taps)
        seen[key] = {"name": tap.name, "unit": unit, "state": link.state.value,
                     "utensil": link.vessel.vessel_id if link.vessel else None,
                     "grams_possible": link.state in {LinkState.CONFIRMED, LinkState.CONFIRMED_EARLIER,
                                                      LinkState.AUTOMATIC}}
    return list(seen.values())


# ---- her dictionary ----

def list_dictionary(table, cook_id: str) -> list[dict]:
    items = _items(table, cook_id, "DICT#")
    return sorted(({"word": item["word"], "means": item["means"]} for item in items if item.get("means")),
                  key=lambda row: row["word"])


def save_word(table, cook_id: str, body: dict, now: str) -> dict:
    """Her word for an ingredient: "hari mirch" means "green chilli". Kept as she wrote it; the
    key is its matching form, so one word is one item however it is spelled."""
    word, means = _phrase(body.get("word")), _phrase(body.get("means"))
    key = " ".join(match_key(part) for part in word.split())
    if not key:
        raise Refused(400, "invalid_word")
    if key == " ".join(match_key(part) for part in means.split()):
        raise Refused(400, "word_means_itself")
    if len(_items(table, cook_id, "DICT#")) >= MAX_DICTIONARY and not _has(table, cook_id, key):
        raise Refused(422, "dictionary_full")
    table.put_item(Item={"pk": store.cook_pk(cook_id), "sk": store.dict_sk(key), "word": word,
                         "means": means, "saved_at": now})
    return {"word": word, "means": means}


def forget_word(table, cook_id: str, word) -> None:
    key = " ".join(match_key(part) for part in _phrase(word).split())
    table.delete_item(Key={"pk": store.cook_pk(cook_id), "sk": store.dict_sk(key)})


# ---- checks ----

def _size_from_result(result: dict) -> tuple[UtensilSize, Range | None, dict | None]:
    if result["state"] == "unknown":
        return UtensilSize(), None, None
    shape = _number(result.get("shape"), "invalid_size")
    error = _number(result.get("shape_error"), "invalid_size")
    form = {"shape": float(shape), "shape_error": float(error), "wall": str(result.get("wall", ""))[:16],
            "foot": bool(result.get("foot"))}
    if result["state"] == "shape_known_width_unknown":
        return UtensilSize(SizeState.SHAPE_KNOWN_WIDTH_UNKNOWN, shape=shape, shape_error=error), None, form
    low, high = _number(result.get("low"), "invalid_size"), _number(result.get("high"), "invalid_size")
    if result.get("measure") != "ml" or result.get("source") != AR_SOURCE:
        raise Refused(400, "invalid_size")
    if not 0 < low < high <= AR_MOST_ML or high < low * AR_LEAST_SPREAD:
        raise Refused(422, "size_not_a_range")
    width = result.get("width_cm")
    if not isinstance(width, dict):
        raise Refused(400, "invalid_size")
    try:
        width_cm = Range(float(width["low"]), float(width["high"]))
    except (KeyError, TypeError, ValueError) as error_found:
        raise Refused(422, "size_not_a_range") from error_found
    depth = result.get("depth_cm")
    if isinstance(depth, dict):
        form["depth_cm"] = {"low": float(depth.get("low", 0)), "high": float(depth.get("high", 0))}
    form["width_cm"] = {"low": width_cm.low, "high": width_cm.high}
    size = UtensilSize(SizeState.APPROXIMATE, low, high, "ml", AR_SOURCE, shape, error)
    return size, width_cm, form


def _number(value, code: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Refused(400, code)
    return Fraction(str(value))


def _kind(value) -> str:
    if value not in KINDS:
        raise Refused(400, "invalid_kind")
    return value


def _phrase(value) -> str:
    if not isinstance(value, str):
        raise Refused(400, "invalid_text")
    text = " ".join(value.split())
    if not text or len(text) > MAX_NAME_CHARS or len(text.split()) > MAX_NAME_WORDS or NO_CHARACTERS.search(text):
        raise Refused(400, "invalid_text")
    return text


def _names(value) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > MAX_NAMES:
        raise Refused(400, "invalid_names")
    names = []
    for name in value:
        text = _phrase(name)
        if text not in names:
            names.append(text)
    return tuple(names)


def _food(value) -> frozenset[str]:
    keys = frozenset(match_key(word) for word in _phrase(value).split()) - {""}
    if not keys:
        raise Refused(400, "invalid_text")
    return keys


def _grams(value) -> Fraction:
    grams = _number(value, "invalid_grams")
    if not 0 < grams <= MAX_WEIGHED_GRAMS:
        raise Refused(400, "invalid_grams")
    return grams


# ---- storage ----

def _key(cook_id: str, utensil_id: str) -> dict:
    return {"pk": store.cook_pk(cook_id), "sk": store.utensil_sk(utensil_id)}


def _item(cook_id: str, utensil: Utensil, now: str | None = None) -> dict:
    item = vessel_to_item(cook_id, utensil.vessel)
    item |= {"kind": utensil.kind, "group": utensil.group, "photo_key": utensil.photo_key,
             "ar": _decimals(utensil.ar)}
    if now:
        item["created_at"] = now
    return item


def _utensil_from_item(item: dict) -> Utensil:
    kind = item.get("kind", "other")
    return Utensil(vessel_from_item(item), kind, item.get("group", KINDS.get(kind, (OTHERS,))[0]),
                   item.get("photo_key"), _floats(item.get("ar")))


def _save(table, cook_id: str, utensil: Utensil) -> None:
    """Rewrites the item but keeps what the page does not know (its creation time)."""
    old = table.get_item(Key=_key(cook_id, utensil.vessel.vessel_id), ConsistentRead=True).get("Item")
    if old is None:
        raise Refused(404, "utensil_not_found")
    table.put_item(Item=_item(cook_id, utensil, old.get("created_at")))


def _one(table, cook_id: str, utensil_id: str) -> Utensil:
    if not UTENSIL_ID.match(utensil_id):
        raise Refused(404, "utensil_not_found")
    item = table.get_item(Key=_key(cook_id, utensil_id), ConsistentRead=True).get("Item")
    if item is None:
        raise Refused(404, "utensil_not_found")
    return _utensil_from_item(item)


def _utensil_items(table, cook_id: str) -> list[dict]:
    return _items(table, cook_id, "UTENSIL#")


def _has(table, cook_id: str, key: str) -> bool:
    return "Item" in table.get_item(Key={"pk": store.cook_pk(cook_id), "sk": store.dict_sk(key)})


def _items(table, cook_id: str, prefix: str) -> list[dict]:
    found: list[dict] = []
    start: dict = {}
    while True:
        page = table.query(KeyConditionExpression=Key("pk").eq(store.cook_pk(cook_id))
                           & Key("sk").begins_with(prefix), ConsistentRead=True, **start)
        found += page["Items"]
        if not page.get("LastEvaluatedKey"):
            return found
        start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}


def _decimals(value):
    """DynamoDB takes no floats: numbers go in as text."""
    if isinstance(value, dict):
        return {key: _decimals(inner) for key, inner in value.items()}
    if isinstance(value, float):
        return str(value)
    return value


def _floats(value):
    if value is None:
        return None
    if isinstance(value, dict):
        return {key: _floats(inner) for key, inner in value.items()}
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?(e-?\d+)?", value):
        return float(value)
    return value

