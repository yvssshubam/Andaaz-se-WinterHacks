# ruff: noqa: F811
"""Her utensils and her dictionary (S12a gate 1): the cook token, sizes as ranges, weighing,
pictures, automatic links shown with their state. DynamoDB and S3 are moto; the AR results are
made by the real browser code in node."""

import json
import logging
import shutil
from fractions import Fraction

import pytest
from andaaz import auth, kitchen_api, store
from andaaz.contracts import Fill, SizeState
from andaaz.cook_memory import Learned, learn, read_memory
from andaaz.kitchen_set import Confirmation, LinkState, VesselLink, name_key
from test_api import BUCKET, call, env, make_api  # noqa: F401  (env is a fixture)
from test_ar_result import GOOD_MOVE, SHAPE, ar_result

COOK = "cook-0123456789"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def token_for(api, cook=COOK):
    status, body = call(api, "POST", f"/cooks/{cook}/claim")
    assert status == 201
    return body["cook_token"]


def add(api, token, kind="katori", names=(), cook=COOK):
    status, body = call(api, "POST", f"/cooks/{cook}/utensils", {"kind": kind, "names": list(names)}, token=token)
    assert status == 201, body
    return body


def size_path(utensil, cook=COOK):
    return f"/cooks/{cook}/utensils/{utensil['id']}/size"


GOOD = {"state": "approximate", "low": 150, "high": 210, "measure": "ml", "source": "ar_capture",
        "utensil": "katori", "shape": 0.255, "shape_error": 0.013, "wall": "straight", "foot": False,
        "width_cm": {"low": 9.1, "high": 10.4}, "depth_cm": {"low": 3.0, "high": 4.2}}


# ---- the cook token ----

def test_the_cook_token_is_shown_once_and_only_its_hash_is_kept(env):
    api = make_api(env)
    token = token_for(api)
    item = env[0].get_item(Key={"pk": store.cook_pk(COOK), "sk": store.PROFILE_SK})["Item"]
    assert item["token_hash"] == auth.hash_token(token)
    assert token not in json.dumps(item, default=str)
    assert call(api, "POST", f"/cooks/{COOK}/claim")[:2] == (409, {"error": "already_claimed"})


def test_nothing_is_handed_out_without_the_cook_token(env):
    api = make_api(env)
    token = token_for(api)
    add(api, token, names=["badi katori"])
    for method, path in (("GET", f"/cooks/{COOK}/utensils"), ("GET", f"/cooks/{COOK}/dictionary"),
                         ("POST", f"/cooks/{COOK}/utensils"), ("POST", f"/cooks/{COOK}/dictionary")):
        assert call(api, method, path, {})[0] == 403
        assert call(api, method, path, {}, token="wrong")[0] == 403
    # The cook id alone still gives only a count, as before
    status, body = call(api, "GET", f"/cooks/{COOK}/kitchen-set")
    assert (status, body["utensil_count"]) == (200, 1)
    assert "badi" not in json.dumps(body)


def test_one_cooks_token_does_not_open_another_cooks_kitchen(env):
    api = make_api(env)
    mine, other = token_for(api), token_for(api, "cook-other-12345")
    add(api, mine, names=["meri katori"])
    assert call(api, "GET", "/cooks/cook-other-12345/utensils", token=mine)[0] == 403
    assert call(api, "GET", "/cooks/cook-other-12345/utensils", token=other)[1]["utensils"] == []


def test_an_unclaimed_cook_has_no_token_to_guess(env):
    api = make_api(env)
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token="anything")[0] == 403


def test_the_log_carries_the_kind_of_route_only(env, caplog):
    api = make_api(env)
    with caplog.at_level(logging.INFO):
        token = token_for(api)
        add(api, token)
    assert COOK not in caplog.text and token not in caplog.text
    assert "claim" in caplog.text and "utensils" in caplog.text


# ---- adding and changing ----

def test_a_new_utensil_is_unknown_in_size_and_has_its_group_and_unit(env):
    api = make_api(env)
    token = token_for(api)
    katori = add(api, token, "katori", ["badi katori", "  dal  wali katori "])
    assert katori["group"] == "measures_with" and katori["unit"] == "katori"
    assert katori["names"] == ["badi katori", "dal wali katori"]
    assert katori["size"] == {"state": "unknown", "text": "size unknown", "measure": None, "source": None}
    assert katori["width_cm"] is None and katori["weighed"] == []
    assert add(api, token, "chammach")["unit"] == "spoon"
    assert add(api, token, "kadai")["group"] == "cooks_in"
    assert add(api, token, "plate")["group"] == "others"


@pytest.mark.parametrize("body", [{"kind": "ship"}, {}, {"kind": "katori", "names": "badi"},
                                  {"kind": "katori", "names": [""]}, {"kind": "katori", "names": [5]},
                                  {"kind": "katori", "names": ["a b c d e"]},
                                  {"kind": "katori", "names": ["<b>x</b>"]},
                                  {"kind": "katori", "names": ["x"] * 7}])
def test_a_bad_utensil_is_refused(env, body):
    api = make_api(env)
    token = token_for(api)
    assert call(api, "POST", f"/cooks/{COOK}/utensils", body, token=token)[0] == 400


def test_she_cannot_add_without_limit(env):
    api = make_api(env)
    token = token_for(api)
    for _ in range(kitchen_api.MAX_UTENSILS):
        add(api, token, "other")
    assert call(api, "POST", f"/cooks/{COOK}/utensils", {"kind": "other"}, token=token)[:2] == \
        (422, {"error": "too_many_utensils"})


def test_listing_gives_every_utensil_and_a_second_visit_finds_them(env):
    api = make_api(env)
    token = token_for(api)
    first, second = add(api, token, "katori", ["badi katori"]), add(api, token, "glass")
    body = call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]
    assert {u["id"] for u in body["utensils"]} == {first["id"], second["id"]}
    # A new Api object is a new visit: nothing is held in memory
    again = call(make_api(env), "GET", f"/cooks/{COOK}/utensils", token=token)[1]
    assert again["utensils"] == body["utensils"]


def test_changing_names_and_kind(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, "katori")
    path = f"/cooks/{COOK}/utensils/{made['id']}"
    status, body = call(api, "POST", path, {"names": ["choti katori"], "kind": "cup"}, token=token)
    assert (status, body["names"], body["kind"], body["unit"]) == (200, ["choti katori"], "cup", "cup")
    assert call(api, "POST", f"/cooks/{COOK}/utensils/{'0' * 12}", {"names": []}, token=token)[0] == 404
    assert call(api, "POST", f"/cooks/{COOK}/utensils/nope", {"names": []}, token=token)[0] == 404


def test_the_kind_cannot_change_once_a_size_was_measured(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, "katori")
    assert call(api, "POST", size_path(made), GOOD, token=token)[0] == 200
    status, body = call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}", {"kind": "glass"}, token=token)
    assert (status, body) == (409, {"error": "has_a_size"})
    assert call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}", {"names": ["x"]}, token=token)[0] == 200


def test_removing_a_utensil(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert call(api, "DELETE", f"/cooks/{COOK}/utensils/{made['id']}", token=token)[0] == 200
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["utensils"] == []
    assert call(api, "GET", f"/cooks/{COOK}/kitchen-set")[1]["utensil_count"] == 0
    assert call(api, "DELETE", f"/cooks/{COOK}/utensils/{made['id']}", token=token)[0] == 404


# ---- the AR result ----

@needs_node
def test_a_real_ar_result_becomes_an_approximate_range(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, "katori", ["badi katori"])
    result = ar_result(GOOD_MOVE, SHAPE)
    assert result["state"] == "approximate"
    status, body = call(api, "POST", size_path(made), result, token=token)
    assert status == 200
    size = body["size"]
    assert size["state"] == "approximate" and size["source"] == "ar_capture" and size["measure"] == "ml"
    assert (size["low"], size["high"]) == (result["low"], result["high"])
    assert size["text"].startswith("about ") and " to " in size["text"]
    assert body["width_cm"] == result["width_cm"]
    assert set(size) == {"state", "text", "measure", "source", "low", "high"}  # no middle value
    # The backend reads it back as the same size: a second recipe finds it
    vessel = read_memory(env[0], COOK).kitchen[0]
    assert vessel.size.state is SizeState.APPROXIMATE
    assert vessel.size.low == Fraction(str(result["low"])) and vessel.size.high == Fraction(str(result["high"]))
    assert (vessel.width_cm.low, vessel.width_cm.high) == (result["width_cm"]["low"], result["width_cm"]["high"])
    assert vessel.names == ("badi katori",)


def test_a_range_is_stored_as_given_and_kept_with_its_shape(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    body = call(api, "POST", size_path(made), GOOD, token=token)[1]
    assert (body["size"]["low"], body["size"]["high"]) == (150, 210)
    item = env[0].get_item(Key={"pk": store.cook_pk(COOK), "sk": store.utensil_sk(made["id"])})["Item"]
    assert item["ar"]["wall"] == "straight" and item["ar"]["depth_cm"]["high"] == "4.2"


@pytest.mark.parametrize("change", [
    {"low": 180, "high": 180},                       # one number
    {"low": 180, "high": 181},                       # a range that is a number in disguise
    {"low": 150, "high": 170},                       # narrower than AR can be
    {"low": 210, "high": 150}, {"low": 0, "high": 100}, {"low": -5, "high": 100},
    {"low": 100, "high": 50000},                     # not a katori
    {"low": "150", "high": 210}, {"low": True, "high": 210}, {"low": None, "high": 210},
])
def test_a_size_that_is_not_a_range_is_refused_and_nothing_is_stored(env, change):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert call(api, "POST", size_path(made), {**GOOD, **change}, token=token)[0] in {400, 422}
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["utensils"][0]["size"]["state"] == "unknown"


@pytest.mark.parametrize("change", [
    {"source": "palm_ratio"}, {"source": "her_words"}, {"measure": "gram"}, {"state": "said_by_cook"},
    {"state": "nonsense"}, {"width_cm": None}, {"width_cm": {"low": 9, "high": 9}}, {"shape": None},
])
def test_only_the_capture_may_give_an_ar_size(env, change):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert call(api, "POST", size_path(made), {**GOOD, **change}, token=token)[0] in {400, 422}


def test_the_capture_must_be_of_the_kind_she_named(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, "katori")
    assert call(api, "POST", size_path(made), {**GOOD, "utensil": "glass"}, token=token)[0] == 409
    pan = add(api, token, "kadai")
    assert call(api, "POST", size_path(pan), {**GOOD, "utensil": "kadai"}, token=token)[0] == 409


@needs_node
def test_a_capture_without_a_width_is_shape_only_and_never_a_size(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    result = ar_result({"problem": "moved_too_little"}, SHAPE)
    body = call(api, "POST", size_path(made), result, token=token)[1]
    assert body["size"]["state"] == "shape_known_width_unknown" and body["size"]["text"] == "size unknown"
    assert "low" not in body["size"] and body["width_cm"] is None


def test_a_capture_with_no_shape_is_unknown(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    body = call(api, "POST", size_path(made), {"state": "unknown", "utensil": "katori", "problem": "wall_hidden"},
                token=token)[1]
    assert body["size"]["state"] == "unknown"


def test_a_failed_second_try_never_takes_away_a_size_she_has(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    call(api, "POST", size_path(made), GOOD, token=token)
    failed = {"state": "shape_known_width_unknown", "utensil": "katori", "shape": 0.25, "shape_error": 0.02}
    body = call(api, "POST", size_path(made), failed, token=token)[1]
    assert body["size"]["state"] == "approximate" and body["size"]["low"] == 150
    # A better one replaces it
    better = {**GOOD, "low": 160, "high": 200}
    assert call(api, "POST", size_path(made), better, token=token)[1]["size"]["low"] == 160


def test_a_new_capture_clears_what_was_weighed_for_the_old_width_only_in_the_size(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}/weighed",
         {"food": "chawal", "grams": 190, "fill": "level"}, token=token)
    body = call(api, "POST", size_path(made), GOOD, token=token)[1]
    assert len(body["weighed"]) == 1  # her scale is her own word: the capture does not erase it
    assert body["size"]["source"] == "ar_capture"


# ---- weighing ----

def weigh(api, token, utensil, **body):
    body = {"food": "chawal", "grams": 190, "fill": "level", **body}
    return call(api, "POST", f"/cooks/{COOK}/utensils/{utensil['id']}/weighed", body, token=token)


def test_one_level_katori_weighed_is_stored_for_that_food(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, "katori", ["badi katori"])
    status, body = weigh(api, token, made)
    assert status == 200
    assert [(row["grams"], row["fill"]) for row in body["weighed"]] == [(190.0, "level")]
    vessel = read_memory(env[0], COOK).kitchen[0]
    assert vessel.weighed[0].grams == Fraction(190) and vessel.weighed[0].fill is Fill.LEVEL
    assert vessel.size.state is SizeState.UNKNOWN  # her scale is for that food only, not a size


def test_a_weighed_katori_gives_a_range_for_that_food_and_no_other(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    weigh(api, token, made, food="chawal")
    vessel = read_memory(env[0], COOK).kitchen[0]
    link = VesselLink(LinkState.CONFIRMED, vessel)
    rice = link.for_grams(name_key("chawal"))
    assert rice.size.low < Fraction(190) < rice.size.high  # a range around her scale, never one number
    assert link.for_grams(name_key("daal")).size.state is SizeState.UNKNOWN


@pytest.mark.parametrize("change,status", [
    ({"fill": "heaped"}, 400), ({"fill": "unknown"}, 400), ({"fill": None}, 400), ({"fill": "half"}, 400),
    ({"grams": 0}, 400), ({"grams": -3}, 400), ({"grams": 5000}, 400), ({"grams": "190"}, 400),
    ({"grams": True}, 400), ({"food": ""}, 400), ({"food": 7}, 400), ({"food": "a b c d e"}, 400),
])
def test_weighing_needs_level_grams_and_a_food(env, change, status):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert weigh(api, token, made, **change)[0] == status
    assert read_memory(env[0], COOK).kitchen[0].weighed == ()


@pytest.mark.parametrize("kind", ["katori", "chammach", "glass", "cup", "karchi"])
def test_every_measure_can_be_weighed_and_the_grams_hold_for_that_utensil_only(env, kind):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token, kind)
    other = add(api, token, kind)
    assert weigh(api, token, made)[0] == 200
    kitchen = {v.vessel_id: v for v in read_memory(env[0], COOK).kitchen}
    assert kitchen[made["id"]].weighed[0].grams == Fraction(190)
    assert kitchen[other["id"]].weighed == ()
    link = VesselLink(LinkState.CONFIRMED, kitchen[made["id"]])
    assert link.for_grams(name_key("chawal")).size.low < Fraction(190) < link.for_grams(name_key("chawal")).size.high
    assert link.for_grams(name_key("daal")).size.state is SizeState.UNKNOWN


@pytest.mark.parametrize("kind", ["kadai", "plate", "other"])
def test_only_a_measure_is_weighed(env, kind):
    api = make_api(env)
    token = token_for(api)
    assert weigh(api, token, add(api, token, kind))[:2] == (409, {"error": "only_a_measure_is_weighed"})


def test_the_newest_weighing_of_a_food_is_the_one_used_and_the_list_is_capped(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    for grams in range(100, 100 + kitchen_api.MAX_WEIGHED + 5):
        weigh(api, token, made, grams=grams)
    kept = read_memory(env[0], COOK).kitchen[0].weighed
    assert len(kept) == kitchen_api.MAX_WEIGHED and kept[-1].grams == Fraction(100 + kitchen_api.MAX_WEIGHED + 4)


# ---- pictures ----

def photo_flow(api, token, made, s3, body=b"\xff\xd8jpeg"):
    status, link = call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}/photo", token=token)
    assert status == 200
    if body is not None:
        s3.put_object(Bucket=BUCKET, Key=link["key"], Body=body, ContentType="image/jpeg")
    return link, call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}/photo/done", {"key": link["key"]}, token=token)


def test_a_picture_is_on_the_utensil_only_once_it_has_arrived(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    link, (status, body) = photo_flow(api, token, made, env[1], body=None)
    assert (status, body) == (409, {"error": "photo_not_uploaded"})
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["utensils"][0]["photo"] is None
    assert link["key"].startswith("utensils/") and "Signature" in link["upload_url"]
    env[1].put_object(Bucket=BUCKET, Key=link["key"], Body=b"x", ContentType="image/jpeg")
    status, body = call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}/photo/done", {"key": link["key"]}, token=token)
    assert (status, body["photo"]) == (200, link["key"])


def test_a_new_picture_replaces_the_old_one_and_removing_deletes_it(env):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    photo_flow(api, token, made, env[1])
    second, (status, body) = photo_flow(api, token, made, env[1])
    assert status == 200 and body["photo"] == second["key"]
    keys = {row["Key"] for row in env[1].list_objects_v2(Bucket=BUCKET, Prefix="utensils/").get("Contents", [])}
    assert keys == {second["key"]}
    call(api, "DELETE", f"/cooks/{COOK}/utensils/{made['id']}", token=token)
    assert "Contents" not in env[1].list_objects_v2(Bucket=BUCKET, Prefix="utensils/")


def test_a_picture_that_is_too_big_is_refused_and_deleted(env, monkeypatch):
    monkeypatch.setattr(kitchen_api, "MAX_PHOTO_BYTES", 10)
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert photo_flow(api, token, made, env[1], body=b"x" * 11)[1][0] == 413
    assert "Contents" not in env[1].list_objects_v2(Bucket=BUCKET, Prefix="utensils/")


@pytest.mark.parametrize("key", ["raw/x/part-01.webm", "utensils/../raw/x", "utensils/abc.jpg", None, 5])
def test_a_picture_key_must_be_one_this_api_handed_out(env, key):
    api = make_api(env)
    token = token_for(api)
    made = add(api, token)
    assert call(api, "POST", f"/cooks/{COOK}/utensils/{made['id']}/photo/done", {"key": key}, token=token)[0] == 400


# ---- her dictionary ----

def test_her_dictionary_is_saved_listed_and_read_by_the_pipeline(env):
    api = make_api(env)
    token = token_for(api)
    status, body = call(api, "POST", f"/cooks/{COOK}/dictionary", {"word": "Hari  Mirch", "means": "green chilli"}, token=token)
    assert (status, body) == (200, {"word": "Hari Mirch", "means": "green chilli"})
    call(api, "POST", f"/cooks/{COOK}/dictionary", {"word": "हरी मिर्च", "means": "green chilli"}, token=token)
    words = call(api, "GET", f"/cooks/{COOK}/dictionary", token=token)[1]["words"]
    assert {row["word"] for row in words} == {"Hari Mirch", "हरी मिर्च"}  # her spelling is kept
    assert set(read_memory(env[0], COOK).aliases.values()) == {"green chilli"}
    assert call(make_api(env), "GET", f"/cooks/{COOK}/dictionary", token=token)[1]["words"] == words


def test_the_same_word_in_another_spelling_is_one_entry_and_the_last_meaning_wins(env):
    api = make_api(env)
    token = token_for(api)
    call(api, "POST", f"/cooks/{COOK}/dictionary", {"word": "Haldi", "means": "turmeric"}, token=token)
    call(api, "POST", f"/cooks/{COOK}/dictionary", {"word": "haldi", "means": "haldi powder"}, token=token)
    words = call(api, "GET", f"/cooks/{COOK}/dictionary", token=token)[1]["words"]
    assert words == [{"word": "haldi", "means": "haldi powder"}]


def test_forgetting_a_word(env):
    api = make_api(env)
    token = token_for(api)
    call(api, "POST", f"/cooks/{COOK}/dictionary", {"word": "Haldi", "means": "turmeric"}, token=token)
    assert call(api, "POST", f"/cooks/{COOK}/dictionary/forget", {"word": "haldi"}, token=token)[0] == 200
    assert call(api, "GET", f"/cooks/{COOK}/dictionary", token=token)[1]["words"] == []
    assert read_memory(env[0], COOK).aliases == {}


@pytest.mark.parametrize("body", [{}, {"word": "x"}, {"word": "", "means": "y"}, {"word": "x", "means": 5},
                                  {"word": "haldi", "means": "Haldi"}, {"word": "a" * 50, "means": "b"}])
def test_a_bad_dictionary_entry_is_refused(env, body):
    api = make_api(env)
    token = token_for(api)
    assert call(api, "POST", f"/cooks/{COOK}/dictionary", body, token=token)[0] == 400


# ---- links, shown with their state ----

def taps(vessel_id, offered, names, count):
    return {f"r{number}": Learned(utensils=(Confirmation(f"r{number}", names, vessel_id, frozenset(offered)),))
            for number in range(count)}


def teach(env, vessel_id, offered, name, count):
    for number, (recipe, learned) in enumerate(taps(vessel_id, offered, name, count).items()):
        learn(env[0], COOK, recipe, learned, f"2026-12-0{number + 1}T00:00:00")


def test_after_three_confirmations_a_name_links_automatically_and_it_is_still_shown(env):
    api = make_api(env)
    token = token_for(api)
    big, small = add(api, token, "katori", ["badi katori"]), add(api, token, "katori", ["choti katori"])
    teach(env, big["id"], {big["id"], small["id"]}, "dal wali katori", 3)
    links = call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"]
    assert links == [{"name": "dal wali katori", "unit": "katori", "state": "automatic",
                      "utensil": big["id"], "grams_possible": True}]


def test_after_two_confirmations_it_is_not_automatic_yet(env):
    api = make_api(env)
    token = token_for(api)
    big, small = add(api, token, "katori"), add(api, token, "katori")
    teach(env, big["id"], {big["id"], small["id"]}, "dal wali katori", 2)
    link = call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"][0]
    assert link["state"] == "confirmed_earlier"  # shown as earlier, never automatic


def test_a_bare_katori_with_two_katoris_is_asked_not_linked(env):
    api = make_api(env)
    token = token_for(api)
    big, small = add(api, token, "katori"), add(api, token, "katori")
    teach(env, big["id"], {big["id"], small["id"]}, "katori", 2)
    link = call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"][0]
    assert link["state"] == "ask" and link["grams_possible"] is False


def test_a_utensil_added_after_her_taps_makes_the_link_ask_again(env):
    api = make_api(env)
    token = token_for(api)
    big = add(api, token)
    teach(env, big["id"], {big["id"]}, "dal wali katori", 3)
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"][0]["state"] == "automatic"
    add(api, token, "katori")
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"][0]["state"] == "ask"


def test_no_taps_no_links(env):
    api = make_api(env)
    token = token_for(api)
    add(api, token)
    assert call(api, "GET", f"/cooks/{COOK}/utensils", token=token)[1]["links"] == []
