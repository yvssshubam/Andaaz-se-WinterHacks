"""Compares models on the lines of live run 1 that the rules leave unplaced. Offline.

  .venv/Scripts/python.exe tests/eval/model_compare.py

It replays answers recorded by scripts/record_model_answers.py, through the same client and the same
code checks as the pipeline. Without recordings it says so and names no winner: there are no made-up
answers here. The recordings and the recording itself stay out of git (tests/fixtures/live_run1/).

What counts, in this order: wrong things that got past the code checks, then ingredients placed
right, then talk recognised, then tokens.
"""

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from andaaz import labeller_model
from andaaz.model_client import ModelClient, ModelUnavailable, Reply
from andaaz.segmenter import segment_words
from andaaz.transcript import words_from_transcribe

MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")
FIXTURE = ROOT / "tests" / "fixtures" / "live_run1"
RECORDINGS = FIXTURE / "model_answers"
KEY = ROOT / "tests" / "eval" / "live_run1_key.json"
KEPT_HEADERS = ("retry-after", "x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens")


def recording_path(model: str) -> Path:
    return RECORDINGS / f"{model.replace('/', '_')}.json"


def request_id(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


class RecordedSend:
    """Answers each request with what the model really said to exactly that request."""

    def __init__(self, saved: dict):
        self.answers: dict[str, list[dict]] = {}
        for call in saved["calls"]:
            self.answers.setdefault(call["request"], []).append(call)

    def __call__(self, url: str, headers: dict, body: bytes) -> Reply:
        waiting = self.answers.get(request_id(body))
        if not waiting:
            raise NotRecorded("the prompt, the schema or the lines changed: record again")
        call = waiting.pop(0)
        return Reply(call["status"], call["headers"], call["body"].encode("utf-8"))


class NotRecorded(Exception):
    pass


def live_segments():
    saved = json.loads((FIXTURE / "part-01.transcribe.json").read_text(encoding="utf-8"))
    return segment_words(words_from_transcribe(saved))


@dataclass(frozen=True)
class Score:
    model: str
    adds_right: int
    adds_total: int
    wrong_kept: int  # wrong ingredients or amounts that got past the code checks
    wrong_stopped: int  # wrong ones the code checks refused
    talk_right: int
    talk_total: int
    talk_wrong_kept: int
    placed: int
    asked: int
    unanswered: bool
    calls: int
    tokens_in: int
    tokens_out: int

    @property
    def rank(self) -> tuple:
        return (self.wrong_kept + self.talk_wrong_kept, -self.adds_right, -self.talk_right,
                self.tokens_in + self.tokens_out)

    def report(self) -> str:
        return "\n".join((
            f"{self.model}{'  (NOT COMPLETE: some requests got no usable answer)' if self.unanswered else ''}",
            f"  ingredients placed right      {self.adds_right} of {self.adds_total}",
            f"  wrong, and kept               {self.wrong_kept + self.talk_wrong_kept}",
            f"  wrong, stopped by the checks  {self.wrong_stopped}",
            f"  talk recognised               {self.talk_right} of {self.talk_total}",
            f"  lines placed, lines asked     {self.placed}, {self.asked}",
            f"  calls, tokens in, tokens out  {self.calls}, {self.tokens_in}, {self.tokens_out}",
        ))


def score(model: str, segments, send, key: dict) -> Score:
    suggestions: list[dict] = []
    usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    def watched(url, headers, body):
        reply = send(url, headers, body)
        if reply.status == 200:
            _read_along(reply, suggestions, usage)
        return reply

    client = ModelClient(lambda: "not-needed-offline", model=model, send=watched, sleep=lambda _: None)
    changed = []

    def ask(*args, plain=client.ask):
        try:
            return plain(*args)
        except NotRecorded as error:
            changed.append(error)
            raise ModelUnavailable("not recorded") from error

    client.ask = ask
    answer = labeller_model.label_segments(segments, client)
    if changed:
        raise changed[0]
    kept = {label["segment_id"]: label for label in answer["labels"]
            if label["segment_id"] in set(answer["placed_by_model"])}
    right = wrong_kept = wrong_stopped = talk_wrong = 0
    for segment_id, label in kept.items():
        if label["type"] == "not_about_recipe":
            talk_wrong += segment_id in key["not_talk"]
        elif label["vessel_event"] == "add":
            good, bad = _judge(segment_id, [(item["ingredient_words"], item["amount_words"])
                                            for item in label["items"]], key)
            right, wrong_kept = right + good, wrong_kept + bad
    for line in suggestions:
        if line["line"] not in kept and line["kind"] == "add":
            wrong_stopped += _judge(line["line"], [(item["ingredient"], item["amount"])
                                                   for item in line["items"]], key)[1]
    talk = {name for name, label in kept.items() if label["type"] == "not_about_recipe"}
    return Score(
        model, right, sum(len(items) for items in key["adds"].values()), wrong_kept, wrong_stopped,
        len(talk & set(key["talk"])), len(key["talk"]), talk_wrong, len(kept), len(answer["ask_about"]),
        answer["labeller_status"] != labeller_model.NAME,
        usage["calls"], usage["prompt_tokens"], usage["completion_tokens"])


def _read_along(reply: Reply, suggestions: list[dict], usage: dict) -> None:
    data = json.loads(reply.body)
    usage["calls"] += 1
    for name in ("prompt_tokens", "completion_tokens"):
        usage[name] += (data.get("usage") or {}).get(name, 0)
    try:
        suggestions += [line for line in json.loads(data["choices"][0]["message"]["content"])["lines"]
                        if {"line", "kind", "items"} <= set(line)]
    except (ValueError, KeyError, TypeError):
        pass  # the client reports it


def _judge(segment_id: str, items: list[tuple], key: dict) -> tuple[int, int]:
    """(right, wrong) ingredients of one add. A line the key does not know is not scored."""
    if segment_id in key["never_add"]:
        return 0, max(1, len(items))
    if segment_id not in key["adds"]:
        return 0, 0
    open_ones = [[(list(i), list(a)) for i, a in ways] for ways in key["adds"][segment_id]]
    right = 0
    for ingredient, amount in items:
        found = next((ways for ways in open_ones if (list(ingredient), list(amount)) in ways), None)
        if found:
            open_ones.remove(found)
            right += 1
    return right, len(items) - right


def compare(models=MODELS, folder: Path | None = None) -> str:
    """The report. A winner only when every model has a complete recording."""
    key = json.loads(KEY.read_text(encoding="utf-8"))
    segments, scores, missing = live_segments(), [], []
    for model in models:
        path = recording_path(model) if folder is None else folder / recording_path(model).name
        if not path.is_file():
            missing.append(model)
            continue
        saved = json.loads(path.read_text(encoding="utf-8"))
        try:
            scores.append(score(model, segments, RecordedSend(saved), key))
        except NotRecorded as error:
            missing.append(f"{model} ({error})")
    lines = [result.report() for result in scores]
    lines += [f"{model}: NOT RECORDED YET. Run scripts/record_model_answers.py" for model in missing]
    if missing or any(result.unanswered for result in scores):
        return "\n".join([*lines, "No winner: the comparison is not complete."])
    first, second = sorted(scores, key=lambda result: result.rank)[:2]
    verdict = "No difference on this recording." if first.rank[:3] == second.rank[:3] else \
        f"Better on this recording: {first.model}"
    return "\n".join([*lines, verdict, "One synthetic recording and one answer key: a hint, not a proof."])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if not (FIXTURE / "part-01.transcribe.json").is_file():
        sys.exit("tests/fixtures/live_run1/ is not on this computer (it is kept out of git)")
    if not KEY.is_file():
        sys.exit("tests/eval/live_run1_key.json is not on this computer (it is kept out of git)")
    print(compare())
