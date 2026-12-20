"""One run of the agent.

choose_questions: after the draft is built. Code makes its own choice first. The model may make a
better one, in one ask_cook call, usually in one request. If anything goes wrong (no model, over the
limit, a bad answer, a plan that is refused) the code's choice stands and the recipe goes on.

match_replies: when she typed an answer to "when did it go in?" instead of tapping. The model may say
which choice she means. It is only shown to her as a guess; without a model her words stay as typed.

Strands is imported only when a model is used, so the rules work without it.
"""

import logging
from collections.abc import Callable, Collection
from dataclasses import dataclass

from andaaz import question_plan
from andaaz.agent import brief, tools
from andaaz.agent.budget import MOST_REQUESTS_PER_RUN, RequestBudget, TakeRequest
from andaaz.agent.tools import NotBuiltYet, Toolbox, ToolRefused, TooManyToolCalls
from andaaz.answers import HerAnswer, asked_again
from andaaz.model_client import ModelClient, read_prompt
from andaaz.question_plan import CAN_BE_PREFILLED, QuestionPlan

log = logging.getLogger()

WAIT_SECONDS = 60  # all the waiting for Groq in one run
# What happened, for META and the logs
RULES, OK, NOT_NEEDED, NO_PLAN, UNAVAILABLE = "rules", "ok", "not_needed", "no_plan", "unavailable"


@dataclass(frozen=True)
class Outcome:
    status: str
    requests: int = 0
    plan: QuestionPlan | None = None  # always there after choose_questions


def choose_questions(toolbox: Toolbox, client: ModelClient | None, take_request: TakeRequest) -> Outcome:
    """client: None when the agent runs on the rules alone (the setting AGENT=rules).
    take_request: counts one request on the recipe, or says there is none left."""
    ours = toolbox.code_plan()
    if client is None:
        return Outcome(RULES, plan=ours)
    if question_plan.nothing_to_decide(toolbox.open_questions, toolbox.open_tips, ours):
        return Outcome(NOT_NEEDED, plan=ours)
    status, requests = _ask_model(toolbox, client, take_request, tools.FIRST_RUN, "agent",
                                  lambda: brief.first_run_text(toolbox), lambda: toolbox.plan is not None)
    return Outcome(status, requests, toolbox.plan or ours)


def replies_to_match(toolbox: Toolbox) -> list[HerAnswer]:
    return [given for given in toolbox.now.answers.values()
            if given.typed and given.offered and not given.suggestion and not given.skipped
            and given.kind in CAN_BE_PREFILLED]


def match_replies(toolbox: Toolbox, client: ModelClient | None, take_request: TakeRequest,
                  keys: Collection[str] | None = None) -> Outcome:
    """keys: only these replies. Those another run has asked about already are left out."""
    waiting = [given for given in replies_to_match(toolbox) if keys is None or given.key in keys]
    if client is None or not waiting:
        return Outcome(RULES if client is None else NOT_NEEDED)
    toolbox.replies = tuple(asked_again(given) for given in waiting)
    done: list[bool] = []
    status, requests = _ask_model(
        toolbox, client, take_request, tools.REPLY_RUN, "agent_replies",
        lambda: brief.reply_run_text(toolbox, [given.value for given in waiting]), lambda: bool(done),
        on_accept=lambda name: done.append(True))
    return Outcome(status, requests)


def _ask_model(toolbox: Toolbox, client: ModelClient, take_request: TakeRequest, run: str,
               prompt: str, text: Callable[[], str],
               finished: Callable[[], bool], on_accept: Callable[[str], None] = lambda name: None
               ) -> tuple[str, int]:
    """(status, requests used). Never raises: a recipe does not fail because of the model."""
    budget = RequestBudget(MOST_REQUESTS_PER_RUN[run], take_request)
    try:
        from strands import Agent
        from strands.tools.executors import SequentialToolExecutor

        from andaaz.agent.groq import GroqModel

        logging.getLogger("strands").setLevel(logging.CRITICAL)  # its messages may quote a tool call
        model = GroqModel(client, prompt, client.deadline(WAIT_SECONDS), budget)
        agent = Agent(model=model, system_prompt=read_prompt(prompt), callback_handler=None,
                      retry_strategy=None, tool_executor=SequentialToolExecutor())
        for spec in tools.offered_in(run):
            agent.tool_registry.register_tool(_as_strands_tool(toolbox, spec, agent, on_accept))
        agent(text(), limits={"turns": MOST_REQUESTS_PER_RUN[run]})
        status = OK if finished() else NO_PLAN
    except Exception as error:  # noqa: BLE001 - whatever it is, the code's choice stands
        cause = error.__cause__ or error
        log.warning("agent stopped: run=%s error=%s", run, type(cause).__name__)
        status = OK if finished() else UNAVAILABLE
    log.info("agent run: run=%s status=%s requests=%d tool_calls=%d", run, status, budget.used,
             len(toolbox.calls))
    return status, budget.used


ENDS_THE_RUN = frozenset({"ask_cook", "match_replies"})


def _as_strands_tool(toolbox: Toolbox, spec: dict, agent, on_accept: Callable[[str], None]):
    from strands.tools import PythonAgentTool

    name = spec["name"]

    def use(tool_use, **kwargs) -> dict:
        try:
            content, status = {"json": toolbox.call(name, tool_use["input"])}, "success"
        except TooManyToolCalls as error:
            agent.cancel(after_current_tools=True)  # the code's choice stands
            content, status = {"text": f"Refused: {error}"}, "error"
        except (ToolRefused, NotBuiltYet) as error:
            content, status = {"text": f"Refused: {error}"}, "error"
        if status == "success" and name in ENDS_THE_RUN:
            on_accept(name)
            agent.cancel(after_current_tools=True)  # no request just to say goodbye
        return {"toolUseId": tool_use["toolUseId"], "status": status, "content": [content]}

    return PythonAgentTool(name, {"name": name, "description": spec["description"],
                                  "inputSchema": {"json": spec["parameters"]}}, use)
