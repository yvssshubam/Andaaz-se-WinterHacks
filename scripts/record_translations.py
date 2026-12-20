"""What the real translation model writes for the steps of live run 1, and how much of it passes.

  python scripts/record_translations.py            # only says what it would do
  python scripts/record_translations.py --yes      # makes the calls

SENDS the transcribed words of those steps to Groq, outside AWS, with the facts code read from them.
Never her audio. 3 requests, and up to 3 more for the sentences that fail: never more than 6 in all,
whatever happens. No dollars on the free tier. It leaves time between requests to stay under 8,000
tokens a minute, so it takes 2 to 4 minutes. Nothing is deployed and nothing is saved in AWS.

The API key is read as in record_model_answers.py, and is never printed or saved. What came back is
saved in tests/fixtures/live_run1/model_answers/ (not in git).
"""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "eval"), str(ROOT / "tests" / "unit")]

from andaaz import translate
from andaaz.checker.translation import check_sentence, retry_reason
from andaaz.english import step_facts
from andaaz.model_client import (
    DEFAULT_TRANSLATOR_MODEL,
    ModelClient,
    ModelUnavailable,
    send_over_https,
)

MOST_SENDS = translate.MOST_REQUESTS  # every request that leaves this computer, tries again included
SECONDS_BETWEEN = 35  # two requests of at most 4,000 tokens a minute
WAIT_SECONDS = 420
SAVED_IN = ROOT / "tests" / "fixtures" / "live_run1" / "model_answers"


class CountedSend:
    """Sends slowly, stops for good at MOST_SENDS, and keeps what came back."""

    def __init__(self, send=send_over_https, sleep=time.sleep):
        self._send, self._sleep, self.calls = send, sleep, []

    def __call__(self, url, headers, body):
        if len(self.calls) >= MOST_SENDS:
            raise ModelUnavailable(f"this script stops after {MOST_SENDS} requests")
        if self.calls:
            self._sleep(SECONDS_BETWEEN)
        call = {"asked": json.loads(json.loads(body)["messages"][1]["content"]), "status": None, "answer": None}
        self.calls.append(call)
        reply = self._send(url, headers, body)
        call["status"] = reply.status
        call["answer"] = reply.body.decode("utf-8", "replace")
        print(f"  request {len(self.calls)}: {len(call['asked']['steps'])} steps, status {reply.status}")
        return reply

    def sentences(self) -> dict[int, list[str]]:
        """Step number -> every sentence the model gave for it, oldest first."""
        found: dict[int, list[str]] = {}
        for call in self.calls:
            try:
                answer = json.loads(json.loads(call["answer"])["choices"][0]["message"]["content"])
                for row in answer["steps"]:
                    found.setdefault(row["step"], []).append(row["sentence"])
            except (KeyError, IndexError, TypeError, ValueError):
                continue  # an error reply, or an answer cut off. The status is saved
        return found


def wanted(draft) -> list:
    """The steps a model is asked about. The others stay in her words whatever the model does."""
    facts = [step_facts(draft.view, draft.lines, step, draft.view.settings.aliases) for step in draft.plan.steps]
    return [step for step in facts if step.can_be_reworded]


def record(draft, read_key, send: CountedSend) -> dict:
    client = ModelClient(read_key, model=DEFAULT_TRANSLATOR_MODEL, send=send)
    after, result = translate.translate_draft(draft, client, wait_seconds=WAIT_SECONDS)
    given = send.sentences()
    steps = []
    for facts in wanted(draft):
        row = after.english[facts.step_number]
        steps.append({
            "step": facts.step_number, "her_words": list(facts.her_sentences), "by": row["by"], "shown": row["text"],
            "given": [{"sentence": sentence, "failed": retry_reason(check_sentence(sentence, facts))}
                      for sentence in given.get(facts.step_number, [])]})
    return {"model": client.model, "recorded_at": datetime.now(UTC).isoformat(), "status": result.status,
            "steps_in_recipe": len(draft.plan.steps), "steps": steps, "guesses": result.guesses, "calls": send.calls}


def new_file(folder: Path) -> Path:
    """translations.json, then translations_2.json: an earlier run is never written over."""
    number = 1
    while (path := folder / f"translations{'' if number == 1 else f'_{number}'}.json").exists():
        number += 1
    return path


def print_report(saved: dict) -> None:
    steps = saved["steps"]
    for step in steps:
        print(f"\n{step['step']}. {' / '.join(step['her_words'])}")
        for given in step["given"]:
            print(f"    {'ok  ' if not given['failed'] else 'FAIL'} {given['sentence']}")
            if given["failed"]:
                print(f"         {given['failed']}")
    first = sum(bool(step["given"]) and not step["given"][0]["failed"] for step in steps)
    shown = sum(step["by"] == translate.MODEL for step in steps)
    rules = Counter(part.split(":")[0] for step in steps for given in step["given"] if given["failed"]
                    for part in given["failed"].split("; "))
    print(f"\n{saved['model']}: {saved['status']}, {len(saved['calls'])} requests")
    print(f"passed at once: {first} of {len(steps)}; after one retry: {shown} of {len(steps)} asked, "
          f"{shown} of {saved['steps_in_recipe']} steps of the recipe")
    print("why sentences failed:", dict(rules.most_common()) or "none did")
    print("her names it pointed at in the table:", saved["guesses"] or "none")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="really send the words to Groq")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    from translation_pass_rate import saved_recipes
    draft = saved_recipes().get("live_run1")
    if draft is None:
        print("The files of live run 1 are not on this computer.")
        return 1
    asked = len(wanted(draft))
    first = -(-asked // translate.STEPS_PER_REQUEST)
    print(f"{asked} of {len(draft.plan.steps)} steps, {first} requests to {DEFAULT_TRANSLATOR_MODEL}, "
          f"and at most {MOST_SENDS} with the retries")
    if not args.yes:
        print("Nothing sent. Add --yes to send these words to Groq.")
        return 1
    from record_model_answers import key_reader
    saved = record(draft, key_reader(), CountedSend())
    SAVED_IN.mkdir(parents=True, exist_ok=True)
    new_file(SAVED_IN).write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    print_report(saved)
    return 0


if __name__ == "__main__":
    sys.exit(main())
