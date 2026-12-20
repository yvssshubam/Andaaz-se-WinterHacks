"""Recipes and fake model turns for the agent tests. Every model answer here is HAND-WRITTEN: none
is real model output, and nothing here says how good a model is. Not a test file."""

import json

from andaaz.agent import run
from andaaz.agent.tools import RecipeNow, Toolbox
from andaaz.model_client import Reply
from andaaz.saved_parts import SavedRecipe
from checker_helpers import labelled_recipe
from model_fakes import client_with

# Two must-ask questions (hing, jeera), an empty title and two possible tips
ONION = ("कढ़ाई में तेल गरम करो", "प्याज डालो", "सुनहरा होने तक भूनो", "एक चुटकी हींग डालो",
         "नमक स्वाद अनुसार डालो", "अरे जीरा डालना भूल गई")
HING, JEERA, TITLE = "sensitive_amount|P1S4|हींग", "forgot_where|P1S6|जीरा", "title_not_clear|recipe|"
# One question more than the target, so there is something to choose. Numbers: hing 1, jeera 2,
# tomato 3, title 4, how long 5, how much salt 6
CHOICE = (*ONION, "टमाटर काट लो")
TOMATO = "prep_never_added|P1S7|टमाटर"
HOW_LONG, HOW_MUCH = "tip_how_long|P1S3|", "tip_how_much|P1S5|नमक"


def toolbox(*sentences, **fields):
    return Toolbox(RecipeNow(SavedRecipe(parts=labelled_recipe(*(sentences or ONION))), "r1", **fields))


def tool_call(name, arguments, text=None):
    """One answer in Groq's own form, with one tool call."""
    sent = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    message = {"content": text, "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": name, "arguments": sent}}]}
    return as_reply(message, "tool_calls")


def plain_text(text):
    return as_reply({"content": text}, "stop")


def as_reply(message, finish_reason):
    body = {"choices": [{"message": message, "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 2400, "completion_tokens": 200}}
    return Reply(200, {}, json.dumps(body).encode())


def asks(*numbers, tips=(), note="because", prefill=None, also=None):
    """The arguments of ask_cook. prefill and also: question number -> value."""
    return {"questions": [{"question": number, "also": (also or {}).get(number, []),
                           "prefill": (prefill or {}).get(number)} for number in numbers],
            "tips": list(tips), "note": note}


def agent_client(*replies):
    return client_with(*replies, model="openai/gpt-oss-120b")


def choose(box, client, take_request=lambda: True):
    return run.choose_questions(box, client, take_request)


def match(box, client, take_request=lambda: True, keys=None):
    return run.match_replies(box, client, take_request, keys)


def keys(plan):
    return [card.question for card in plan.cards]
