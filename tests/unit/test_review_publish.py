"""The review screen's backend: the list of questions, her English for a name, and Publish.
Same mocked AWS and recipe as test_answer_route.py. No model."""

import json

import pytest
from agent_fakes import HING, JEERA, TITLE, TOMATO
from andaaz import kitchen_api, review_store, stages, store
from andaaz.agent.tools import Toolbox
from botocore.exceptions import ClientError
from finish_helpers import BUCKET, RECIPE, TOKEN, make_bucket, make_table, meta_of
from functions.api.app import agent_starter
from moto import mock_aws
from test_answer_route import Review as _Review
from test_answer_route import set_status


class Review(_Review):
    """The same, and the agent starter also takes the job name."""

    def __init__(self, env):
        super().__init__(env)
        self.jobs = []
        self.api.start_agent = lambda recipe_id, job="apply": (self.started.append(recipe_id), self.jobs.append(job))


@pytest.fixture
def env(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        yield make_table(), make_bucket()


def call(review, method, path, token=TOKEN, **body):
    answer = review.api.handle({"requestContext": {"http": {"method": method}}, "rawPath": f"/recipes/{RECIPE}{path}",
                                "headers": {"x-edit-token": token}, "body": json.dumps(body)})
    return answer["statusCode"], json.loads(answer["body"])


def publish_job(review, request_id="p1"):
    return review.runs.run({"job": "publish", "recipe_id": RECIPE}, request_id)


def answer_what_blocks(review):
    review.post(HING, tapped="poori chutki")
    review.post(JEERA, tapped="P1S1")
    review.work()


# The list

def test_the_list_has_every_card_in_order_with_its_words_and_buttons(env):
    review = Review(env)
    status, body = call(review, "GET", "/review")
    assert status == 200
    assert [card["question"]["key"] for card in body["cards"]] == [HING, JEERA, TOMATO]
    first = body["cards"][0]["question"]
    assert first["text"] and first["buttons"] and first["blocking"] and first["state"] == "open"
    assert {"value", "text"} == set(first["buttons"][0])
    assert [question["key"] for question in body["not_confirmed"]] == [TITLE]
    assert body["blocking_open"] >= 1 and body["status"] == "review"


def test_the_list_shows_what_she_answered_and_skipped(env):
    review = Review(env)
    review.post(HING, tapped="poori chutki")
    review.post(TOMATO, skipped=True)
    review.work()
    body = call(review, "GET", "/review")[1]
    settled = {row["key"]: row for row in body["settled"]}
    assert settled[HING]["state"] == "answered" and settled[HING]["answer"]["value"] == "poori chutki"
    on_screen = {card["question"]["key"]: card["question"] for card in body["cards"]}
    # A skip settles nothing: the question is still raised, so it is listed as not confirmed
    skipped = {row["key"]: row for row in body["not_confirmed"]}[TOMATO]
    assert skipped["state"] == "skipped" and skipped["answer"] is None
    assert on_screen[JEERA]["state"] == "open" and HING not in on_screen


def test_the_list_is_only_for_her_and_only_in_review(env):
    review = Review(env)
    assert call(review, "GET", "/review", token="wrong")[0] == 403
    set_status(env[0], "processing")
    assert call(review, "GET", "/review") == (409, {"error": "recipe_not_in_review"})


def test_her_unplaced_lines_come_from_the_saved_draft(env):
    review = Review(env)
    draft = stages.read_json(env[1], BUCKET, store.draft_key(RECIPE))
    draft["not_understood"] = [{"segment_id": "P1S9", "text": "kuch aur"}]
    stages.write_json(env[1], BUCKET, store.draft_key(RECIPE), draft)
    assert call(review, "GET", "/review")[1]["not_understood"] == [{"segment_id": "P1S9", "text": "kuch aur"}]


# A name the table does not know

def test_her_english_for_a_name_goes_to_her_dictionary_and_starts_a_new_build(env):
    review = Review(env)
    status, body = call(review, "POST", "/names", word="hari mirch", means="green chilli")
    assert status == 202 and body["saved"] == {"word": "hari mirch", "means": "green chilli"}
    assert body["version"] == 1 and body["applying"] and review.started == [RECIPE]
    cook = meta_of(env[0])["cook_id"]
    assert kitchen_api.list_dictionary(env[0], cook) == [{"word": "hari mirch", "means": "green chilli"}]
    assert review.work()["status"] == "applied" and meta_of(env[0])["applied_version"] == 1
    assert review_store.read_answers(env[0], RECIPE) == []  # not a question: no answer, no place among the six


@pytest.mark.parametrize("body, code", [({"word": "mirch", "means": "mirch"}, "word_means_itself"),
                                        ({"word": "", "means": "salt"}, "invalid_text"),
                                        ({"word": "x"}, "invalid_text")])
def test_a_name_that_does_not_fit_is_not_saved(env, body, code):
    review = Review(env)
    status, answer = call(review, "POST", "/names", **body)
    assert (status, answer["error"]) == (400, code)
    assert review.started == [] and "answers_version" not in meta_of(env[0])


def test_a_name_needs_the_token_and_review(env):
    review = Review(env)
    assert call(review, "POST", "/names", token="wrong", word="a b", means="c")[0] == 403
    set_status(env[0], "published")
    assert call(review, "POST", "/names", word="a b", means="c")[0] == 409


# Publish

def test_publish_waits_for_every_answer_to_be_in(env):
    review = Review(env)
    review.post(HING, tapped="poori chutki")  # saved, not yet put in
    assert call(review, "POST", "/publish") == (409, {"error": "answers_not_in_yet"})
    assert "publish_requested" not in meta_of(env[0])


def test_publish_is_refused_while_a_question_she_was_asked_is_open(env):
    review = Review(env)
    status, body = call(review, "POST", "/publish")
    assert (status, body) == (202, {"publishing": True}) and review.started == [RECIPE]
    assert publish_job(review) == {"status": "refused", "why": ["a question is still open"]}
    meta = meta_of(env[0])
    assert meta["status"] == "review" and meta["publish_refused"] == ["a question is still open"]
    assert "publish_requested" not in meta and "apply_owner" not in meta
    assert call(review, "GET", "")[1]["publish_refused"] == ["a question is still open"]
    with pytest.raises(ClientError):
        env[1].get_object(Bucket=BUCKET, Key=store.published_key(RECIPE))


def test_a_failed_check_stops_publish_and_nothing_is_saved(env, monkeypatch):
    review = Review(env)
    answer_what_blocks(review)
    monkeypatch.setattr(Toolbox, "run_checker", lambda self: {"passed": False, "failed": ["vessel_rule L0002"],
                                                              "waiting_for_her": []})
    call(review, "POST", "/publish")
    assert publish_job(review)["status"] == "refused"
    assert meta_of(env[0])["publish_refused"] == ["vessel_rule L0002"] and meta_of(env[0])["status"] == "review"
    with pytest.raises(ClientError):
        env[1].get_object(Bucket=BUCKET, Key=store.published_key(RECIPE))


def test_publish_saves_the_recipe_in_her_words_with_what_she_left_unconfirmed(env):
    review = Review(env)
    answer_what_blocks(review)
    assert call(review, "POST", "/publish")[0] == 202
    assert publish_job(review) == {"status": "published"}
    meta = meta_of(env[0])
    assert meta["status"] == "published" and meta["published_key"] == store.published_key(RECIPE)
    assert not {"publish_requested", "apply_owner"} & set(meta)
    recipe = stages.read_json(env[1], BUCKET, store.published_key(RECIPE))
    assert recipe["lines"] and recipe["steps"] and recipe["published_at"]
    assert TITLE in [row["key"] for row in recipe["unconfirmed"]]  # she was never asked: marked, not hidden
    assert HING not in [row["key"] for row in recipe["unconfirmed"]]  # she answered
    assert recipe["version"] == 1 and all(step["text"] and step["text_by"] for step in recipe["steps"])
    assert not {"questions", "tips", "grams"} & set(recipe)  # public: only what the card shows
    sensitive = [line for line in recipe["lines"].values() if line["sensitive"]]
    assert sensitive and all(line["amount"]["grams"] is None or line["sensitive"]["reason"] != "chemistry"
                             for line in sensitive)

def test_a_published_recipe_cannot_be_changed_by_a_late_answer(env):
    review = Review(env)
    answer_what_blocks(review)
    call(review, "POST", "/publish")
    publish_job(review)
    assert review.post(TOMATO, tapped="P1S1")[0] == 409
    assert call(review, "POST", "/names", word="a b", means="c")[0] == 409
    assert call(review, "POST", "/publish") == (200, {"status": "published"})  # asking again is a yes


def test_an_answer_after_the_tap_stops_that_publish(env):
    review = Review(env)
    answer_what_blocks(review)
    call(review, "POST", "/publish")
    review.post(TOMATO, skipped=True)  # arrives before the job starts
    assert publish_job(review) == {"status": "refused", "why": ["answers changed"]}
    assert meta_of(env[0])["status"] == "review"
    review.work()
    assert call(review, "POST", "/publish")[0] == 202 and publish_job(review, "p2") == {"status": "published"}


def test_publish_needs_the_token_and_review(env):
    review = Review(env)
    assert call(review, "POST", "/publish", token="wrong")[0] == 403
    set_status(env[0], "processing")
    assert call(review, "POST", "/publish") == (409, {"error": "recipe_not_in_review"})


def test_a_publish_that_meets_a_run_at_work_is_tried_again_by_lambda(env):
    review = Review(env)
    answer_what_blocks(review)
    call(review, "POST", "/publish")
    assert review_store.claim(env[0], RECIPE, "someone else", review.runs._now())
    with pytest.raises(RuntimeError):
        publish_job(review)
    assert meta_of(env[0])["publish_requested"] == 2


def test_the_agent_is_started_for_publish_with_the_job_name():
    class Client:
        def invoke(self, **arguments):
            self.arguments = arguments
    client = Client()
    agent_starter(client, "the-agent")(RECIPE, "publish")
    assert json.loads(client.arguments["Payload"]) == {"job": "publish", "recipe_id": RECIPE}
