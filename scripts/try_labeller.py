"""Label a saved recording again, on this computer: free with the rules, or with a model.

  python scripts/try_labeller.py tests/fixtures/garlic_bread                 # rules only, free
  python scripts/try_labeller.py tests/fixtures/garlic_bread --model         # says what it would send
  python scripts/try_labeller.py tests/fixtures/garlic_bread --model --yes   # sends to Groq

It reads part-01.transcribe.json from the folder (a recording's saved stages/<recipe>/ files),
runs today's segmenter, labeller and checker, and writes what came out to labelled.txt in that
folder, in UTF-8 (open it in VS Code: the Windows terminal garbles Hindi). Transcribe is never
called again.

With --model --yes it SENDS her transcribed words (only the lines the rules left unplaced, with
one line of context on each side) to Groq, outside AWS Sydney. Never her audio. A few requests on
the free tier, $0. The key is read from SSM (/andaaz-se/groq-api-key, with your AWS credentials) or
from GROQ_API_KEY if you set it; it is never printed or saved.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from andaaz import labeller_model, labeller_rules
from andaaz.checker import label_and_check
from andaaz.model_client import (
    DEFAULT_KEY_PARAMETER,
    DEFAULT_MODEL,
    ModelClient,
    key_from_parameter_store,
)
from andaaz.segmenter import segment_words
from andaaz.transcript import words_from_transcribe


def words_at(segment, positions) -> str:
    return " ".join(segment.words[p - 1].text for p in positions)


def describe(segments, checked, answer) -> list[str]:
    by_id = {segment.segment_id: segment for segment in segments}
    by_model = set(answer.get("placed_by_model", []))
    out = [f"labeller: {answer['labeller']} ({answer['labeller_status']})",
           (f"placed {len(checked.part.labels)} of {len(segments)} lines"
            f" ({len(by_model)} by the model), {len(checked.not_understood)} not understood"), ""]
    for label in checked.part.labels:
        segment = by_id[label.segment_id]
        who = "MODEL" if label.segment_id in by_model else "rules"
        out.append(f"{label.segment_id:>4} [{who}] {label.type.value:<18} time={label.time_tag.value:<10}"
                   f" pan_event={label.vessel_event.value}")
        out.append(f"       her words: {segment.text}")
        if label.action_words:
            out.append(f"       action:    {words_at(segment, label.action_words)}")
        for item in label.items:
            out.append(f"       item:      {words_at(segment, item.ingredient_words) or '-'}"
                       f" | amount: {words_at(segment, item.amount_words) or '-'}")
        if label.cue_words:
            out.append(f"       cue:       {words_at(segment, label.cue_words)} ({label.cue_sense.value})")
    unplaced = {row["segment_id"]: row for row in answer["unplaced"]}
    out += ["", "WE DIDN'T UNDERSTAND (she would see these, with her clip):"]
    for entry in checked.not_understood:
        short = entry.segment_id.split("S")[-1]
        row = unplaced.get(f"S{short}", {})
        why = row.get("reason", ", ".join(entry.reasons))
        model = f"; model: {row['model']}" if row.get("model") else ""
        out.append(f"  {entry.segment_id:>6} {entry.start:6.2f}s  {entry.her_words}  [{why}{model}]")
    if checked.questions:
        out += ["", "QUESTIONS:"] + [f"  {q.segment_id} [{q.rule}] {q.message}" for q in checked.questions]
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", default="tests/fixtures/garlic_bread", type=Path)
    parser.add_argument("--model", nargs="?", const=DEFAULT_MODEL, default=None,
                        help=f"also ask a model for the lines the rules left (default {DEFAULT_MODEL})")
    parser.add_argument("--yes", action="store_true", help="really send those lines to Groq")
    args = parser.parse_args()

    saved = json.loads((args.folder / "part-01.transcribe.json").read_text(encoding="utf-8"))
    segments = tuple(segment_words(words_from_transcribe(saved)))
    if args.model:
        unplaced = {row["segment_id"] for row in labeller_rules.label_segments(segments)["unplaced"]}
        requests = len(labeller_model.batches(segments, unplaced))
        print(f"{len(unplaced)} of {len(segments)} lines left by the rules; {requests} request(s) to {args.model}")
        if not args.yes:
            print("Nothing sent. Add --yes to send those lines (her words, not audio) to Groq.")
            return 1
        read_key = ((lambda: os.environ["GROQ_API_KEY"]) if os.environ.get("GROQ_API_KEY")
                    else key_from_parameter_store(DEFAULT_KEY_PARAMETER))
        client = ModelClient(read_key, model=args.model)
        answer = labeller_model.label_segments(segments, client)
    else:
        answer = labeller_rules.label_segments(segments)
    checked = label_and_check(segments, lambda _: answer)
    report = args.folder / ("labelled_model.txt" if args.model else "labelled.txt")
    report.write_text("\n".join(describe(segments, checked, answer)) + "\n", encoding="utf-8")
    print(f"placed {len(checked.part.labels)} of {len(segments)} lines. Full result: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
