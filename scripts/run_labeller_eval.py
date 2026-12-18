"""Score a labeller on tests/eval/labeller_sentences.yaml and run the checker on each answer.

  python scripts/run_labeller_eval.py                      # rule-based labeller, free, no AWS
  python scripts/run_labeller_eval.py --labeller bedrock --yes

Prints label accuracy (right, wrong, abstained) and the invented-value count, which
must be 0. The scoring lives in tests/eval/labeller_eval.py, shared with the unit test.

--labeller bedrock COSTS MONEY (a little): one Converse call per case to Nova Micro
(amazon.nova-micro-v1:0) in Sydney, in-Region, no inference profile. The estimate is
printed first and nothing is sent without --yes. Nova Micro has no structured output,
so the schema is given as the input schema of one tool, and the answer is checked in
code (PROJECT_CONTEXT open issue 5). Written in S05, not yet run: Bedrock is blocked on
this account until AWS verifies it.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "eval")]

from andaaz import labeller_rules
from labeller_eval import load_cases, score

REGION = "ap-southeast-2"
MODEL_ID = "amazon.nova-micro-v1:0"
PROMPT = ROOT / "backend" / "prompts" / "labeller.md"
SCHEMA = ROOT / "backend" / "schemas" / "labels.schema.json"
TOOL_NAME = "record_labels"
MAX_OUTPUT_TOKENS = 2000
# UNVERIFIED (open issue in PROJECT_CONTEXT): US East list prices, dollars per million tokens
INPUT_DOLLARS_PER_MILLION = 0.035
OUTPUT_DOLLARS_PER_MILLION = 0.14
CHARACTERS_PER_TOKEN = 2.5  # rough, for Devanagari-heavy text


def segments_text(segments) -> str:
    """The format the prompt describes: "S3 | 1:कुकर 2:में 3:2"."""
    return "\n".join(
        f"{segment.segment_id} | "
        + " ".join(f"{n}:{word.text}" for n, word in enumerate(segment.words, start=1))
        for segment in segments
    )


def estimated_dollars(case_count: int) -> float:
    prompt_tokens = len(PROMPT.read_text(encoding="utf-8")) / CHARACTERS_PER_TOKEN
    schema_tokens = len(SCHEMA.read_text(encoding="utf-8")) / CHARACTERS_PER_TOKEN
    per_call_in = prompt_tokens + schema_tokens + 200
    return case_count * (
        per_call_in * INPUT_DOLLARS_PER_MILLION + MAX_OUTPUT_TOKENS * OUTPUT_DOLLARS_PER_MILLION
    ) / 1_000_000


def bedrock_labeller():
    import boto3

    client = boto3.client("bedrock-runtime", region_name=REGION)
    system = PROMPT.read_text(encoding="utf-8")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    tool = {"toolSpec": {
        "name": TOOL_NAME,
        "description": "Record exactly one label for every segment.",
        "inputSchema": {"json": schema},
    }}

    def label(segments, error_text=None) -> dict:
        text = segments_text(segments)
        if error_text:
            text += "\n\n" + error_text
        response = client.converse(
            modelId=MODEL_ID,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": text}]}],
            toolConfig={"tools": [tool], "toolChoice": {"any": {}}},
            inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0},
        )
        for block in response["output"]["message"]["content"]:
            if "toolUse" in block and block["toolUse"]["name"] == TOOL_NAME:
                return block["toolUse"]["input"]
        return {"labels": None, "stop_reason": response.get("stopReason")}

    return label


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--labeller", choices=["rules", "bedrock"], default="rules")
    parser.add_argument("--yes", action="store_true", help="allow the Bedrock calls")
    args = parser.parse_args()
    cases = load_cases()
    if args.labeller == "bedrock":
        print(f"{len(cases)} Converse calls to {MODEL_ID} in {REGION}: about "
              f"${estimated_dollars(len(cases)):.4f} (prices unverified)")
        if not args.yes:
            print("Nothing sent. Add --yes to run it.")
            return 1
        labeller = bedrock_labeller()
    else:
        labeller = labeller_rules.label_segments
    summary = score(labeller, cases)
    print(summary.report())
    return 0 if summary.invented_values == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
