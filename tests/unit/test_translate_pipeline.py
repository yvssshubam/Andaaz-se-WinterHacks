"""English in the saved recipe: Build, the translate step, her answers and the typed title, on mocked
AWS. Model answers are hand-written."""

import json

import pytest
from andaaz import store, translate
from andaaz.recipe_items import StaleRun
from finish_helpers import BUCKET, RECIPE, TOKEN, meta_of
from functions.translate.app import Translating
from model_fakes import client_with, refusal, reply
from test_answer_route import JEERA, Review, env  # noqa: F401 - env is the fixture
from test_finish_pipeline import rows, run, start

ONE = ("कढ़ाई में दो चम्मच तेल डालो", "lehsun daalo")
GOOD = "Add 2 spoons oil and the garlic to the kadhai."


def answers(*sentences):
    """The same sentences for whatever steps are asked, in order."""
    def make(request):
        asked = json.loads(request["messages"][1]["content"])["steps"]
        return reply({"steps": [{"step": row["step"], "sentence": text}
                                for row, text in zip(asked, sentences, strict=False)], "guesses": []})
    return make


def english(table):
    return [step["english"] for step in rows(table, "STEP#")]


def translating(env, *replies):  # noqa: F811
    client = client_with(*replies) if replies else None
    return Translating(*env, BUCKET, client), client


EVENT = {"recipe_id": RECIPE, "attempt": 1}


def test_build_saves_english_for_every_step_without_a_model(env):  # noqa: F811
    run(env, start(env, ONE))
    assert [row["by"] for row in english(env[0])] == ["rules"]
    assert english(env[0])[0]["text"] == f'2 spoons oil; garlic. She said: "{ONE[0]} / {ONE[1]}"'
    assert translating(env)[0].run(EVENT) == {"status": "rules"}
    assert "translate_status" not in meta_of(env[0])


def test_a_sentence_that_passed_takes_the_place_of_the_codes(env):  # noqa: F811
    run(env, start(env, ONE))
    step, _ = translating(env, answers(GOOD))
    assert step.run(EVENT) == {"status": "ok", "requests": 1}
    assert [(row["by"], row["text"]) for row in english(env[0])] == [("model", GOOD)]
    assert meta_of(env[0])["translate_status"] == "ok"


def test_a_bad_sentence_never_reaches_the_table(env):  # noqa: F811
    run(env, start(env, ONE))
    step, client = translating(env, answers("Add 2 spoons oil, garlic and salt."))
    assert step.run(EVENT)["status"] == "partly" and len(client.fake_send.requests) == 2
    assert "salt" not in json.dumps([row["text"] for row in english(env[0])])


@pytest.mark.parametrize("broken", [refusal(429, retry_after="900"), OSError("no network"), refusal(401)])
def test_the_recipe_still_comes_out_when_the_model_does_not(env, broken):  # noqa: F811
    run(env, start(env, ONE))
    before = english(env[0])
    assert translating(env, broken)[0].run(EVENT)["status"] == "unavailable"
    assert english(env[0]) == before


def test_building_again_keeps_the_sentences(env):  # noqa: F811
    event = start(env, ONE)
    run(env, event)
    translating(env, answers(GOOD))[0].run(EVENT)
    run(env, event)
    assert english(env[0])[0]["text"] == GOOD


def test_an_old_finish_run_may_not_write(env):  # noqa: F811
    run(env, start(env, ONE))
    with pytest.raises(StaleRun):
        translating(env, answers(GOOD))[0].run({**EVENT, "attempt": 7})


def test_a_late_sentence_never_lands_on_changed_facts(env):  # noqa: F811
    run(env, start(env, ONE))
    table = env[0]
    before = {1: english(table)[0]}
    late = {1: {**before[1], "text": GOOD, "by": "model", "tried": True, "hash": "of-older-facts"}}
    assert translate.save_english(table, RECIPE, before, late) == 0
    assert english(table)[0] == before[1]


def test_an_answer_gives_new_english_at_once_without_the_model(env):  # noqa: F811
    """She says where the jeera goes. The model is down, so the code's English has to carry it."""
    review = Review(env)
    review.post(JEERA, tapped="P1S1")
    review.runs.translator = client_with(refusal(403))
    review.work()
    moved = next(step for step in rows(env[0], "STEP#") if step["moved_here"])
    assert moved["english"]["by"] == "rules" and "cumin" in moved["english"]["text"]
    assert int(meta_of(env[0])["applied_version"]) == 1


def test_only_changed_steps_are_asked_about_after_an_answer(env):  # noqa: F811
    review = Review(env)
    def nothing(request):
        return reply({"steps": [], "guesses": []})
    review.runs.translator = client_with(nothing)
    review.post(JEERA, tapped="P1S1")
    review.work()
    asked_first = {json.dumps(step["her_words"]) for request in review.runs.translator.fake_send.requests
                   for step in json.loads(request["messages"][1]["content"])["steps"]}
    review.runs.translator = client_with(nothing)
    review.post(JEERA, tapped="P1S2")  # she changes her mind
    review.work()
    asked_again = [step for request in review.runs.translator.fake_send.requests[:1]
                   for step in json.loads(request["messages"][1]["content"])["steps"]]
    assert 0 < len(asked_again) < len(rows(env[0], "STEP#")) and asked_first


# Her English title

def post_title(review, title, token=TOKEN):
    result = review.api.handle({
        "requestContext": {"http": {"method": "POST"}}, "rawPath": f"/recipes/{RECIPE}/english-title",
        "headers": {"x-edit-token": token}, "body": json.dumps({"title": title})})
    return result["statusCode"]


def test_an_english_title_is_hers_and_never_replaces_her_words(env):  # noqa: F811
    review = Review(env)
    hers = meta_of(env[0])["title"]
    assert "english_title" not in meta_of(env[0])  # the app never makes one
    assert post_title(review, " Dal with tadka ") == 200
    assert (meta_of(env[0])["title"], meta_of(env[0])["english_title"]) == (hers, "Dal with tadka")
    review.post(JEERA, tapped="P1S1")
    review.work()
    assert meta_of(env[0])["english_title"] == "Dal with tadka"


@pytest.mark.parametrize("title", [None, 5, "x" * 101, "two\nlines"])
def test_a_title_that_cannot_be_shown_is_refused(env, title):  # noqa: F811
    assert post_title(Review(env), title) == 400


def test_a_title_needs_the_edit_token_and_review(env):  # noqa: F811
    review = Review(env)
    assert post_title(review, "Dal", token="wrong") == 403
    env[0].update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": "META"}, UpdateExpression="SET #s = :s",
                       ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": "processing"})
    assert post_title(review, "Dal") == 409
