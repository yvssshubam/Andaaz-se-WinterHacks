"""Saves the finished draft as DynamoDB items.

The table has 5 write units a second, and a long recipe needs several hundred. So only what changed
is written, in small batches, and a refusal for going too fast is waited out. If the time of one run
is not enough, the next run finds less left to do. Until everything is in, the recipe stays
"processing", so she never sees half of it.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz import store
from andaaz.contracts import to_plain
from andaaz.draft import Draft, grams_to_plain, servings_to_plain
from andaaz.linestate import for_dynamodb

log = logging.getLogger()

OURS = ("LINE#", "VESSEL#", "PHASE#", "STEP#", "QUESTION#", "TIP#", store.PLAN_SK)
BATCH = 10  # DynamoDB takes 25, but ten already use two seconds of the table's writes
FIRST_WAIT_S, LONGEST_WAIT_S = 0.5, 8.0
TOO_FAST = frozenset({"ProvisionedThroughputExceededException", "ThrottlingException",
                      "RequestLimitExceeded"})


class SaveNotFinished(RuntimeError):
    """The table was too busy for too long. What was saved stays, and a retry goes on from there."""


class StaleRun(RuntimeError):
    """Another attempt, or nobody, is making this recipe now. This run may not write."""


@dataclass(frozen=True)
class _Only:
    """When this run may write: META has this status, and this number in this field."""

    status: str
    field: str
    number: int


def items_of(draft: Draft, recipe_id: str) -> dict[str, dict]:
    """Sort key -> the whole item."""
    rows: dict[str, dict] = {}
    for line in draft.lines:
        grams = draft.grams.get(line.line_number)
        rows[store.line_sk(line.line_number)] = {
            "part_number": line.line_number // 1000, **to_plain(line),
            **({"grams": grams_to_plain(grams)} if grams else {}),
        }
    for vessel in draft.vessels:
        rows[store.vessel_sk(vessel.letter)] = to_plain(vessel)
    for phase in draft.plan.phases:
        rows[store.phase_sk(phase.phase_number)] = to_plain(phase)
    for step in draft.plan.steps:
        rows[store.step_sk(step.step_number)] = {**to_plain(step), "seconds_in_her_recording": {
            cue: draft.durations[cue] for cue in (*step.cue_segments, *step.segment_ids)
            if cue in draft.durations},
            **({"english": draft.english[step.step_number]} if step.step_number in draft.english else {})}
    for question in draft.questions:
        rows[store.question_sk(question.question_number)] = to_plain(question)
    for tip in draft.tips:
        rows[store.tip_sk(tip.question_number)] = to_plain(tip)
    pk = store.recipe_pk(recipe_id)
    return {sk: for_dynamodb({"pk": pk, "sk": sk, **row}) for sk, row in rows.items()}


class RecipeSaver:
    def __init__(self, table, seconds: float, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.table, self._sleep, self._clock = table, sleep, clock
        self._deadline = clock() + seconds

    def save(self, recipe_id: str, attempt: int, draft: Draft, draft_key: str,
             join_model_status: str = "not_asked", plan: dict | None = None) -> dict:
        """From the finish run, while this attempt is the one making the recipe."""
        return self._save(recipe_id, draft, draft_key, _Only("processing", "finish_attempt", attempt),
                          {"join_model_status": join_model_status, "agent_status": "not_asked"}, plan)

    def save_answered(self, recipe_id: str, version: int, draft: Draft, draft_key: str, plan: dict) -> dict:
        """After her answers, up to this version. The caller holds the lease (review_store.claim)."""
        return self._save(recipe_id, draft, draft_key, _Only("review", "answers_version", version),
                          {"applied_version": version}, plan, or_newer=True)

    def _save(self, recipe_id: str, draft: Draft, draft_key: str, only: "_Only", also: dict,
              plan: dict | None, or_newer: bool = False) -> dict:
        """plan: the PLAN item (review_store.plan_item), saved like everything else."""
        wanted = items_of(draft, recipe_id) | ({plan["sk"]: plan} if plan else {})
        saved = self._saved_items(recipe_id)
        puts = [{"PutRequest": {"Item": item}} for sk, item in wanted.items() if saved.get(sk) != item]
        deletes = [{"DeleteRequest": {"Key": {"pk": store.recipe_pk(recipe_id), "sk": sk}}}
                   for sk in saved if sk not in wanted]
        self._write([*deletes, *puts])
        self._save_meta(recipe_id, draft, draft_key, only, also, or_newer)
        log.info("draft saved: written=%d removed=%d unchanged=%d", len(puts), len(deletes),
                 len(wanted) - len(puts))
        return {"written": len(puts), "removed": len(deletes), "unchanged": len(wanted) - len(puts)}

    def _saved_items(self, recipe_id: str) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for prefix in OURS:
            condition = Key("pk").eq(store.recipe_pk(recipe_id)) & Key("sk").begins_with(prefix)
            start: dict = {}
            while True:
                page = self._patiently(lambda condition=condition, start=start: self.table.query(
                    KeyConditionExpression=condition, ConsistentRead=True, **start))
                found |= {item["sk"]: item for item in page["Items"]}
                if not page.get("LastEvaluatedKey"):
                    break
                start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}
        return found

    def _write(self, requests: list[dict]) -> None:
        name, client = self.table.name, self.table.meta.client
        for first in range(0, len(requests), BATCH):
            waiting, wait = requests[first:first + BATCH], FIRST_WAIT_S
            while waiting:
                answer = self._patiently(
                    lambda waiting=waiting: client.batch_write_item(RequestItems={name: waiting}))
                waiting = answer.get("UnprocessedItems", {}).get(name, [])
                if waiting:  # the part of the batch there was no room for
                    self._wait(wait)
                    wait = min(wait * 2, LONGEST_WAIT_S)

    def _save_meta(self, recipe_id: str, draft: Draft, draft_key: str, only: "_Only", also: dict,
                   or_newer: bool) -> None:
        """Title and servings are two fields: neither is ever made from the other. or_newer: an answer
        that came in meanwhile does not undo this one, the caller goes on with it."""
        names = {f"#also{n}": name for n, name in enumerate(also)}
        try:
            self._patiently(lambda: self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET title = :title, servings = :servings, draft_key = :draft, "
                                 "question_count = :questions, blocking_question_count = :blocking, "
                                 "not_understood_count = :unknown"
                + "".join(f", {name} = :{name[1:]}" for name in names),
                ConditionExpression=f"#status = :status AND #number {'>=' if or_newer else '='} :number",
                ExpressionAttributeNames={"#status": "status", "#number": only.field, **names},
                ExpressionAttributeValues={
                    ":title": draft.title or "", ":servings": servings_to_plain(draft.servings),
                    ":draft": draft_key, ":questions": len(draft.questions),
                    ":blocking": sum(question.blocking for question in draft.questions),
                    ":unknown": len(draft.not_understood), ":status": only.status,
                    ":number": only.number,
                    **{f":{name[1:]}": also[field] for name, field in names.items()},
                }))
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise StaleRun("this recipe is not being made by this run any more") from error
            raise

    def _patiently(self, call: Callable[[], dict]) -> dict:
        wait = FIRST_WAIT_S
        while True:
            try:
                return call()
            except ClientError as error:
                if error.response["Error"]["Code"] not in TOO_FAST:
                    raise
            self._wait(wait)
            wait = min(wait * 2, LONGEST_WAIT_S)

    def _wait(self, seconds: float) -> None:
        if self._clock() + seconds >= self._deadline:
            raise SaveNotFinished("the table was too busy")
        self._sleep(seconds)


def read_current_meta(table, recipe_id: str, attempt: int) -> dict:
    """META, only while this attempt is the one making the recipe."""
    meta = table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                          ConsistentRead=True).get("Item")
    if not meta or meta["status"] != "processing" or int(meta.get("finish_attempt", 0)) != attempt:
        raise StaleRun("this recipe is not being made by this run any more")
    return meta
