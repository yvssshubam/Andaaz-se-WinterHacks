"""The one place that talks to a language model. The provider and the model are settings.

MODEL_PROVIDER  groq (an OpenAI-compatible API). Another provider is one more row in PROVIDERS.
MODEL_NAME      for example openai/gpt-oss-120b or qwen/qwen3.8-27b (labeller, join, second opinion)
VISION_MODEL    the model that looks at frames (must accept images), off unless VISION=model
AGENT_MODEL     the agent's model, separate so that it has its own daily limit
MODEL_KEY_PARAMETER  the SSM parameter that holds the API key. It is read when first needed,
                kept in memory only, and never logged or put in an error message.

Whoever calls this must carry on without it: every way it can fail is a ModelError. The free
tier allows few requests and about 8,000 tokens a minute, shared by the whole organisation, so a
"too many requests" answer is waited for (retry-after), but only until the caller's deadline.
"""

import base64
import json
import logging
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger()

PROVIDERS = {"groq": "https://api.groq.com/openai/v1/chat/completions"}
DEFAULT_PROVIDER = "groq"
# The limits are per model, so the agent does not share the labeller's day of requests. The first is
# a placeholder until model_compare.py picks one.
DEFAULT_MODEL = "qwen/qwen3.8-27b"
DEFAULT_AGENT_MODEL = "openai/gpt-oss-120b"
DEFAULT_TRANSLATOR_MODEL = "openai/gpt-oss-120b"
# The picture model. Groq's vision page (checked 2026-12-20) lists qwen/qwen3.8-27b as the model that
# takes images, at most 3 in one request, as base64 data URIs or links, with JSON mode. It is the
# labeller's placeholder too, so with both on they share one daily limit of 100 requests.
DEFAULT_VISION_MODEL = "qwen/qwen3.8-27b"
MOST_IMAGES_PER_REQUEST = 3
DEFAULT_KEY_PARAMETER = "/andaaz-se/groq-api-key"

REQUEST_TIMEOUT_S = 60
SERVER_ERROR_RETRIES = 2
DEFAULT_WAIT_S = 10  # a "too many requests" answer that does not say how long
# JSON Schema words that strict structured output may refuse. Our own code checks them.
NOT_FOR_THE_PROVIDER = frozenset({"$schema", "pattern", "minItems"})

BACKEND = Path(__file__).parent.parent


class ModelError(RuntimeError):
    """The model gave nothing that can be used. The message never holds the key or her words."""


class ModelUnavailable(ModelError):
    """Over the limit, down, or not set up. Asking again in this run would not help."""


class BadAnswer(ModelError):
    """It answered, but not with the JSON that was asked for. Another question may still work."""


@dataclass(frozen=True)
class Reply:
    status: int
    headers: Mapping[str, str]  # lower-case names
    body: bytes


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


def send_over_https(url: str, headers: dict, body: bytes) -> Reply:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirects)
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT_S) as response:
            return Reply(response.status, _lower(response.headers), response.read())
    except urllib.error.HTTPError as error:
        return Reply(error.code, _lower(error.headers), error.read())


def _lower(headers) -> dict[str, str]:
    return {name.lower(): value for name, value in headers.items()}


def key_from_parameter_store(name: str) -> Callable[[], str]:
    def read() -> str:
        import boto3

        return boto3.client("ssm").get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]

    return read


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class Turn:
    """One answer in a run with tools: the calls it wants, or plain text."""

    calls: tuple[ToolCall, ...]
    text: str
    tokens_in: int = 0
    tokens_out: int = 0


class ModelClient:
    def __init__(self, read_key: Callable[[], str], model: str = DEFAULT_MODEL,
                 provider: str = DEFAULT_PROVIDER, send=send_over_https,
                 sleep=time.sleep, clock=time.monotonic):
        if provider not in PROVIDERS:
            raise ValueError(f"MODEL_PROVIDER is {provider!r}; it must be one of {', '.join(PROVIDERS)}")
        self.model, self.provider = model, provider
        self._read_key, self._key = read_key, None
        self._send, self._sleep, self._clock = send, sleep, clock

    def deadline(self, seconds: float) -> float:
        """For ask(): all the waiting one run may do, over all its questions."""
        return self._clock() + seconds

    def ask(self, task: str, prompt: str, question: str, schema: dict, max_output_tokens: int,
            deadline: float) -> dict:
        """One question, one JSON object that fits the schema. Raises ModelError.

        The shape of the answer is checked here, because not every model keeps to the schema;
        what it says is checked by the caller."""
        body = json.dumps(
            self._request(task, prompt, question, schema, max_output_tokens), ensure_ascii=False
        ).encode("utf-8")
        reply = self._send_until(task, body, deadline)
        return self._read(task, reply, schema)

    def look(self, task: str, prompt: str, question: str, images: list[bytes], schema: dict,
             max_output_tokens: int, deadline: float) -> dict:
        """One question about up to 3 pictures (JPEG bytes), numbered in the order given. The answer
        is JSON; JSON mode is the one Groq offers with pictures, so the shape is checked here against
        the schema. Raises ModelError."""
        if not 1 <= len(images) <= MOST_IMAGES_PER_REQUEST:
            raise ValueError(f"a request holds 1 to {MOST_IMAGES_PER_REQUEST} pictures")
        content: list[dict] = [{"type": "text", "text": question}]
        for number, picture in enumerate(images, start=1):
            content.append({"type": "text", "text": f"Picture {number}:"})
            content.append({"type": "image_url", "image_url": {
                "url": "data:image/jpeg;base64," + base64.b64encode(picture).decode("ascii")}})
        body = json.dumps({
            "model": self.model, "temperature": 0, "max_completion_tokens": max_output_tokens,
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": content}],
            "response_format": {"type": "json_object"}, **_thinking_options(self.model),
        }, ensure_ascii=False).encode("utf-8")
        return self._read(task, self._send_until(task, body, deadline), schema)

    def turn(self, task: str, messages: list[dict], tools: list[dict], max_output_tokens: int,
             deadline: float, before_send: Callable[[], None]) -> Turn:
        """One request of a run with tools (the agent). messages and tools are in the provider's own
        (OpenAI) form. It must call a tool. A server error is not tried again: every request counts
        against the day, and the caller has an answer without the model. before_send is called before
        every request that really goes out, a second try after a wait included, and may stop it by
        raising a ModelError. Raises ModelError."""
        body = json.dumps({
            "model": self.model, "messages": messages, "tools": tools, "tool_choice": "required",
            "temperature": 0, "max_completion_tokens": max_output_tokens,
            **_thinking_options(self.model),
        }, ensure_ascii=False).encode("utf-8")
        data, choice = self._choice(task, self._send_until(task, body, deadline, 0, before_send))
        usage = data.get("usage") or {}
        try:
            message = choice["message"]
            calls = tuple(ToolCall(str(call["id"]), str(call["function"]["name"]),
                                   json.loads(call["function"]["arguments"] or "{}"))
                          for call in message.get("tool_calls") or ())
        except (ValueError, KeyError, TypeError):
            raise BadAnswer("a tool call could not be read") from None
        if not all(isinstance(call.arguments, dict) for call in calls):
            raise BadAnswer("the arguments of a tool call are not an object")
        return Turn(calls, message.get("content") or "", int(usage.get("prompt_tokens") or 0),
                    int(usage.get("completion_tokens") or 0))

    def _request(self, task, prompt, question, schema, max_output_tokens) -> dict:
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": question}],
            "temperature": 0,
            "max_completion_tokens": max_output_tokens,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": task, "strict": True, "schema": _for_the_provider(schema)}},
            **_thinking_options(self.model),
        }

    def _send_until(self, task: str, body: bytes, deadline: float,
                    retries: int = SERVER_ERROR_RETRIES,
                    before_send: Callable[[], None] = lambda: None) -> Reply:
        failures = 0
        while True:
            if self._clock() >= deadline:
                raise ModelUnavailable("no time left to ask the model")
            headers = self._headers()
            before_send()
            try:
                reply = self._send(PROVIDERS[self.provider], headers, body)
            except OSError as error:  # no network, timeout, refused
                reply, wait, reason = None, 2.0 * (failures + 1), type(error).__name__
            else:
                if reply.status == 200:
                    return reply
                if reply.status == 400:
                    raise BadAnswer(f"the model's answer did not fit ({_error_code(reply)})")
                if reply.status != 429 and reply.status < 500:
                    raise ModelUnavailable(f"refused with status {reply.status} ({_error_code(reply)})")
                wait, reason = _wait_seconds(reply, failures), f"status {reply.status}"
            if reply is None or reply.status != 429:
                failures += 1
                if failures > retries:
                    raise ModelUnavailable(f"still failing after {failures} tries ({reason})")
            if self._clock() + wait >= deadline:
                raise ModelUnavailable(f"would have to wait {wait:.0f} s ({reason})")
            log.info("model wait: task=%s model=%s seconds=%.0f reason=%s", task, self.model, wait, reason)
            self._sleep(wait)

    def _headers(self) -> dict:
        if self._key is None:
            try:
                self._key = self._read_key().strip()
            except Exception as error:  # noqa: BLE001 - whatever it is, there is no key
                raise ModelUnavailable(f"no API key ({type(error).__name__})") from None
        return {"authorization": f"Bearer {self._key}", "content-type": "application/json",
                "user-agent": "python-client/1.0"}

    def _choice(self, task: str, reply: Reply) -> tuple[dict, dict]:
        try:
            data = json.loads(reply.body)
            choice = data["choices"][0]
            ended = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise BadAnswer("the reply could not be read") from None
        _log_tokens(task, self.model, data, reply)
        if ended == "length":
            raise BadAnswer("the answer was cut off at the token limit")
        return data, choice

    def _read(self, task: str, reply: Reply, schema: dict) -> dict:
        _, choice = self._choice(task, reply)
        try:
            answer = json.loads(choice["message"]["content"])
        except KeyError:
            raise BadAnswer("the reply could not be read") from None
        except (ValueError, TypeError):
            raise BadAnswer("the answer is not JSON") from None
        problem = shape_problem(answer, schema)
        if problem:
            raise BadAnswer(f"the answer does not fit the schema: {problem}")
        return answer


def for_agent() -> ModelClient:
    """The agent's own model, so it does not share the labeller's limits."""
    return ModelClient(
        key_from_parameter_store(os.environ.get("MODEL_KEY_PARAMETER", DEFAULT_KEY_PARAMETER)),
        model=os.environ.get("AGENT_MODEL", DEFAULT_AGENT_MODEL),
        provider=os.environ.get("MODEL_PROVIDER", DEFAULT_PROVIDER).strip().lower(),
    )


def for_translator() -> ModelClient:
    """Writes the English step sentences (translate.py)."""
    return ModelClient(
        key_from_parameter_store(os.environ.get("MODEL_KEY_PARAMETER", DEFAULT_KEY_PARAMETER)),
        model=os.environ.get("TRANSLATOR_MODEL", DEFAULT_TRANSLATOR_MODEL),
        provider=os.environ.get("MODEL_PROVIDER", DEFAULT_PROVIDER).strip().lower(),
    )


def for_vision() -> ModelClient:
    """Looks at frames (frame_tools.py). Its own setting, so it can be changed alone."""
    return ModelClient(
        key_from_parameter_store(os.environ.get("MODEL_KEY_PARAMETER", DEFAULT_KEY_PARAMETER)),
        model=os.environ.get("VISION_MODEL", DEFAULT_VISION_MODEL),
        provider=os.environ.get("MODEL_PROVIDER", DEFAULT_PROVIDER).strip().lower(),
    )


def from_settings() -> ModelClient:
    return ModelClient(
        key_from_parameter_store(os.environ.get("MODEL_KEY_PARAMETER", DEFAULT_KEY_PARAMETER)),
        model=os.environ.get("MODEL_NAME", DEFAULT_MODEL),
        provider=os.environ.get("MODEL_PROVIDER", DEFAULT_PROVIDER).strip().lower(),
    )


def read_prompt(name: str) -> str:
    return (BACKEND / "prompts" / f"{name}.md").read_text(encoding="utf-8")


def read_schema(name: str) -> dict:
    return json.loads((BACKEND / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def _thinking_options(model: str) -> dict:
    """Thinking is paid for out of the same small token limit, so it is kept short."""
    if "gpt-oss" in model:
        return {"reasoning_effort": "low", "include_reasoning": False}
    if "qwen" in model:
        return {"reasoning_effort": "none"}
    return {}


def _for_the_provider(schema):
    if isinstance(schema, dict):
        return {name: _for_the_provider(value) for name, value in schema.items()
                if name not in NOT_FOR_THE_PROVIDER}
    if isinstance(schema, list):
        return [_for_the_provider(value) for value in schema]
    return schema


def _wait_seconds(reply: Reply, failures: int) -> float:
    try:
        return max(0.0, float(reply.headers["retry-after"]))
    except (KeyError, ValueError):
        return float(DEFAULT_WAIT_S if reply.status == 429 else 2 * (failures + 1))


def _error_code(reply: Reply) -> str:
    """The provider's short code only. Its longer message can quote what was sent."""
    try:
        code = json.loads(reply.body)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return "no code"
    return code if isinstance(code, str) and len(code) <= 60 and code.isascii() else "no code"


def _log_tokens(task: str, model: str, data: dict, reply: Reply) -> None:
    usage = data.get("usage") or {}
    log.info(
        "model call: task=%s model=%s tokens_in=%s tokens_out=%s requests_left_today=%s tokens_left=%s",
        task, model, usage.get("prompt_tokens"), usage.get("completion_tokens"),
        reply.headers.get("x-ratelimit-remaining-requests"),
        reply.headers.get("x-ratelimit-remaining-tokens"),
    )


def shape_problem(value, schema: dict, root: dict | None = None) -> str | None:
    """Checks an answer against the few JSON Schema words our own schemas use. The Lambdas
    carry no validation library, and a test compares this with a real one."""
    root = root or schema
    if "$ref" in schema:
        schema = root["$defs"][schema["$ref"].rsplit("/", 1)[1]]
    kinds = schema.get("type")
    if kinds and not any(_is_a(value, kind) for kind in ([kinds] if isinstance(kinds, str) else kinds)):
        return f"a value is not {kinds}"
    if "enum" in schema and value not in schema["enum"]:
        return "a value is not one of the choices"
    if isinstance(value, dict):
        known = schema.get("properties", {})
        if set(schema.get("required", ())) - set(value) or set(value) - set(known):
            return "an object has missing or extra fields"
        problems = (shape_problem(value[name], known[name], root) for name in value)
    elif isinstance(value, list):
        problems = (shape_problem(item, schema.get("items", {}), root) for item in value)
    else:
        return None
    return next((problem for problem in problems if problem), None)


def _is_a(value, kind: str) -> bool:
    if kind in {"integer", "number"} and isinstance(value, bool):
        return False
    types = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool,
             "number": (int, float), "null": type(None)}
    return isinstance(value, types[kind])
