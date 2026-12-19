"""The model client: limits, waiting, bad answers, and the key. No network: every reply is fake."""

import json
import logging
import urllib.request

import pytest
from andaaz import model_client
from andaaz.model_client import BadAnswer, ModelClient, ModelUnavailable, shape_problem
from jsonschema import Draft202012Validator
from model_fakes import KEY, client_with, refusal, reply

SCHEMA = model_client.read_schema("second_opinion")


def ask(client, seconds=100):
    return client.ask("second_opinion", "prompt", "question", SCHEMA, 300, client.deadline(seconds))


def test_one_question_sends_the_schema_a_token_limit_and_the_key_in_the_header():
    client = client_with(reply({"answer": "yes"}))
    assert ask(client) == {"answer": "yes"}
    (request,), ((url, headers),) = client.fake_send.requests, client.fake_send.headers
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert headers["authorization"] == f"Bearer {KEY}" and KEY not in json.dumps(request)
    assert request["max_completion_tokens"] == 300 and request["temperature"] == 0
    wanted = request["response_format"]["json_schema"]
    assert wanted["strict"] is True and wanted["schema"]["required"] == ["answer"]
    assert "$schema" not in wanted["schema"]


@pytest.mark.parametrize("model, options", [
    ("openai/gpt-oss-120b", {"reasoning_effort": "low", "include_reasoning": False}),
    ("qwen/qwen3.8-27b", {"reasoning_effort": "none"}),
])
def test_each_model_gets_its_own_options(model, options):
    client = client_with(reply({"answer": "no"}), model=model)
    ask(client)
    sent = client.fake_send.requests[0]
    assert sent["model"] == model
    assert {name: sent[name] for name in sent if "reason" in name} == options


def test_it_waits_as_long_as_retry_after_says_and_asks_again():
    client = client_with(refusal(429, retry_after="17"), refusal(429, retry_after="3.5"), reply({"answer": "yes"}))
    assert ask(client) == {"answer": "yes"}
    assert client.fake_clock.slept == [17.0, 3.5]


def test_it_does_not_wait_for_the_daily_limit():
    client = client_with(refusal(429, retry_after="5400"))
    with pytest.raises(ModelUnavailable):
        ask(client)
    assert client.fake_clock.slept == [] and len(client.fake_send.requests) == 1


def test_all_the_questions_of_one_run_share_one_deadline():
    client = client_with(refusal(429, retry_after="40"))
    deadline = client.deadline(100)
    with pytest.raises(ModelUnavailable):
        client.ask("t", "p", "q", SCHEMA, 10, deadline)
    assert sum(client.fake_clock.slept) < 100
    asked = len(client.fake_send.requests)
    client.fake_clock.now = 101
    with pytest.raises(ModelUnavailable):
        client.ask("t", "p", "q", SCHEMA, 10, deadline)
    assert len(client.fake_send.requests) == asked


@pytest.mark.parametrize("failure", [refusal(503), OSError("no network"), TimeoutError()])
def test_a_passing_failure_is_tried_twice_more_and_then_given_up(failure):
    client = client_with(failure, failure, reply({"answer": "yes"}))
    assert ask(client) == {"answer": "yes"}
    client = client_with(failure)
    with pytest.raises(ModelUnavailable):
        ask(client)
    assert len(client.fake_send.requests) == 3


@pytest.mark.parametrize("status", [401, 403, 404, 413])
def test_a_refusal_is_not_repeated(status):
    client = client_with(refusal(status, "invalid_api_key"))
    with pytest.raises(ModelUnavailable):
        ask(client)
    assert len(client.fake_send.requests) == 1


@pytest.mark.parametrize("bad", [
    pytest.param(reply("not json"), id="not_json"),
    pytest.param(reply({"answer": "maybe"}), id="not_a_choice"),
    pytest.param(reply({"answer": "yes", "note": "x"}), id="extra_field"),
    pytest.param(reply({}), id="missing_field"),
    pytest.param(reply([]), id="a_list"),
    pytest.param(reply({"answer": "yes"}, finish_reason="length"), id="cut_off"),
    pytest.param(model_client.Reply(200, {}, b"<html>"), id="not_a_reply"),
    pytest.param(refusal(400, "json_validate_failed"), id="refused_by_the_provider"),
])
def test_an_answer_that_does_not_fit_is_never_returned(bad):
    with pytest.raises(BadAnswer):
        ask(client_with(bad))


# ---- the key ----

def test_the_key_and_her_words_are_never_logged_or_put_in_an_error(caplog):
    caplog.set_level(logging.DEBUG)
    errors = []
    for fake in (reply({"answer": "yes"}), refusal(429, retry_after="9999"), refusal(400), refusal(401),
                 OSError("x")):
        try:
            client = client_with(fake)
            client.ask("second_opinion", "the prompt", "मेरे शब्द", SCHEMA, 300, client.deadline(20))
        except model_client.ModelError as error:
            errors.append(repr(error))
    seen = caplog.text + " ".join(errors)
    assert len(errors) == 4
    for secret in (KEY, "मेरे", "the prompt", "secret words"):
        assert secret not in seen


def test_the_tokens_of_every_call_are_logged(caplog):
    caplog.set_level(logging.INFO)
    ask(client_with(reply({"answer": "yes"}, **{"x-ratelimit-remaining-requests": "97"})))
    assert "tokens_in=900 tokens_out=120 requests_left_today=97" in caplog.text


def test_the_key_is_read_once_and_only_when_needed():
    reads = []
    client = ModelClient(lambda: reads.append(1) or KEY, send=lambda *_: reply({"answer": "yes"}))
    assert reads == []
    ask(client), ask(client)
    assert reads == [1]


def test_without_a_key_the_model_is_unavailable_and_nothing_is_sent():
    def no_key():
        raise RuntimeError("AccessDenied for parameter")

    sent = []
    client = ModelClient(no_key, send=lambda *args: sent.append(args))
    with pytest.raises(ModelUnavailable, match="RuntimeError"):
        ask(client)
    assert sent == []


def test_a_redirect_is_not_followed_because_it_would_carry_the_key_away():
    handler = model_client._NoRedirects()
    request = urllib.request.Request("https://api.groq.com/x", headers={"Authorization": "x"})
    assert handler.redirect_request(request, None, 307, "", {}, "https://elsewhere.example/") is None


# ---- settings ----

def test_the_model_and_provider_are_settings(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "qwen/qwen3.8-27b")
    assert model_client.from_settings().model == "qwen/qwen3.8-27b"
    monkeypatch.setenv("MODEL_PROVIDER", "somebody-else")
    with pytest.raises(ValueError, match="MODEL_PROVIDER"):
        model_client.from_settings()


# ---- our own small schema check against a real validator ----

@pytest.mark.parametrize("name, value", [
    ("place_lines", {"lines": []}),
    ("place_lines", {"lines": [{"line": "S1", "kind": "cue", "action": [], "items": [], "cue": [1], "sense": "look"}]}),
    ("place_lines", {"lines": [{"line": "S1", "kind": "cue", "action": ["1"], "items": [], "cue": [1], "sense": "look"}]}),
    ("place_lines", {"lines": [{"line": "S1", "kind": "cue", "action": [True], "items": [], "cue": [1], "sense": "look"}]}),
    ("place_lines", {"lines": [{"line": "S1", "kind": "add", "action": [1], "items": [{"ingredient": [1]}], "cue": [], "sense": "none"}]}),
    ("place_lines", {"lines": [{"line": 1, "kind": "add", "action": [], "items": [], "cue": [], "sense": "none"}]}),
    ("place_lines", {"lines": {}}),
    ("join", {"links": [{"segment_id": "P2S1", "linked_segment": "P1S1", "kind": "cue", "evidence_words": [1]}]}),
    ("join", {"links": [{"segment_id": "P2S1", "linked_segment": None, "kind": "cue", "evidence_words": [1]}]}),
    ("join", {"links": [], "more": 1}),
])
def test_the_shape_check_agrees_with_a_real_validator(name, value):
    schema = model_client.read_schema(name)
    assert (shape_problem(value, schema) is None) == Draft202012Validator(schema).is_valid(value)
