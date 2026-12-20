"""From her tap to the new recipe: the API route, the agent Lambda and what is saved, on mocked AWS.
Model answers are hand-written."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from agent_fakes import (
    CHOICE,
    HING,
    HOW_LONG,
    JEERA,
    TITLE,
    TOMATO,
    agent_client,
    asks,
    tool_call,
)
from andaaz import cook_memory, review_store, stages, store
from andaaz.agent.tools import Toolbox, ToolRefused
from andaaz.question_plan import Card, QuestionPlan
from botocore.exceptions import ClientError
from finish_helpers import (
    BUCKET,
    NOW,
    RECIPE,
    TOKEN,
    FakeStepFunctions,
    make_api,
    make_bucket,
    make_table,
    meta_of,
)
from functions.agent.app import AgentRuns, model_from_setting
from functions.api.app import agent_starter
from moto import mock_aws
from test_finish_pipeline import everything, rows, run, start


@pytest.fixture
def env(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        yield make_table(), make_bucket()


def set_status(table, status):
    table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": "META"}, UpdateExpression="SET #s = :s",
                      ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": status})


class Review:
    """A recipe in review, with an agent Lambda that is started only when a test says so."""

    def __init__(self, env, *sentences, client=None):
        self.table, self.s3 = env
        run(env, start(env, sentences or CHOICE))
        set_status(self.table, "review")
        self.runs = AgentRuns(self.table, self.s3, BUCKET, client, now=lambda: NOW)
        self.started = []
        self.api = make_api(self.table, self.s3, FakeStepFunctions())
        self.api.start_agent = self.started.append

    def post(self, question, token=TOKEN, **body):
        answer = self.api.handle({
            "requestContext": {"http": {"method": "POST"}}, "rawPath": f"/recipes/{RECIPE}/answers",
            "headers": {"x-edit-token": token}, "body": json.dumps({"question": question, **body})})
        return answer["statusCode"], json.loads(answer["body"])

    def work(self, request_id="r1"):
        return self.runs.run({"job": "apply", "recipe_id": RECIPE}, request_id)

    def plan(self):
        return review_store.read_plan_item(self.table, RECIPE)

    def asked(self):
        return [card.question for card in self.plan().plan.cards]

    def saved(self, key):
        return next(row for row in review_store.read_answers(self.table, RECIPE) if row.answer.key == key)

    def moved(self):
        return [step["moved_here"] for step in rows(self.table, "STEP#") if step["moved_here"]]


# After Finish: the questions are there before any model is asked

def test_build_saves_the_codes_choice(env):
    review = Review(env)
    assert review.asked() == [HING, JEERA, TOMATO] and review.plan().plan.chosen_by == "rules"
    assert review.plan().left_out == (TITLE,)
    assert len(rows(env[0], "TIP#")) == 2


def choosing(env, client):
    table, s3 = env
    event = start(env, CHOICE)
    run(env, event)
    runs = AgentRuns(table, s3, BUCKET, client, now=lambda: NOW)
    return runs.run({"job": "choose", "recipe_id": RECIPE, "attempt": event["attempt"]}, "r1")


def test_a_better_choice_by_the_model_takes_its_place(env):
    result = choosing(env, agent_client(tool_call("ask_cook", asks(1, 2, 4, tips=[5], prefill={2: "P1S1"}))))
    assert (result["status"], result["requests"], result["chosen_by"]) == ("ok", 1, "model")
    saved = review_store.read_plan_item(env[0], RECIPE)
    assert [card.question for card in saved.plan.cards] == [HING, JEERA, TITLE]
    assert saved.plan.cards[1].prefill == "P1S1" and TOMATO in saved.left_out and saved.tips_shown == (HOW_LONG,)
    assert meta_of(env[0])["agent_status"] == "ok" and int(meta_of(env[0])["agent_requests"]) == 1


@pytest.mark.parametrize("client, status", [
    (None, "rules"), (agent_client(OSError("no network")), "unavailable"),
    (agent_client(tool_call("ask_cook", asks(3))), "no_plan")])
def test_without_a_good_answer_the_saved_choice_is_not_touched(env, client, status):
    assert choosing(env, client)["status"] == status
    saved = review_store.read_plan_item(env[0], RECIPE)
    assert [card.question for card in saved.plan.cards] == [HING, JEERA, TOMATO]
    assert saved.plan.chosen_by == "rules"


def test_an_old_finish_run_cannot_change_the_questions(env):
    with pytest.raises(Exception, match="not being made"):
        table, s3 = env
        run(env, start(env, CHOICE))
        AgentRuns(table, s3, BUCKET, agent_client(tool_call("ask_cook", asks(1, 2))), now=lambda: NOW).run(
            {"job": "choose", "recipe_id": RECIPE, "attempt": 7}, "r1")


def test_the_agent_is_off_unless_it_is_switched_on(monkeypatch):
    monkeypatch.delenv("AGENT", raising=False)
    assert model_from_setting() is None
    monkeypatch.setenv("AGENT", "rules")
    assert model_from_setting() is None
    monkeypatch.setenv("AGENT", "model")
    assert model_from_setting().model == "openai/gpt-oss-120b"
    monkeypatch.setenv("AGENT", "yes")
    with pytest.raises(ValueError):
        model_from_setting()


# Her answer

def test_a_tap_is_saved_first_and_then_put_into_the_recipe(env):
    review = Review(env)
    status, body = review.post(JEERA, tapped="P1S1")
    assert (status, body) == (202, {"saved": True, "version": 1, "applying": True})
    assert review.started == [RECIPE] and review.moved() == []
    assert review.work()["status"] == "applied"
    assert review.moved() == [["P1S6"]] and review.asked() == [HING, TOMATO]
    meta = meta_of(env[0])
    assert (meta["answers_version"], meta["applied_version"]) == (1, 1) and "apply_owner" not in meta
    draft = stages.read_json(env[1], BUCKET, store.draft_key(RECIPE))
    assert JEERA not in [f"{q['kind']}|{q['segment_id']}|{q['about']}" for q in draft["questions"]]


def test_the_page_can_see_whether_her_answer_is_in(env):
    review = Review(env)
    review.post(JEERA, tapped="P1S1")

    def state():
        answer = review.api.handle({"requestContext": {"http": {"method": "GET"}}, "rawPath": f"/recipes/{RECIPE}",
                                    "headers": {"x-edit-token": TOKEN}})
        body = json.loads(answer["body"])
        return body["answers_saved"], body["answers_applied"]
    assert state() == (1, 0)
    review.work()
    assert state() == (1, 1)


@pytest.mark.parametrize("question, body, expected", [
    (JEERA, {"tapped": "P1S99"}, (400, "answer_does_not_fit")),
    (HING, {"typed": "aadhi chutki"}, (400, "answer_does_not_fit")),  # buttons only
    (JEERA, {"typed": "   "}, (400, "answer_does_not_fit")),
    (JEERA, {}, (400, "invalid_answer")),
    (JEERA, {"tapped": "P1S1", "typed": "tel"}, (400, "invalid_answer")),
    (JEERA, {"tapped": "P1S1", "skipped": True}, (400, "invalid_answer")),
    (JEERA, {"tapped": 1}, (400, "invalid_answer")),
    (None, {"tapped": "P1S1"}, (400, "invalid_answer")),
    ("forgot_where|P1S2|नमक", {"tapped": "P1S1"}, (404, "question_not_found")),
])
def test_an_answer_that_does_not_fit_is_not_saved(env, question, body, expected):
    review = Review(env)
    status, answer = review.post(question, **body)
    assert (status, answer["error"]) == expected
    assert review.started == [] and review_store.read_answers(env[0], RECIPE) == []


def test_only_with_the_edit_token_and_only_in_review(env):
    review = Review(env)
    assert review.post(JEERA, token="wrong", tapped="P1S1")[0] == 403
    set_status(env[0], "processing")
    assert review.post(JEERA, tapped="P1S1") == (409, {"error": "recipe_not_in_review"})
    assert review_store.read_answers(env[0], RECIPE) == []


def test_an_answer_is_kept_when_the_agent_cannot_be_started(env):
    review = Review(env)

    def down(recipe_id):
        raise ClientError({"Error": {"Code": "TooManyRequestsException", "Message": ""}}, "Invoke")
    review.api.start_agent = down
    assert review.post(JEERA, tapped="P1S1")[1] == {"saved": True, "version": 1, "applying": False}
    review.api.start_agent = review.started.append
    review.post(HING, tapped="poori chutki")  # the next one brings both in
    review.work()
    assert review.asked() == [TOMATO] and review.moved() == [["P1S6"]]


def test_one_tap_on_a_shared_card_answers_every_question_on_it(env):
    review = Review(env, "कढ़ाई में तेल गरम करो", "प्याज डालो", "अरे जीरा डालना भूल गई", "अरे राई डालना भूल गई")
    first, second = "forgot_where|P1S3|जीरा", "forgot_where|P1S4|राई"
    table = env[0]
    plan = QuestionPlan((Card(first, (second,)),), chosen_by="model")
    table.put_item(Item=review_store.plan_item(RECIPE, review_store.next_plan(plan, ())))
    assert review.post(first, tapped="P1S1")[0] == 202
    review.work()
    assert review.moved() == [["P1S3", "P1S4"]] and len(review_store.read_answers(table, RECIPE)) == 2


def test_a_question_she_was_not_asked_can_still_be_answered(env):
    review = Review(env)
    assert TITLE not in review.asked()
    assert review.post(TITLE, typed="Nani ki pyaaz")[0] == 202
    review.work()
    assert meta_of(env[0])["title"] == "Nani ki pyaaz" and review.asked() == [HING, JEERA, TOMATO]


def test_a_tip_she_was_not_asked_takes_no_place_among_the_questions(env):
    review = Review(env)
    saved = review.plan()
    env[0].put_item(Item=review_store.plan_item(RECIPE, replace(
        saved, plan=replace(saved.plan, tips=()), tips_shown=(), left_out=(*saved.left_out, HOW_LONG))))
    review.post(HOW_LONG, typed="das minute")
    review.work()
    assert len(review.plan().shown) == 3 and HOW_LONG in review.plan().tips_shown


def test_after_an_answer_nothing_new_appears_that_was_left_out(env):
    """The title was left out. It does not jump onto her screen when a place gets free."""
    review = Review(env)
    for key, tapped in ((HING, "poori chutki"), (JEERA, "P1S1")):
        review.post(key, tapped=tapped)
        review.work()
    assert review.asked() == [TOMATO] and TITLE in review.plan().left_out


def test_no_then_the_amount_stays_one_question(env):
    review = Review(env, "कुकर गरम करो", "35 कटोरी चावल डालो")
    key = review.asked()[0]
    assert key.startswith("misheard_amount")
    review.post(key, tapped="nahi, kuchh aur kaha tha")
    review.work()
    assert review.asked()[0] == key
    review.post(key, skipped=True)
    assert review.saved(key).answer.value == "nahi, kuchh aur kaha tha"  # a skip never takes back a no
    review.post(key, typed="साढ़े तीन कटोरी")
    review.work()
    assert key not in review.asked()
    (rice,) = [row for row in rows(env[0], "LINE#") if row["ingredient"] == "चावल"]
    assert (rice["amount_answer"], rice["amount_text"]) == ("साढ़े तीन कटोरी", "35 कटोरी")


def test_a_tip_is_saved_as_her_tip(env):
    review = Review(env)
    review.post(HOW_LONG, typed="das minute")
    review.work()
    assert stages.read_json(env[1], BUCKET, store.draft_key(RECIPE))["cooks_tips"] == {HOW_LONG: "das minute"}
    assert HOW_LONG not in review.plan().plan.tips


def test_what_she_taught_is_there_for_her_next_recipe(env):
    review = Review(env)
    review.post(HING, tapped="poori chutki")
    review.work()
    learned = cook_memory.read_memory(env[0], "cook-12345678").learned[RECIPE]
    assert [saved.answer for saved in learned.sensitive] == ["poori chutki"]


def test_an_answer_the_checks_refuse_is_marked_and_the_recipe_stays(env, monkeypatch):
    review = Review(env)
    before = rows(env[0], "STEP#")
    keep = Toolbox.keep

    def refuses_jeera(self, given):
        if given.key == JEERA:
            raise ToolRefused("the recipe does not pass its checks with this answer")
        return keep(self, given)
    monkeypatch.setattr(Toolbox, "keep", refuses_jeera)
    review.post(JEERA, tapped="P1S1")
    review.post(HING, tapped="poori chutki")
    review.work()
    assert review.saved(JEERA).refused and not review.saved(HING).refused
    assert rows(env[0], "STEP#") == before and review.asked() == [JEERA, TOMATO]


def test_answers_go_in_after_the_seven_days_of_the_stages_folder(env):
    review = Review(env)
    for item in env[1].list_objects_v2(Bucket=BUCKET, Prefix="stages/")["Contents"]:
        env[1].delete_object(Bucket=BUCKET, Key=item["Key"])
    review.post(JEERA, tapped="P1S1")
    assert review.work()["status"] == "applied" and review.moved() == [["P1S6"]]


# Two answers at once

def test_a_run_leaves_the_recipe_alone_while_another_one_works(env):
    review = Review(env)
    review.post(JEERA, tapped="P1S1")
    assert review_store.claim(env[0], RECIPE, "another", NOW)
    assert review.work()["status"] == "busy" and review.moved() == []
    assert review_store.claim(env[0], RECIPE, "another", NOW)  # tried again by Lambda, with the same id
    later = AgentRuns(*env, BUCKET, now=lambda: NOW + timedelta(seconds=201))
    assert later.apply(RECIPE, "r2")["status"] == "applied"  # the other one died: its lease ran out


def test_an_answer_that_comes_while_a_run_works_is_not_lost(env, monkeypatch):
    review = Review(env)
    review.post(JEERA, tapped="P1S1")
    put_in, rounds = review.runs._put_in, []

    def and_she_taps_again(recipe_id, meta, version):
        result = put_in(recipe_id, meta, version)
        rounds.append(version)
        if len(rounds) == 1:
            review.post(HING, tapped="poori chutki")
            assert review.runs.apply(RECIPE, "r2")["status"] == "busy"
        return result
    monkeypatch.setattr(review.runs, "_put_in", and_she_taps_again)
    assert review.work() == {"status": "applied", "version": 2, "replies": "rules"}
    assert rounds == [1, 2] and review.asked() == [TOMATO]


def test_two_answers_at_the_same_moment_do_not_share_a_version(env):
    review = Review(env)
    old = meta_of(env[0])
    review.post(JEERA, tapped="P1S1")
    with pytest.raises(review_store.NotSaved):
        review_store.save_answers(env[0], RECIPE, old, [])


def test_a_run_that_breaks_lets_go_and_can_be_tried_again(env, monkeypatch):
    review = Review(env)
    review.post(JEERA, tapped="P1S1")
    with monkeypatch.context() as broken:
        broken.setattr(review.runs, "_make_saver", lambda: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            review.work()
    meta = meta_of(env[0])
    assert "apply_owner" not in meta and "applied_version" not in meta
    assert review.work()["status"] == "applied" and review.moved() == [["P1S6"]]


def test_discarding_leaves_nothing_and_waits_for_a_run_at_work(env):
    review = Review(env)
    review.post(JEERA, tapped="P1S1")
    review.work()

    def discard():
        return review.api.handle({"requestContext": {"http": {"method": "DELETE"}},
                                  "rawPath": f"/recipes/{RECIPE}", "headers": {"x-edit-token": TOKEN}})
    assert review_store.claim(env[0], RECIPE, "another", NOW)
    assert discard()["statusCode"] == 409
    review_store.let_go(env[0], RECIPE, "another")
    assert discard()["statusCode"] == 200
    assert everything(env[0]) == {} and "Contents" not in env[1].list_objects_v2(Bucket=BUCKET)
    assert review.work()["status"] == "busy" and everything(env[0]) == {}


# A typed reply and the model

def typed(env, *replies):
    review = Review(env, client=agent_client(*replies))
    review.post(JEERA, typed="jab tel garam ho jaye")
    return review


def test_a_typed_reply_is_saved_first_and_gets_a_suggestion_after(env):
    review = typed(env, tool_call("match_replies", {"matches": [{"reply": 1, "choice": "P1S1"}]}))
    assert review.work()["replies"] == "ok"
    answer = review.saved(JEERA).answer
    assert (answer.value, answer.suggestion) == ("jab tel garam ho jaye", "P1S1")
    assert review.moved() == []  # nothing moves until she taps
    review.work()
    assert len(review.runs.client.fake_send.requests) == 1  # asked about once
    review.post(JEERA, tapped="P1S1")
    review.work()
    assert review.moved() == [["P1S6"]]


def test_a_typed_reply_is_safe_when_the_model_is_not_there(env):
    review = typed(env, OSError("no network"))
    assert review.work()["replies"] == "unavailable"
    assert review.saved(JEERA).answer.suggestion is None and JEERA not in review.asked()
    assert int(meta_of(env[0])["applied_version"]) == 1


def test_taps_and_rules_use_no_request(env):
    review = Review(env, client=agent_client(tool_call("match_replies", {"matches": []})))
    review.post(JEERA, tapped="P1S1")
    assert review.work()["replies"] == "not_needed"
    assert review.runs.client.fake_send.requests == [] and "agent_requests" not in meta_of(env[0])


def test_the_agent_is_started_without_waiting_and_without_her_words():
    class Client:
        def invoke(self, **arguments):
            self.arguments = arguments
    client = Client()
    agent_starter(client, "the-agent")(RECIPE)
    assert client.arguments["InvocationType"] == "Event" and client.arguments["FunctionName"] == "the-agent"
    assert json.loads(client.arguments["Payload"]) == {"job": "apply", "recipe_id": RECIPE}


def test_a_busy_table_is_waited_for_and_a_changed_recipe_is_not():
    class Busy:
        name, tries = "t", 0

        def __init__(self, *answers):
            self.answers, self.meta, self.client = list(answers), self, self

        def transact_write_items(self, TransactItems):
            self.tries += 1
            if self.answers:
                raise ClientError({"Error": {"Code": "TransactionCanceledException", "Message": ""},
                                   "CancellationReasons": [{"Code": self.answers.pop(0)}]}, "TransactWriteItems")
    slept = []
    table = Busy("ThrottlingError", "TransactionConflict")
    assert review_store.save_answers(table, RECIPE, {}, [], slept.append) == 1
    assert slept == [0.5, 1.0] and table.tries == 3
    table = Busy("ConditionalCheckFailed")
    with pytest.raises(review_store.NotSaved):
        review_store.save_answers(table, RECIPE, {}, [], slept.append)
    assert table.tries == 1
