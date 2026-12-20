"""Groq behind Strands Agents: a Strands model that sends its requests through model_client.

Strands has an OpenAI provider that could reach the same address. This one is used instead so that
there stays one place that talks to a model: it keeps to the run's deadline, waits only as long as
"retry-after" says, never puts her words or the key in an error, and counts every request.
"""

import json
from collections.abc import AsyncIterator

from strands.models import Model

from andaaz.agent.budget import RequestBudget
from andaaz.model_client import ModelClient

MAX_OUTPUT_TOKENS = 1500


class GroqModel(Model):
    def __init__(self, client: ModelClient, task: str, deadline: float, budget: RequestBudget):
        self.client, self.task, self.deadline = client, task, deadline
        self.budget = budget

    def update_config(self, **model_config) -> None:
        raise NotImplementedError("the agent's model comes from the settings only")

    def get_config(self) -> dict:
        return {"model_id": self.client.model}

    def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError("the agent answers with tool calls only")

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs) -> AsyncIterator[dict]:
        turn = self.client.turn(self.task, provider_messages(messages, system_prompt),
                                provider_tools(tool_specs or []), MAX_OUTPUT_TOKENS, self.deadline,
                                self.budget.take)
        yield {"messageStart": {"role": "assistant"}}
        if turn.text:
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": turn.text}}}
            yield {"contentBlockStop": {}}
        for call in turn.calls:
            yield {"contentBlockStart": {"start": {"toolUse": {"name": call.name, "toolUseId": call.call_id}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {
                "input": json.dumps(call.arguments, ensure_ascii=False)}}}}
            yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use" if turn.calls else "end_turn"}}
        yield {"metadata": {
            "usage": {"inputTokens": turn.tokens_in, "outputTokens": turn.tokens_out,
                      "totalTokens": turn.tokens_in + turn.tokens_out},
            "metrics": {"latencyMs": 0}}}


def provider_tools(tool_specs: list[dict]) -> list[dict]:
    return [{"type": "function", "function": {
        "name": spec["name"], "description": spec["description"],
        "parameters": spec["inputSchema"]["json"]}} for spec in tool_specs]


def provider_messages(messages: list[dict], system_prompt: str | None) -> list[dict]:
    """Strands' messages in the form Groq reads: one message for each tool result."""
    found = [{"role": "system", "content": system_prompt}] if system_prompt else []
    for message in messages:
        text = "\n".join(block["text"] for block in message["content"] if "text" in block)
        calls = [block["toolUse"] for block in message["content"] if "toolUse" in block]
        results = [block["toolResult"] for block in message["content"] if "toolResult" in block]
        for result in results:
            found.append({"role": "tool", "tool_call_id": result["toolUseId"], "content": "\n".join(
                block["text"] if "text" in block else json.dumps(block["json"], ensure_ascii=False)
                for block in result["content"])})
        if calls:
            found.append({"role": "assistant", "content": text or None, "tool_calls": [
                {"id": call["toolUseId"], "type": "function", "function": {
                    "name": call["name"], "arguments": json.dumps(call["input"], ensure_ascii=False)}}
                for call in calls]})
        elif text:
            found.append({"role": message["role"], "content": text})
    return found
