"""Record what the two Groq models answer for live run 1, for the offline comparison.

  python scripts/record_model_answers.py            # only says what it would do
  python scripts/record_model_answers.py --yes      # makes the calls

SENDS her transcribed words (the lines the rules left unplaced) to Groq, outside AWS. About 6
requests and 20,000 tokens for each model, out of a free daily limit that may be 100 requests a day.
No dollars on the free tier. It waits for the per-minute limit, so allow about 5 minutes a model.

The API key is read from SSM (/andaaz-se/groq-api-key, with your AWS credentials), or from the
GROQ_API_KEY environment variable if you set it yourself. It is never printed or saved.

Answers are saved in tests/fixtures/live_run1/model_answers/ (not in git). Then compare, offline:
  python tests/eval/model_compare.py
"""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "eval")]

from andaaz import labeller_model, labeller_rules
from andaaz.model_client import (
    DEFAULT_KEY_PARAMETER,
    ModelClient,
    key_from_parameter_store,
    send_over_https,
)
from model_compare import (
    KEPT_HEADERS,
    MODELS,
    RECORDINGS,
    live_segments,
    recording_path,
    request_id,
)


def key_reader():
    if os.environ.get("GROQ_API_KEY"):
        return lambda: os.environ["GROQ_API_KEY"]
    return key_from_parameter_store(DEFAULT_KEY_PARAMETER)


def record(model: str, segments, read_key) -> dict:
    calls = []

    def send(url, headers, body):
        reply = send_over_https(url, headers, body)
        calls.append({"request": request_id(body), "status": reply.status,
                      "headers": {name: reply.headers[name] for name in KEPT_HEADERS if name in reply.headers},
                      "body": reply.body.decode("utf-8", "replace")})
        print(f"  request {len(calls)}: status {reply.status}")
        return reply

    answer = labeller_model.label_segments(segments, ModelClient(read_key, model=model, send=send))
    print(f"  {model}: {answer['labeller_status']}, {len(answer['placed_by_model'])} lines placed")
    return {"model": model, "recorded_at": datetime.now(UTC).isoformat(), "calls": calls}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=MODELS, action="append", help="only this one (default: both)")
    parser.add_argument("--yes", action="store_true", help="really send the lines to Groq")
    args = parser.parse_args()
    segments = live_segments()
    unplaced = {row["segment_id"] for row in labeller_rules.label_segments(segments)["unplaced"]}
    requests = len(labeller_model.batches(segments, unplaced))
    models = args.model or list(MODELS)
    print(f"{len(unplaced)} lines, {requests} requests for each of: {', '.join(models)}")
    if not args.yes:
        print("Nothing sent. Add --yes to send these lines to Groq.")
        return 1
    read_key = key_reader()
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    for model in models:
        saved = record(model, segments, read_key)
        recording_path(model).write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Now run: python tests/eval/model_compare.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
