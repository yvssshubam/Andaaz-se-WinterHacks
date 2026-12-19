"""Tries a failed part again, at most twice, from what is already saved.

Nothing is sent again by her, and nothing finished is paid for again: with the audio saved, the
run starts at Transcribe; with the transcript saved too, Transcribe is not called at all.
"""

import json
from datetime import UTC, datetime

from botocore.exceptions import ClientError

from andaaz import store
from andaaz.finishing import part_number_of, pieces_cover_the_recording

MAX_RETRIES = 2
# Trying again cannot help: the recording itself is over the limit
HOPELESS = frozenset({"over_60_minutes"})


class CannotRetry(Exception):
    """The message is the error code for the page."""


def retries_left(part: dict) -> int:
    if part.get("failure_code") in HOPELESS:
        return 0
    return max(0, MAX_RETRIES - int(part.get("retries", 0)))


class PartRetrier:
    def __init__(self, table, stepfunctions, machine_arn: str, now=None):
        self.table, self.stepfunctions, self.machine_arn = table, stepfunctions, machine_arn
        self._now = now or (lambda: datetime.now(UTC))

    def retry(self, recipe_id: str, part: dict, all_parts: list[dict]) -> int:
        """The number of tries left. The caller has checked that the part failed."""
        if not retries_left(part):
            raise CannotRetry("no_retries_left")
        key = {"pk": part["pk"], "sk": part["sk"]}
        count = self._claim(key, part)
        try:
            self.stepfunctions.start_execution(
                stateMachineArn=self.machine_arn,
                # With the time in it: a part discarded and recorded again has the same number
                name=f"{recipe_id}-p{part_number_of(part):02d}-r{count}-{int(self._now().timestamp())}",
                input=json.dumps(run_input(recipe_id, part, all_parts)),
            )
        except Exception:
            self.table.update_item(
                Key=key, UpdateExpression="SET #status = :failed, retries = retries - :one",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":failed": "failed", ":one": 1},
            )
            raise
        return MAX_RETRIES - count

    def _claim(self, key: dict, part: dict) -> int:
        """Two taps at once start one run: the second finds the status already changed."""
        try:
            result = self.table.update_item(
                Key=key,
                UpdateExpression="SET #status = :retrying, retries = if_not_exists(retries, :none) + :one, "
                                 "progress_at = :now REMOVE left_out, failure, failure_detail, failure_code",
                ConditionExpression="#status = :was AND (attribute_not_exists(retries) OR retries < :most)",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":retrying": "retrying", ":none": 0, ":one": 1, ":was": part["status"],
                    ":most": MAX_RETRIES, ":now": self._now().isoformat(),
                },
                ReturnValues="UPDATED_NEW",
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise CannotRetry("part_already_retrying") from error
            raise
        return int(result["Attributes"]["retries"])


def run_input(recipe_id: str, part: dict, all_parts: list[dict]) -> dict:
    """What the part state machine starts from: the saved audio, or else the recording."""
    if not part.get("audio_key") or not pieces_cover_the_recording(all_parts):
        return {"object": {"key": part.get("raw_key") or part["s3_key"]}}
    number = part_number_of(part)
    again = {
        "recipe_id": recipe_id, "part_number": number, "raw_key": part.get("raw_key") or part.get("s3_key"),
        "pk": part["pk"], "sk": store.part_sk(number), "duplicate": False,
        "offset_seconds": float(part.get("offset_seconds", 0)),
        "overlap_before": float(part.get("overlap_before", 0)),
    }
    if part.get("transcribe_key"):
        again["transcribe_key"] = part["transcribe_key"]
    audio = {"audio_key": part["audio_key"], "audio_seconds": float(part["audio_seconds"])}
    return {"retry": True, "audio": {"pieces": [{"part": again, "audio": audio}]}}
