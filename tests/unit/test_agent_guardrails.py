"""Guardrails of the agent (CLAUDE.md section 5, rule 14). Each test breaks one on purpose, with
hand-written model answers, and shows that code holds it. No network, no AWS except moto."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
from agent_fakes import (
    CHOICE,
    HING,
    JEERA,
    agent_client,
    as_reply,
    asks,
    choose,
    keys,
    match,
    tool_call,
    toolbox,
)
from andaaz import draft as draft_module
from andaaz import review_store
from andaaz.agent.budget import MOST_REQUESTS_PER_RECIPE
from andaaz.agent.tools import MOST_TOOL_CALLS, ToolRefused, TooManyToolCalls
from andaaz.checker.provenance import check_provenance
from andaaz.cook_memory import CookMemory
from andaaz.draft import DraftFailedItsCheck
from andaaz.grams import GramRange, GramsEngine, NoGrams
from andaaz.kitchen_set import LinkState
from andaaz.state import work_out
from finish_helpers import RECIPE, make_table, meta_of, put_recipe
from model_fakes import refusal
from moto import mock_aws
from test_kitchen_set import BIG, SMALL

# Nine questions: hing and jeera must be asked, then seven that need not be
LONG = (*CHOICE, "आलू काट लो", "गाजर काट लो", "मटर छील लो", "बैंगन काट लो", "गोभी काट लो")


def many_calls(*calls):
    """One turn with several tool calls. Groq says this model makes one at a time; nothing relies on it."""
    return as_reply({"content": None, "tool_calls": [
        {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
        for n, (name, arguments) in enumerate(calls)]}, "tool_calls")


# At most six questions, and every must-ask question

def test_a_plan_with_seven_questions_is_refused_and_the_codes_choice_stands():
    box = toolbox(*LONG)
    assert len(box.open_questions) > 7
    with pytest.raises(ToolRefused, match="7 questions are too many: at most 6"):
        box.call("ask_cook", asks(*range(1, 8)))
    outcome = choose(toolbox(*LONG), agent_client(tool_call("ask_cook", asks(*range(1, 8)))))
    assert outcome.status == "no_plan" and outcome.plan == box.code_plan()
    box.call("ask_cook", asks(*range(1, 7)))
    assert len(box.plan.cards) == 6


@pytest.mark.parametrize("numbers", [(), (1,), (2,), (3, 4, 5)])
def test_a_plan_without_a_must_ask_question_is_refused_and_the_codes_choice_stands(numbers):
    box = toolbox(*LONG)
    assert box.must_ask == {HING, JEERA}
    with pytest.raises(ToolRefused, match="must be asked are missing"):
        box.call("ask_cook", asks(*numbers))
    outcome = choose(toolbox(*LONG), agent_client(tool_call("ask_cook", asks(*numbers))))
    assert outcome.status == "no_plan" and keys(outcome.plan)[:2] == [HING, JEERA]


def test_a_must_ask_question_may_share_a_card_but_not_vanish():
    box = toolbox("कढ़ाई में तेल गरम करो", "प्याज डालो", "अरे नमक डालना भूल गई", "अरे हल्दी डालना भूल गई")
    salt, other = [q for q in box.open_questions if q.kind == "forgot_where"]
    assert salt.key in box.must_ask
    rest = [q.question_number for q in box.open_questions if q.key in box.must_ask - {salt.key, other.key}]
    box.call("ask_cook", asks(other.question_number, *rest,
                              also={other.question_number: [salt.question_number]}))
    assert salt.key in box.plan.asked


def test_four_tips_are_refused():
    stirred = [line for n in range(5) for line in (f"प्याज{n} डालो", "सुनहरा होने तक भूनो")]
    box = toolbox("कढ़ाई में तेल गरम करो", *stirred, "टमाटर डालो")
    tips = [tip.question_number for tip in box.open_tips]
    must = [q.question_number for q in box.open_questions if q.key in box.must_ask]
    assert len(tips) >= 4
    with pytest.raises(ToolRefused, match="4 tips are too many: at most 3"):
        box.call("ask_cook", asks(*must, tips=tips[:4]))


def test_the_model_cannot_put_a_lesser_question_first():
    box = toolbox(*LONG)
    box.call("ask_cook", asks(5, 2, 1))
    assert keys(box.plan)[:2] == [HING, JEERA]


# At most 20 tool calls in a run

def test_the_21st_tool_call_is_refused_even_for_a_good_plan():
    box = toolbox(*LONG)
    for _ in range(MOST_TOOL_CALLS):
        box.call("get_segment", {"lines": ["P1S1"]})
    with pytest.raises(TooManyToolCalls):
        box.call("ask_cook", asks(1, 2))
    assert box.plan is None and len(box.calls) == 20


def test_refused_calls_count_too():
    box = toolbox(*LONG)
    for _ in range(MOST_TOOL_CALLS):
        with pytest.raises(ToolRefused):
            box.call("get_segment", {"lines": ["P9S9"]})
    with pytest.raises(TooManyToolCalls):
        box.call("get_segment", {"lines": ["P1S1"]})


def test_a_model_that_calls_tools_without_end_is_stopped_within_the_same_turn():
    look = ("get_segment", {"lines": ["P1S1"]})
    client = agent_client(many_calls(*[look] * 25, ("ask_cook", asks(1, 2))))
    box = toolbox(*LONG)
    outcome = choose(box, client)
    assert len(box.calls) == 20 and len(client.fake_send.requests) == 1  # no second request
    assert outcome.status == "no_plan" and outcome.plan == box.code_plan()


# At most 6 model requests for a recipe, counted on the recipe

@pytest.fixture
def table(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        made = make_table()
        put_recipe(made, ["checked"], status="processing", finish_attempt=1)
        yield made


def test_the_seventh_request_of_a_recipe_is_never_sent(table):
    sent = 0
    for _ in range(4):  # each run would like three: a wrong plan every time
        client = agent_client(tool_call("ask_cook", asks(77)))
        choose(toolbox(*LONG), client, review_store.request_counter(table, RECIPE))
        sent += len(client.fake_send.requests)
    assert sent == MOST_REQUESTS_PER_RECIPE == 6 and int(meta_of(table)["agent_requests"]) == 6


def test_the_count_lives_on_the_recipe_not_in_the_process(table):
    for _ in range(6):
        assert review_store.request_counter(table, RECIPE)()  # a new counter each time, as after a restart
    assert not review_store.request_counter(table, RECIPE)()
    client = agent_client(tool_call("ask_cook", asks(1, 2)))
    outcome = choose(toolbox(*LONG), client, review_store.request_counter(table, RECIPE))
    assert (outcome.status, outcome.requests) == ("unavailable", 0) and client.fake_send.requests == []
    assert keys(outcome.plan)[:2] == [HING, JEERA]


def test_a_request_groq_turned_away_counts_as_well(table):
    client = agent_client(refusal(429, retry_after="5"), tool_call("ask_cook", asks(1, 2)))
    outcome = choose(toolbox(*LONG), client, review_store.request_counter(table, RECIPE))
    assert (outcome.status, outcome.requests) == ("ok", 2)
    assert int(meta_of(table)["agent_requests"]) == len(client.fake_send.requests) == 2


def test_no_request_is_counted_or_sent_for_a_recipe_that_is_gone(table):
    assert not review_store.request_counter(table, "c" * 32)()


# Every number traces to a tool result or to her answer

@pytest.mark.parametrize("note", ["She usually adds 2 spoons.", "About two spoons of salt.",
                                  "डेढ़ कटोरी चाहिए", "dhai katori lagta hai", "२ चम्मच", "half of it"])
def test_a_number_in_the_models_note_is_not_kept(note):
    box = toolbox(*LONG)
    box.call("ask_cook", asks(1, 2, note=note))
    assert box.plan.note == "" and keys(box.plan) == [HING, JEERA]  # the choice itself is fine


def test_a_note_without_numbers_is_kept():
    box = toolbox(*LONG)
    box.call("ask_cook", asks(1, 2, note="The forgotten step changes the dish."))
    assert box.plan.note == "The forgotten step changes the dish."


def test_the_model_cannot_suggest_an_amount_for_a_typed_reply():
    box = toolbox(*LONG)
    box.call("apply_answer", {"question": JEERA, "tapped": None, "typed": "tel ke baad", "skipped": False})
    client = agent_client(tool_call("match_replies", {"matches": [{"reply": 1, "choice": "2 chammach"}]}))
    assert match(box, client).status == "no_plan" and box.now.answers[JEERA].suggestion is None


RICE = ("कुकर में दो कटोरी चावल डालो", "एक चम्मच नमक डालो")


def plant(box, **changes):
    """The same draft with something changed that nobody said."""
    return check_provenance(box.draft.view, replace(box.draft, **changes), box.now.answers.values())


def test_an_honest_draft_has_a_source_for_everything():
    assert plant(toolbox(*RICE)) == []


def test_a_number_nobody_said_is_found_wherever_it_sits():
    box = toolbox(*RICE)
    rice, salt = box.draft.lines
    three = replace(rice.amount, low=Fraction(3), high=Fraction(3))
    servings = toolbox("ये चार लोगों के लिए है", *RICE).draft.servings
    planted = [
        {"lines": (replace(rice, amount=three), salt)},
        {"lines": (replace(rice, amount_text="तीन कटोरी"), salt)},
        {"lines": (replace(rice, amount_answer="तीन कटोरी"), salt)},
        {"lines": (replace(rice, amount=None, amount_text=None), salt),
         "grams": {rice.line_number: GramRange(Fraction(300), Fraction(320), "ar_capture")}},
        {"servings": servings},
        {"cooks_tips": {"tip_how_long|P1S1|": "das minute"}},
    ]
    for changes in planted:
        assert [issue.rule for issue in plant(box, **changes)] == ["number_has_no_source"], changes


def test_an_answer_she_never_gave_is_found():
    """As if the model, or a bug, had answered for her."""
    box = toolbox(*CHOICE)
    settings = replace(box.draft.view.settings, sensitive_answers={"हींग": "poori chutki"},
                       her_answers={JEERA: "P1S1"}, amount_answers={"P1S1/1": "do katori"})
    view = type(box.draft.view)(box.draft.view.parts, settings)
    found = check_provenance(view, box.draft, [])
    assert [issue.rule for issue in found] == ["answer_is_hers"] * 3


def test_a_build_with_an_untraced_number_stops_and_cannot_be_published(monkeypatch):
    published = []
    box = toolbox(*RICE)
    box.publisher = published.append
    honest = draft_module.Draft
    monkeypatch.setattr(draft_module, "Draft", lambda **fields: honest(
        **{**fields, "cooks_tips": {"tip_how_long|P1S1|": "das minute"}}))  # a step that goes wrong
    with pytest.raises(DraftFailedItsCheck, match="number_has_no_source"):
        box.now.build()
    result = box.call("publish", {"her_tap": True})
    assert not result["published"] and "number_has_no_source" in result["why"][0] and published == []


# The model cannot publish, answer for her or override the checker

@pytest.mark.parametrize("name, arguments", [
    ("publish", {"her_tap": True}),
    ("apply_answer", {"question": HING, "tapped": "poori chutki", "typed": None, "skipped": False}),
    ("run_checker", {}),
    ("match_replies", {"matches": []}),
])
def test_a_tool_the_model_was_not_given_does_nothing(name, arguments):
    published = []
    box = toolbox(*LONG)
    box.publisher = published.append
    before = box.draft
    outcome = choose(box, agent_client(tool_call(name, arguments)))
    assert outcome.status == "no_plan" and box.calls == []
    assert published == [] and box.now.answers == {} and box.draft is before


def test_publish_refuses_while_any_check_fails(monkeypatch):
    published = []
    box = toolbox(*RICE)
    box.publisher = published.append
    box.draft = replace(box.draft, questions=())  # a forged, clean looking draft does not help

    def fails(*arguments, **more):
        raise DraftFailedItsCheck("P1S1 [amount_from_parser]")
    monkeypatch.setattr("andaaz.agent.tools.build_draft", fails)
    assert box.call("publish", {"her_tap": True}) == {"published": False, "why": ["P1S1 [amount_from_parser]"]}
    assert published == []


# Grams only from links she confirmed

def test_an_assumed_link_gives_no_grams_even_when_it_is_pushed_in():
    box = toolbox("कुकर में दो कटोरी चावल डालो", memory=CookMemory(kitchen=(BIG,)))
    (group,), (line,) = box.draft.utensils, box.draft.lines
    assert group.link.state is LinkState.ASSUMED and box.draft.grams == {}
    engine = GramsEngine(box.draft.view, work_out(box.draft.view), ())
    assert isinstance(engine.for_line(line, group.link.for_grams(engine.food_of(line))), NoGrams)


def test_the_models_guess_at_a_utensil_gives_no_grams_until_she_taps():
    box = toolbox("कुकर में दो कटोरी चावल डालो", "एक कटोरी दाल डालो", "टमाटर काट लो", "आलू काट लो",
                  memory=CookMemory(kitchen=(BIG, SMALL)))
    (which,) = [q for q in box.open_questions if q.kind == "which_utensil"]
    box.call("ask_cook", asks(which.question_number, prefill={which.question_number: "V1"}))
    assert box.plan.cards[0].prefill == "V1" and box.now.build().grams == {}
    box.call("apply_answer", {"question": which.key, "tapped": "V1", "typed": None, "skipped": False})
    assert box.draft.grams
