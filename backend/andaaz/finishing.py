"""Starts the finish run exactly once (architecture doc, "End-to-end flow", step 4).

Finish can be tapped before the last part is read, so the run starts at the later of the two.
Everything that could be the later one calls try_start: the Finish route, the end of every part
run, and the routes that discard a part, leave one out or put her tap back. Each saves its own
change first and only then reads the parts here, consistently, so whichever comes last sees both.
The conditional move of META.status from "recording" to "processing" lets only one of them start.
"""

import json
import logging
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz import store

log = logging.getLogger()

# A part or a finish run with no progress for this long has stopped without saying so
STALLED_AFTER = timedelta(minutes=60)


class Outcome(StrEnum):
    STARTED = "started"
    WAITING = "waiting"  # a part is still being read, or failed and not left out
    NOT_ASKED = "not_asked"  # she has not tapped Finish
    ALREADY = "already"  # it is being made, or is made
    LOST = "lost"  # another caller was first, or the recipe changed meanwhile


class FinishNotStarted(RuntimeError):
    """Step Functions refused. The recipe is back as it was, so it can be tried again."""


def is_old(moment: str | None, now: datetime) -> bool:
    return bool(moment) and now - datetime.fromisoformat(moment) > STALLED_AFTER


def part_status(part: dict, now: datetime) -> str:
    """The part's status, where one that stopped without a word counts as failed."""
    status = part["status"]
    if status in {"checked", "failed"} or not part.get("upload_complete"):
        return status
    return "failed" if is_old(part.get("progress_at") or part.get("uploaded_at"), now) else status


def recipe_status(meta: dict, now: datetime) -> str:
    """The same for the finish run."""
    if meta["status"] == "processing" and is_old(meta.get("finish_started_at"), now):
        return "finish_failed"
    return meta["status"]


def part_number_of(part: dict) -> int:
    return int(part["sk"].split("#")[1])


def pieces_cover_the_recording(parts: list[dict]) -> bool:
    """A whole upload cut into pieces: are they all there? If writing them down broke half way,
    the end of her recording would be missing and nothing would say so."""
    pieces = [part for part in parts if part.get("piece_of_whole")]
    if not pieces:
        return True
    end = max(float(p["offset_seconds"]) + float(p["audio_seconds"]) for p in pieces)
    return end >= float(pieces[0]["whole_seconds"]) - 1


def read_parts(table, recipe_id: str) -> list[dict]:
    return table.query(
        KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id)) & Key("sk").begins_with("PART#"),
        ConsistentRead=True,
    )["Items"]


def ready_parts(parts: list[dict], now: datetime) -> tuple[list[int], list[int]] | None:
    """(parts to use, parts she went on without), or None while any part is still open."""
    used, missing = [], []
    for part in parts:
        status = part_status(part, now)
        if status == "checked" and part.get("upload_complete"):
            used.append(part_number_of(part))
        elif status == "failed" and part.get("left_out"):
            missing.append(part_number_of(part))
        else:
            return None
    return (used, missing) if used and pieces_cover_the_recording(parts) else None


class FinishStarter:
    def __init__(self, table, stepfunctions, machine_arn: str, now=None):
        self.table, self.stepfunctions, self.machine_arn = table, stepfunctions, machine_arn
        self._now = now or (lambda: datetime.now(UTC))

    def try_start(self, recipe_id: str, again: bool = False) -> Outcome:
        """again: she asked for a run that failed to be tried once more."""
        meta = self.table.get_item(Key=_meta_key(recipe_id), ConsistentRead=True).get("Item")
        now = self._now()
        if not meta or not meta.get("finish_requested"):
            return Outcome.NOT_ASKED
        if recipe_status(meta, now) not in ({"recording", "finish_failed"} if again else {"recording"}):
            return Outcome.ALREADY
        ready = ready_parts(read_parts(self.table, recipe_id), now)
        if ready is None:
            return Outcome.WAITING
        used, missing = ready
        attempt = int(meta.get("finish_attempt", 0)) + 1
        if not self._claim(recipe_id, meta, attempt, missing, now):
            return Outcome.LOST
        try:
            self._start(recipe_id, attempt, used, missing)
        except Exception as error:
            self._put_back(recipe_id, meta["status"], attempt)
            log.error("finish run not started: %s", type(error).__name__)
            raise FinishNotStarted(type(error).__name__) from error
        return Outcome.STARTED

    def _claim(self, recipe_id: str, meta: dict, attempt: int, missing: list[int], now: datetime) -> bool:
        """part_count in the condition: a part added or discarded since the read changes it."""
        before = meta.get("finish_attempt")
        try:
            self.table.update_item(
                Key=_meta_key(recipe_id),
                UpdateExpression="SET #status = :processing, finish_attempt = :attempt, "
                                 "finish_started_at = :now, missing_parts = :missing REMOVE finish_failure",
                ConditionExpression="#status = :was AND finish_requested = :yes AND part_count = :count AND "
                + ("attribute_not_exists(finish_attempt)" if before is None else "finish_attempt = :before"),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":processing": "processing", ":was": meta["status"], ":yes": True,
                    ":attempt": attempt, ":now": now.isoformat(), ":missing": missing,
                    ":count": meta["part_count"], **({} if before is None else {":before": before}),
                },
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def _start(self, recipe_id: str, attempt: int, used: list[int], missing: list[int]) -> None:
        """The name is fixed by recipe and attempt, so Step Functions itself refuses a second one."""
        try:
            self.stepfunctions.start_execution(
                stateMachineArn=self.machine_arn, name=f"{recipe_id}-{attempt}",
                input=json.dumps({"recipe_id": recipe_id, "pk": store.recipe_pk(recipe_id),
                                  "attempt": attempt, "parts": used, "missing_parts": missing}),
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ExecutionAlreadyExists":
                raise

    def _put_back(self, recipe_id: str, status: str, attempt: int) -> None:
        self.table.update_item(
            Key=_meta_key(recipe_id),
            UpdateExpression="SET #status = :was",
            ConditionExpression="#status = :processing AND finish_attempt = :attempt",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":was": status, ":processing": "processing", ":attempt": attempt},
        )


def _meta_key(recipe_id: str) -> dict:
    return {"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}
