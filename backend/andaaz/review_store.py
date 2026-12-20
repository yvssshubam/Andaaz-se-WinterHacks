"""What the review keeps in DynamoDB: the questions she is asked, her answers, and who is working.

| Item | Holds |
| --- | --- |
| `PLAN` | the questions and tips on her screen, every card she was ever shown, and what was left out |
| `ANSWER#{question key}` | one answer of hers, with the version it came in |
| `META` | `answers_version` (the last answer saved), `applied_version` (the last one in the recipe), `agent_requests` (model requests used, at most 6 for the whole recipe), `agent_status` |

Two answers may come within a second, and each starts a run. Only one run at a time may write the
recipe: it holds a lease on META, and gives it back only when no newer answer has come in. A run that
finds the lease taken has nothing to do, because the other one will see its answer.
"""

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz import store
from andaaz.agent.budget import MOST_REQUESTS_PER_RECIPE
from andaaz.answers import HerAnswer
from andaaz.contracts import Question, from_plain, to_plain
from andaaz.question_plan import Card, QuestionPlan
from andaaz.recipe_items import TOO_FAST

LEASE = timedelta(seconds=200)  # longer than the agent Lambda may run
WAITS_S = (0.5, 1.0, 2.0, 4.0)
TOO_FAST_TOGETHER = frozenset({"ThrottlingError", "ProvisionedThroughputExceeded", "TransactionConflict"})
NOT_MET = frozenset({"ConditionalCheckFailedException", "TransactionCanceledException"})


class NotSaved(RuntimeError):
    """The recipe is not in review any more, or it changed at that moment."""


@dataclass(frozen=True)
class SavedPlan:
    plan: QuestionPlan
    shown: tuple[tuple[str, ...], ...] = ()  # the question keys on every card so far
    tips_shown: tuple[str, ...] = ()
    left_out: tuple[str, ...] = ()  # raised, but not asked


@dataclass(frozen=True)
class SavedAnswer:
    answer: HerAnswer
    version: int
    refused: bool = False  # the recipe did not pass its checks with it
    match_asked: bool = False  # a model was asked what she meant, once


def _meta_key(recipe_id: str) -> dict:
    return {"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}


# The plan

def next_plan(plan: QuestionPlan, raised: Iterable[Question], before: SavedPlan | None = None) -> SavedPlan:
    """raised: every question and tip that is open now."""
    before = before or SavedPlan(plan)
    seen = {key for card in before.shown for key in card}
    shown = before.shown + tuple((card.question, *card.also) for card in plan.cards
                                 if card.question not in seen)
    tips = tuple(dict.fromkeys((*before.tips_shown, *plan.tips)))
    asked = {key for card in shown for key in card} | set(tips)
    left_out = dict.fromkeys((*before.left_out, *(question.key for question in raised)))
    return SavedPlan(plan, shown, tips, tuple(key for key in left_out if key not in asked))


def plan_item(recipe_id: str, saved: SavedPlan) -> dict:
    return {"pk": store.recipe_pk(recipe_id), "sk": store.PLAN_SK, **to_plain(saved.plan),
            "shown": [list(card) for card in saved.shown], "tips_shown": list(saved.tips_shown),
            "left_out": list(saved.left_out)}


def read_plan_item(table, recipe_id: str) -> SavedPlan | None:
    item = table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.PLAN_SK},
                          ConsistentRead=True).get("Item")
    if item is None:
        return None
    plan = QuestionPlan(tuple(from_plain(Card, dict(card)) for card in item["cards"]),
                        tuple(item["tips"]), item["chosen_by"], item["note"])
    return SavedPlan(plan, tuple(tuple(card) for card in item["shown"]), tuple(item["tips_shown"]),
                     tuple(item["left_out"]))


def save_better_plan(table, recipe_id: str, attempt: int, agent_status: str, saved: SavedPlan | None,
                     sleep: Callable[[float], None] = time.sleep) -> None:
    """The model's choice in place of the one Build saved, and only for the finish run that is at work.
    None: the saved one stays."""
    _write_together(table, sleep, [
        {"Update": {
            "TableName": table.name, "Key": _meta_key(recipe_id),
            "UpdateExpression": "SET agent_status = :agent",
            "ConditionExpression": "#status = :processing AND finish_attempt = :attempt",
            "ExpressionAttributeNames": {"#status": "status"},
            "ExpressionAttributeValues": {":agent": agent_status, ":processing": "processing",
                                          ":attempt": attempt}}},
        *([{"Put": {"TableName": table.name, "Item": plan_item(recipe_id, saved)}}] if saved else [])])


# Model requests

def request_counter(table, recipe_id: str) -> Callable[[], bool]:
    """Counts one request on the recipe. False, and nothing counted, once there were six. The count
    is never set back: a finish run that is tried again goes on counting."""
    def take() -> bool:
        return _update_if(table, recipe_id, {
            "UpdateExpression": "SET agent_requests = if_not_exists(agent_requests, :none) + :one",
            "ConditionExpression": "attribute_exists(pk) AND "
                                   "(attribute_not_exists(agent_requests) OR agent_requests < :most)",
            "ExpressionAttributeValues": {":none": 0, ":one": 1, ":most": MOST_REQUESTS_PER_RECIPE}})
    return take


# Her answers

def save_answers(table, recipe_id: str, meta: dict, answers: Iterable[HerAnswer],
                 sleep: Callable[[float], None] = time.sleep) -> int:
    """All of them or none, with a new version. meta: as it was just read."""
    before = int(meta.get("answers_version", 0))
    version = before + 1
    try:
        _write_together(table, sleep, [
            {"Update": {
                "TableName": table.name, "Key": _meta_key(recipe_id),
                "UpdateExpression": "SET answers_version = :version",
                "ConditionExpression": "#status = :review AND "
                + ("answers_version = :before" if before else "attribute_not_exists(answers_version)"),
                "ExpressionAttributeNames": {"#status": "status"},
                "ExpressionAttributeValues": {":version": version, ":review": "review",
                                              **({":before": before} if before else {})}}},
            *({"Put": {"TableName": table.name, "Item": {
                "pk": store.recipe_pk(recipe_id), "sk": store.answer_sk(given.key), "version": version,
                "answer": to_plain(given)}}} for given in answers)])
    except ClientError as error:
        if error.response["Error"]["Code"] in NOT_MET:
            raise NotSaved("the recipe changed at that moment") from error
        raise
    return version


def read_answers(table, recipe_id: str) -> list[SavedAnswer]:
    """Oldest first."""
    condition = Key("pk").eq(store.recipe_pk(recipe_id)) & Key("sk").begins_with("ANSWER#")
    items, start = [], {}
    while True:
        page = table.query(KeyConditionExpression=condition, ConsistentRead=True, **start)
        items += page["Items"]
        if not page.get("LastEvaluatedKey"):
            break
        start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}
    found = [SavedAnswer(from_plain(HerAnswer, dict(item["answer"])), int(item["version"]),
                         bool(item.get("refused")), bool(item.get("match_asked"))) for item in items]
    return sorted(found, key=lambda row: row.version)


def refuse(table, recipe_id: str, saved: SavedAnswer) -> None:
    _change_answer(table, recipe_id, saved, "SET refused = :yes", {":yes": True})


def claim_match(table, recipe_id: str, saved: SavedAnswer) -> bool:
    """One model request for one typed reply, however many runs see it."""
    return _change_answer(table, recipe_id, saved, "SET match_asked = :yes", {":yes": True},
                          " AND attribute_not_exists(match_asked)")


def save_suggestion(table, recipe_id: str, saved: SavedAnswer, choice: str) -> None:
    """Beside her typed words, which stay the answer until she taps."""
    _change_answer(table, recipe_id, replace(saved, match_asked=True), "SET answer.suggestion = :choice",
                   {":choice": choice})


def _change_answer(table, recipe_id: str, saved: SavedAnswer, change: str, values: dict,
                   condition: str = "") -> bool:
    """Only while it is still the same answer: she may have given another one meanwhile."""
    return _update_if(table, recipe_id, {
        "UpdateExpression": change, "ConditionExpression": "version = :version" + condition,
        "ExpressionAttributeValues": {":version": saved.version, **values}},
        store.answer_sk(saved.answer.key))


# One run at a time

def claim(table, recipe_id: str, owner: str, now: datetime) -> dict | None:
    """META, when this run may work on the recipe now. The same owner may claim again: a Lambda that
    is tried again keeps its request id."""
    try:
        return table.update_item(
            Key=_meta_key(recipe_id), ReturnValues="ALL_NEW",
            UpdateExpression="SET apply_owner = :me, apply_until = :until",
            ConditionExpression="#status = :review AND (attribute_not_exists(apply_owner) "
                                "OR apply_owner = :me OR apply_until < :now)",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":me": owner, ":until": (now + LEASE).isoformat(),
                                       ":now": now.isoformat(), ":review": "review"})["Attributes"]
    except ClientError as error:
        if error.response["Error"]["Code"] in NOT_MET:
            return None
        raise


def let_go(table, recipe_id: str, owner: str, version: int | None = None) -> bool:
    """version: the last answer this run has seen. False when a newer one came in: go on working.
    None: let go in any case, after an error."""
    return _update_if(table, recipe_id, {
        "UpdateExpression": "REMOVE apply_owner, apply_until",
        "ConditionExpression": "apply_owner = :me" + ("" if version is None else " AND answers_version = :seen"),
        "ExpressionAttributeValues": {":me": owner, **({} if version is None else {":seen": version})}})


def is_being_changed(meta: dict, now: datetime) -> bool:
    return bool(meta.get("apply_owner")) and meta["apply_until"] >= now.isoformat()


def _write_together(table, sleep: Callable[[float], None], items: list[dict]) -> None:
    """All or nothing. The table has 5 writes a second and has often just taken a whole recipe, so a
    refusal for going too fast is waited out for a few seconds. A condition that is not met is not."""
    for wait in (*WAITS_S, None):
        try:
            table.meta.client.transact_write_items(TransactItems=items)
            return
        except ClientError as error:
            reasons = {reason.get("Code") for reason in error.response.get("CancellationReasons", ())}
            busy = error.response["Error"]["Code"] in TOO_FAST or (reasons & TOO_FAST_TOGETHER
                                                                   and "ConditionalCheckFailed" not in reasons)
            if not busy or wait is None:
                raise
        sleep(wait)


def _update_if(table, recipe_id: str, update: dict, sk: str = store.META_SK) -> bool:
    try:
        table.update_item(Key={"pk": store.recipe_pk(recipe_id), "sk": sk}, **update)
    except ClientError as error:
        if error.response["Error"]["Code"] in NOT_MET:
            return False
        raise
    return True
