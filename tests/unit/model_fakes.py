"""Fake model replies for the unit tests. HAND-WRITTEN: none of them is real model output, and
nothing here says how good a model is. Not a test file."""

import json

from andaaz.model_client import ModelClient, Reply

KEY = "gsk_this-is-a-fake-key"


class Clock:
    """Time that only passes when somebody sleeps."""

    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def reply(answer, status=200, finish_reason="stop", **headers):
    body = {"choices": [{"message": {"content": answer if isinstance(answer, str) else json.dumps(answer)},
                         "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 120}}
    return Reply(status, headers, json.dumps(body).encode())


def refusal(status, code="rate_limit_exceeded", **headers):
    body = {"error": {"message": "secret words from the request", "code": code}}
    return Reply(status, {name.replace("_", "-"): value for name, value in headers.items()},
                 json.dumps(body).encode())


class FakeSend:
    """Gives the prepared replies in order. A function gets the request and makes the reply."""

    def __init__(self, *replies):
        self.replies, self.requests, self.headers = list(replies), [], []

    def __call__(self, url, headers, body):
        self.requests.append(json.loads(body))
        self.headers.append((url, headers))
        next_one = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(next_one, Exception):
            raise next_one
        return next_one(self.requests[-1]) if callable(next_one) else next_one


def client_with(*replies, model="openai/gpt-oss-120b"):
    clock, send = Clock(), FakeSend(*replies)
    client = ModelClient(lambda: KEY, model=model, send=send, sleep=clock.sleep, clock=clock)
    client.fake_send, client.fake_clock = send, clock
    return client
