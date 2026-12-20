"""One run of the agent through Strands, with hand-written answers. No network."""

import json
import logging

import pytest
from agent_fakes import (
    CHOICE,
    HING,
    HOW_LONG,
    HOW_MUCH,
    JEERA,
    ONION,
    TITLE,
    TOMATO,
    agent_client,
    asks,
    choose,
    keys,
    match,
    plain_text,
    tool_call,
    toolbox,
)
from andaaz.agent import brief
from andaaz.agent.groq import provider_messages
from andaaz.agent.tools import RecipeNow, Toolbox
from andaaz.saved_parts import SavedRecipe
from model_fakes import refusal

OURS = [HING, JEERA, TOMATO]


def sent(client):
    return client.fake_send.requests


def test_a_good_plan_takes_one_request():
    box, client = toolbox(*CHOICE), agent_client(tool_call("ask_cook", asks(1, 2, tips=[6], prefill={2: "P1S1"})))
    outcome = choose(box, client)
    assert (outcome.status, outcome.requests) == ("ok", 1) and len(sent(client)) == 1
    assert keys(outcome.plan) == [HING, JEERA] and outcome.plan.tips == (HOW_MUCH,)


def test_the_request_is_in_groqs_form():
    client = agent_client(tool_call("ask_cook", asks(1, 2)))
    choose(toolbox(*CHOICE), client)
    (request,) = sent(client)
    assert request["model"] == "openai/gpt-oss-120b" and request["tool_choice"] == "required"
    assert request["max_completion_tokens"] == 1500 and request["reasoning_effort"] == "low"
    assert [tool["function"]["name"] for tool in request["tools"]] == ["get_segment", "ask_cook"]
    assert [message["role"] for message in request["messages"]] == ["system", "user"]
    assert "response_format" not in request  # Groq refuses it together with tools


def test_it_may_look_at_more_lines_first():
    client = agent_client(tool_call("get_segment", {"lines": ["P1S6"]}), tool_call("ask_cook", asks(1, 2)))
    outcome = choose(toolbox(*CHOICE), client)
    assert (outcome.status, outcome.requests) == ("ok", 2)
    looked = sent(client)[1]["messages"][-1]
    assert looked["role"] == "tool" and looked["tool_call_id"] == "call_1" and ONION[5] in looked["content"]


def test_a_refused_plan_can_be_corrected():
    client = agent_client(tool_call("ask_cook", asks(1, 77)), tool_call("ask_cook", asks(1, 2)))
    outcome = choose(toolbox(*CHOICE), client)
    assert (outcome.status, outcome.requests) == ("ok", 2)
    assert "no question 77" in sent(client)[1]["messages"][-1]["content"]


@pytest.mark.parametrize("replies, status", [
    ([refusal(429, retry_after="5400")], "unavailable"),  # the day is used up
    ([refusal(503)], "unavailable"),
    ([refusal(401, code="invalid_api_key")], "unavailable"),
    ([refusal(400, code="tool_use_failed")], "unavailable"),
    ([OSError("no network")], "unavailable"),
    ([tool_call("ask_cook", "{not json")], "unavailable"),
    ([tool_call("ask_cook", asks(1, 77))], "no_plan"),  # wrong every time
    ([tool_call("publish", {"her_tap": True})], "no_plan"),  # a tool it was never given
    ([tool_call("get_segment", {"lines": ["P1S1"]})], "no_plan"),  # only ever looks
    ([plain_text("I would ask about the hing.")], "no_plan"),
])
def test_whatever_goes_wrong_the_codes_choice_stands(replies, status):
    client = agent_client(*replies)
    outcome = choose(toolbox(*CHOICE), client)
    assert outcome.status == status
    assert keys(outcome.plan) == OURS and outcome.plan.tips == (HOW_LONG, HOW_MUCH)
    assert outcome.plan.chosen_by == "rules"
    assert outcome.requests <= 3 and len(sent(client)) <= 3


def test_a_short_wait_is_waited_for_and_a_long_one_is_not():
    client = agent_client(refusal(429, retry_after="12"), tool_call("ask_cook", asks(1, 2)))
    assert choose(toolbox(*CHOICE), client).status == "ok"
    assert client.fake_clock.slept == [12.0]
    client = agent_client(refusal(429, retry_after="61"), tool_call("ask_cook", asks(1, 2)))
    assert choose(toolbox(*CHOICE), client).status == "unavailable"
    assert client.fake_clock.slept == []


def test_without_a_model_nothing_is_asked_of_one():
    outcome = choose(toolbox(*CHOICE), None)
    assert (outcome.status, outcome.requests) == ("rules", 0) and keys(outcome.plan) == OURS


def test_no_request_when_there_is_nothing_to_choose():
    client = agent_client(tool_call("ask_cook", asks(1)))
    box = toolbox("कढ़ाई में तेल गरम करो", "प्याज डालो")  # only the empty title
    outcome = choose(box, client)
    assert outcome.status == "not_needed" and sent(client) == [] and keys(outcome.plan) == [TITLE]


def test_logs_hold_no_words_of_hers_and_no_key(caplog):
    caplog.set_level(logging.DEBUG)
    choose(toolbox(*CHOICE), agent_client(tool_call("ask_cook", asks(1, 77)), refusal(503)))
    ours = [record.getMessage() for record in caplog.records if record.name == "root"]
    assert any("agent run:" in message for message in ours)
    for record in caplog.records:
        text = record.getMessage()
        assert "gsk_" not in text
        if not record.name.startswith("asyncio"):
            assert not any("\u0900" <= letter <= "\u097F" for letter in text), record.name


def test_strands_messages_become_groqs():
    found = provider_messages([
        {"role": "user", "content": [{"text": "hello"}]},
        {"role": "assistant", "content": [{"toolUse": {"toolUseId": "a", "name": "look", "input": {"n": 1}}}]},
        {"role": "user", "content": [{"toolResult": {"toolUseId": "a", "status": "success",
                                                     "content": [{"json": {"words": "दाल"}}]}}]},
    ], "be careful")
    assert [message["role"] for message in found] == ["system", "user", "assistant", "tool"]
    assert found[2]["content"] is None and found[2]["tool_calls"][0]["function"]["arguments"] == '{"n": 1}'
    assert found[3] == {"role": "tool", "tool_call_id": "a", "content": '{"words": "दाल"}'}


# What the model is told

def test_the_brief_has_everything_in_one_text():
    text = brief.first_run_text(toolbox())
    assert "1 | sensitive_amount | must | P1S4 | हींग | chhoti chutki (a few grains), poori chutki | -" in text
    assert "2 | forgot_where | must | P1S6 | जीरा | P1S1, P1S2, P1S4, P1S5 | -" in text
    assert "4 | tip_how_long | P1S3" in text and f"P1S1: {ONION[0]}" in text


def test_a_long_recipe_still_fits_in_one_request():
    sentences = ["कढ़ाई में तेल गरम करो"]
    for number in range(60):
        sentences += [f"प्याज{number} डालो", f"अरे मसाला{number} डालना भूल गई"]
    text = brief.first_run_text(toolbox(*sentences))
    assert len(text) <= brief.MOST_CHARACTERS
    assert "less important questions are not listed" in text
    assert "\n1 | " in text  # the most important ones are


def test_live_run_1_fits_and_asks_at_most_six():
    pytest.importorskip("test_live_run1", exc_type=ImportError)
    from test_live_run1 import Run
    box = Toolbox(RecipeNow(SavedRecipe(parts=[Run().checked.part])))
    assert len(box.draft.questions) > 6
    plan = choose(box, None).plan
    assert len(plan.cards) == 6 and len(brief.first_run_text(box)) <= brief.MOST_CHARACTERS
    asked = {question.key: question for question in box.draft.questions}
    assert all(asked[card.question].answer_to or asked[card.question].blocking for card in plan.cards)


# A reply she typed

def typed_reply(words="jab tel garam ho jaye"):
    box = toolbox()
    box.call("apply_answer", {"question": JEERA, "tapped": None, "typed": words, "skipped": False})
    return box


def test_a_typed_reply_gets_a_suggestion_that_changes_nothing():
    box = typed_reply()
    client = agent_client(tool_call("match_replies", {"matches": [{"reply": 1, "choice": "P1S1"}]}))
    before = box.draft
    outcome = match(box, client)
    assert (outcome.status, outcome.requests) == ("ok", 1)
    answer = box.now.answers[JEERA]
    assert answer.suggestion == "P1S1" and answer.value == "jab tel garam ho jaye"
    assert box.draft is before and box.now.build().plan == before.plan
    assert "jab tel garam ho jaye" in sent(client)[0]["messages"][-1]["content"]


@pytest.mark.parametrize("matches", [
    [{"reply": 1, "choice": "P1S77"}], [{"reply": 2, "choice": None}],
    [{"reply": 1, "choice": "P1S1"}, {"reply": 1, "choice": "P1S2"}]])
def test_a_wrong_match_is_refused_and_her_words_stay(matches):
    box = typed_reply()
    outcome = match(box, agent_client(tool_call("match_replies", {"matches": matches})))
    assert outcome.status == "no_plan" and outcome.requests <= 2
    assert box.now.answers[JEERA].suggestion is None


def test_null_is_a_good_answer():
    box = typed_reply("pata nahi")
    client = agent_client(tool_call("match_replies", {"matches": [{"reply": 1, "choice": None}]}))
    assert match(box, client).status == "ok"
    assert box.now.answers[JEERA].suggestion is None


def test_taps_amounts_and_no_model_need_no_request():
    box = toolbox()
    box.call("apply_answer", {"question": JEERA, "tapped": "P1S1", "typed": None, "skipped": False})
    client = agent_client(tool_call("match_replies", {"matches": []}))
    assert match(box, client).status == "not_needed" and sent(client) == []
    assert match(typed_reply(), None).status == "rules"


def test_the_fake_answers_are_read_like_real_ones():
    assert json.loads(tool_call("ask_cook", asks(1)).body)["choices"][0]["finish_reason"] == "tool_calls"
