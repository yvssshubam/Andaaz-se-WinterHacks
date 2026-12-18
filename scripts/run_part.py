"""Run one local audio file through the deployed part pipeline and print what came out.

  python scripts/run_part.py [local/preflight.wav] --yes

Steps: create a recipe, ask the API for a presigned upload, PUT the file through that
link, complete the upload, wait for the Step Functions run, then print the segments,
labels and checker report saved under stages/.

COSTS MONEY (a little): Transcribe batch, about $0.006 per audio minute, billed per
second with a 15 second minimum. The cost is printed before anything starts. Bedrock is
not used. Needs your AWS credentials (stack outputs, DynamoDB reads, S3 reads).

The API has no "complete upload" route yet (S09 builds it), so this script completes the
multipart upload itself with your credentials. The browser never will.
Never prints the edit token.
"""

import argparse
import json
import sys
import time
import urllib.request
import wave
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key

TRANSCRIBE_DOLLARS_PER_MINUTE = 0.006
MINIMUM_BILLED_SECONDS = 15
DONE = {"checked", "failed"}


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as handle:
        return handle.getnframes() / handle.getframerate()


def estimated_cost(seconds: float) -> float:
    return max(seconds, MINIMUM_BILLED_SECONDS) / 60 * TRANSCRIBE_DOLLARS_PER_MINUTE


def call_api(api_url: str, path: str, body: dict, token: str | None = None) -> dict:
    headers = {"content-type": "application/json"}
    if token:
        headers["x-edit-token"] = token
    request = urllib.request.Request(
        api_url.rstrip("/") + path, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def put_chunk(url: str, data: bytes) -> str:
    request = urllib.request.Request(url, data=data, method="PUT")
    # A slow uplink (India to Sydney) can take minutes for a few MB
    with urllib.request.urlopen(request, timeout=900) as response:
        return response.headers["ETag"]


def stack_outputs(cloudformation, stack: str) -> dict:
    outputs = cloudformation.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return {item["OutputKey"]: item["OutputValue"] for item in outputs}


def wait_for_part(table, recipe_id: str, part_sk: str, timeout: int) -> dict:
    started, last = time.time(), None
    while time.time() - started < timeout:
        item = table.get_item(
            Key={"pk": f"RECIPE#{recipe_id}", "sk": part_sk}, ConsistentRead=True
        ).get("Item", {})
        status = item.get("status")
        if status != last:
            print(f"  {time.time() - started:5.0f}s  {status}")
            last = status
        if status in DONE:
            return item
        time.sleep(5)
    raise SystemExit(f"timed out after {timeout}s, last status {last}")


def read_stage(s3, bucket: str, key: str):
    return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())


def words_at(segment: dict | None, positions: list[int]) -> str:
    if not segment or not positions:
        return ""
    return " ".join(segment["words"][position - 1]["text"] for position in positions)


def print_labels(segments: dict, checked: dict) -> None:
    by_id = {f"S{row['number']}": row for row in segments["segments"]}
    print(f"\nLABELS that passed the checker ({len(checked['labels'])}), her words read from the positions")
    for label in checked["labels"]:
        segment = by_id.get(label["segment_id"])
        picks = "; ".join(
            f"{words_at(segment, item['prep_words'])} | {words_at(segment, item['ingredient_words'])} | {words_at(segment, item['amount_words'])}"
            for item in label["items"]
        )
        extra = [f"link {label['linked_segment']}" if label["linked_segment"] else "",
                 f"cue {label['cue_sense']}" if label["cue_sense"] != "none" else "",
                 f"vessel {label['vessel']}" if label["vessel"] else "",
                 f"flags {','.join(label['flags'])}" if label["flags"] else "",
                 "UNSURE" if label["unsure"] else ""]
        print(f"  {label['segment_id']:>4}  {label['type']:<18} time={label['time_tag']:<17} event={label['vessel_event']:<8}"
              f" {' '.join(part for part in extra if part)}")
        if picks:
            print(f"        items (prep | ingredient | amount): {picks}")


def print_lines(table, recipe_id: str) -> None:
    rows = table.query(
        KeyConditionExpression=Key("pk").eq(f"RECIPE#{recipe_id}") & Key("sk").begins_with("LINE#"),
        ConsistentRead=True,
    )["Items"]
    print(f"\nRECIPE LINES saved in DynamoDB ({len(rows)})")
    for row in rows:
        amount = row.get("amount") or {}
        low, high = amount.get("low"), amount.get("high")
        value = "no number" if low is None else low + (f" to {high}" if high != low else "")
        print(f"  {row['sk']}  {row['segment_id']:>5}  {row['type']:<18} time={row['time_tag']:<17}"
              f" prep={row.get('prep')!s:<8} ingredient={row.get('ingredient')!s:<14}"
              f" amount_text={row.get('amount_text')!s:<16}"
              f" amount={(amount['status'] + ': ' + value) if amount else '-'}"
              f"{'  flags=' + ','.join(row['flags']) if row.get('flags') else ''}")
        print(f"            her words: {row['her_words']}")


def print_results(s3, table, bucket: str, item: dict, recipe_id: str) -> None:
    segments = read_stage(s3, bucket, item["segments_key"])
    labels = read_stage(s3, bucket, item["labels_key"])
    checked = read_stage(s3, bucket, item["checked_key"])

    print(f"\nSEGMENTS ({item['segment_count']}, from {item['word_count']} words)")
    for row in segments["outline"]:
        print(f"  {row['segment_id']:>4}  {row['start']:7.2f}-{row['end']:7.2f}  {row['text']}")

    print(f"\nRAW LABELLER ANSWER ({labels.get('labeller')}, status {labels.get('labeller_status')}): {len(labels['labels'])} labels")
    print_labels(segments, checked)

    print("\nCHECKER REPORT")
    print(f"  retried the labeller once: {checked['retried']}")
    print(f"  labels that passed:        {len(checked['labels'])}")
    print(f"  lines saved:               {item.get('line_count')}")
    print(f"  not checked (not built):   {', '.join(checked['not_checked']) or 'none'}")
    print(f"  QUESTIONS for the cook:    {len(checked['questions'])}")
    for row in checked["questions"]:
        print(f"    {row['segment_id']}  [{row['rule']}]  {row['message']}")
    print(f"  NOTES:                     {len(checked['notes'])}")
    for row in checked["notes"]:
        print(f"    {row['segment_id']}  [{row['rule']}]  {row['message']}")
    print(f"  WE DIDN'T UNDERSTAND:      {len(checked['not_understood'])} segments")
    for row in checked["not_understood"]:
        print(f"    {row['segment_id']}  {row['start']:.2f}-{row['end']:.2f}  {row['her_words']}  [{', '.join(row['reasons'])}]")
    print_lines(table, recipe_id)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("audio", nargs="?", default="local/preflight.wav", type=Path)
    parser.add_argument("--stack", default="andaaz-se")
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--timeout", type=int, default=900, help="seconds to wait for the run")
    parser.add_argument("--yes", action="store_true", help="skip the cost question")
    args = parser.parse_args()

    seconds = wav_seconds(args.audio)
    print(f"{args.audio}: {seconds:.1f} s of audio ({seconds / 60:.2f} min)")
    print(f"Transcribe estimate: ${estimated_cost(seconds):.4f} (at ${TRANSCRIBE_DOLLARS_PER_MINUTE}/min, to verify for Sydney). Bedrock: not used.")
    if not args.yes and input("Go ahead? [y/N] ").strip().lower() != "y":
        return 1

    session = boto3.Session(region_name=args.region)
    outputs = stack_outputs(session.client("cloudformation"), args.stack)
    bucket, table = outputs["MediaBucketName"], session.resource("dynamodb").Table(outputs["TableName"])
    s3 = session.client("s3")

    recipe = call_api(outputs["ApiUrl"], "/recipes", {})
    recipe_id, token = recipe["recipe_id"], recipe["edit_token"]
    print(f"recipe {recipe_id}")
    part = call_api(outputs["ApiUrl"], f"/recipes/{recipe_id}/parts", {"minutes": seconds / 60, "chunks": 1}, token)
    print(f"part {part['part_number']}, uploading to {part['key']}")
    uploading = time.time()
    try:
        etag = put_chunk(part["upload_urls"][0], args.audio.read_bytes())
        s3.complete_multipart_upload(
            Bucket=bucket, Key=part["key"], UploadId=part["upload_id"],
            MultipartUpload={"Parts": [{"ETag": etag, "PartNumber": 1}]},
        )
    except BaseException:
        s3.abort_multipart_upload(Bucket=bucket, Key=part["key"], UploadId=part["upload_id"])
        print("upload failed; the unfinished multipart upload was aborted")
        raise
    print(f"upload complete in {time.time() - uploading:.0f} s; waiting for the run (S3 -> EventBridge -> Step Functions)")

    started = time.time()
    item = wait_for_part(table, recipe_id, f"PART#{part['part_number']:02d}", args.timeout)
    print(f"run time {time.time() - started:.0f} s; Step Functions execution: {item.get('execution_id')}")
    if item["status"] == "failed":
        print(f"FAILED: {item.get('failure')}\n{item.get('failure_detail', '')[:600]}")
        return 1
    print(f"audio {item['audio_seconds']} s, transcribed {item['transcribe_audio_seconds']} s of audio")
    print_results(s3, table, bucket, item, recipe_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
