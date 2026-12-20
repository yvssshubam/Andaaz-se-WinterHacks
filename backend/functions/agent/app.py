"""The agent. Two jobs, both short:

choose: called by the finish run after Build, which has already saved the questions code chose. With
AGENT=model, the model may replace that choice as a whole, if it passes every check. Nothing here can
stop the recipe from reaching review: on any error the state machine goes on with what Build saved.

publish: started by the API after her tap on Publish. Builds the recipe once more from her saved answers,
runs the checker, and saves the published recipe, or says which checks failed. It cannot be talked out
of a failed check.

apply: started by the API after she answers. Puts her new answers into the recipe, has it checked again
and saves it. Code only. After that, with AGENT=model, the model may suggest which choice a typed reply
means; the suggestion waits for her tap. With TRANSLATOR=model, the English of the steps whose facts her
answers changed is then written again.
"""

import json
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime

import boto3
from andaaz import (
    cook_memory,
    kitchen_api,
    palm_frames,
    pictures,
    published,
    review_store,
    stages,
    store,
    translate,
    vision,
)
from andaaz.agent import run
from andaaz.agent.tools import RecipeNow, Toolbox, ToolRefused
from andaaz.answers import TIP_KINDS, learned_from
from andaaz.checker.card import check_card
from andaaz.contracts import ClipKind
from andaaz.draft import Draft, to_saved
from andaaz.finishing import read_parts
from andaaz.model_client import for_agent, for_vision
from andaaz.picture_tools import PictureBox
from andaaz.question_plan import BY_MODEL
from andaaz.recipe_items import RecipeSaver, read_current_meta
from andaaz.review_store import SavedAnswer
from andaaz.saved_parts import from_saved
from andaaz.state import work_out
from andaaz.utensil_links import taught
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

SAVE_SECONDS = 80  # of the function's 180, with up to 60 for the model
TRANSLATE_SECONDS = 30  # after everything is saved: whatever does not fit is asked after her next answer
MOST_ROUNDS = 5  # she goes on answering while a run works: after this many, the next run takes over


class CardFailedItsCheck(RuntimeError):
    """args[0]: rule names and line ids, never her words."""


def _plain(value):
    """DynamoDB numbers and lists back to plain data."""
    from decimal import Decimal
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {name: _plain(item) for name, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def model_from_setting():
    setting = os.environ.get("AGENT", "rules").strip().lower()
    if setting not in {"rules", "model"}:
        raise ValueError(f"AGENT is {setting!r}; it must be rules or model")
    return for_agent() if setting == "model" else None


def palm_measurer(lambda_client, function_name: str) -> Callable[[str, str], dict]:
    """measure_frame through the palm container (S14): (recipe, frame id) to one frame record.
    ValueError when it cannot be measured; the tool says so and nothing is made up."""
    def measure(recipe_id: str, frame: str) -> dict:
        reply = lambda_client.invoke(FunctionName=function_name, Payload=json.dumps(
            {"job": "measure_frame", "recipe_id": recipe_id, "frame": frame}).encode("utf-8"))
        body = json.loads(reply["Payload"].read() or b"null")
        if reply.get("FunctionError") or not isinstance(body, dict):
            message = body.get("errorMessage") if isinstance(body, dict) else None
            raise ValueError(message if body and body.get("errorType") == "ValueError" else "the frame could not be measured")
        return body
    return measure


class AgentRuns:
    def __init__(self, table, s3, bucket: str, client=None, now=None, make_saver=None, translator=None,
                 measure: Callable[[str, str], dict] | None = None):
        """client: None when the agent runs on the rules alone. translator: None when code alone makes
        the English. measure: the palm container's measure_frame, None where it is not deployed."""
        self.translator, self.measure = translator, measure
        self.table, self.s3, self.bucket, self.client = table, s3, bucket, client
        self._now = now or (lambda: datetime.now(UTC))
        self._make_saver = make_saver or (lambda: RecipeSaver(table, SAVE_SECONDS))

    def run(self, event: dict, request_id: str) -> dict:
        if event["job"] == "choose":
            return self.choose(event["recipe_id"], event["attempt"])
        if event["job"] == "apply":
            return self.apply(event["recipe_id"], request_id)
        if event["job"] == "publish":
            return self.publish(event["recipe_id"], request_id)
        raise ValueError("no such job")

    def choose(self, recipe_id: str, attempt: int) -> dict:
        if self.client is None:
            return {"status": run.RULES}
        meta = read_current_meta(self.table, recipe_id, attempt)
        toolbox = Toolbox(self._recipe(recipe_id, meta), pictures=self._pictures(recipe_id),
                          measurer=self._measurer(recipe_id))
        outcome = run.choose_questions(toolbox, self.client,
                                       review_store.request_counter(self.table, recipe_id))
        raised = (*toolbox.draft.questions, *toolbox.draft.tips)
        new = review_store.next_plan(outcome.plan, raised) if outcome.plan.chosen_by == BY_MODEL else None
        review_store.save_better_plan(self.table, recipe_id, attempt, outcome.status, new)
        return {"status": outcome.status, "requests": outcome.requests, "chosen_by": outcome.plan.chosen_by}

    def _measurer(self, recipe_id: str) -> Callable[[str], dict] | None:
        return (lambda frame: self.measure(recipe_id, frame)) if self.measure else None

    def _pictures(self, recipe_id: str) -> PictureBox | None:
        """The frames the clips step cut, for the picture tools. None when there are none (audio only,
        or cleared after 7 days): the tools then say so. The picture model only with VISION=model."""
        try:
            saved = [stages.read_json(self.s3, self.bucket, item["frames_key"])
                     for item in read_parts(self.table, recipe_id) if item.get("pictures_status") == "ok"]
            if not saved:
                return None
            client = for_vision() if vision.setting() == vision.ON else None

            def read(key: str) -> bytes:
                return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

            return PictureBox(pictures.shelf_from_saved(saved),
                              vision.chooser(client, read) if client else None,
                              (lambda picture: vision.look(client, picture)) if client else None, read)
        except Exception:  # noqa: BLE001 - pictures never stop the agent
            log.warning("the picture tools are not available for this run")
            return None

    def _recipe(self, recipe_id: str, meta: dict) -> RecipeNow:
        tapped = meta.get("servings_answer")
        return RecipeNow(
            recipe=from_saved(stages.read_json(self.s3, self.bucket, store.kept_parts_key(recipe_id))),
            recipe_id=recipe_id, edited=bool(meta.get("edited")),
            tapped_servings=int(tapped) if tapped is not None else None,
            memory=cook_memory.read_memory(self.table, meta["cook_id"]),
            held=palm_frames.held_from_meta(meta))

    def apply(self, recipe_id: str, owner: str) -> dict:
        for _ in range(MOST_ROUNDS):
            meta = review_store.claim(self.table, recipe_id, owner, self._now())
            if meta is None:
                return {"status": "busy"}  # the run at work sees this answer too, or it is not in review
            try:
                version, toolbox = int(meta.get("answers_version", 0)), None
                if version == 0:
                    review_store.let_go(self.table, recipe_id, owner)
                    return {"status": "nothing_to_do"}
                if version > int(meta.get("applied_version", 0)):
                    toolbox = self._put_in(recipe_id, meta, version)
                finished = review_store.let_go(self.table, recipe_id, owner, version)
            except BaseException:
                review_store.let_go(self.table, recipe_id, owner)
                raise
            if finished:
                matched = self._match_replies(recipe_id, toolbox) if toolbox else run.RULES
                if toolbox and self.translator:
                    self._translate_again(recipe_id, toolbox)
                return {"status": "applied", "version": version, "replies": matched}
        review_store.let_go(self.table, recipe_id, owner)
        raise RuntimeError("answers kept coming in")  # Lambda starts this job again by itself

    def _put_in(self, recipe_id: str, meta: dict, version: int) -> Toolbox:
        """Her new answers one by one, oldest first. One that the checks refuse is marked and left
        out; its question stays open. Nothing is saved that did not pass."""
        saved = review_store.read_answers(self.table, recipe_id)
        applied = int(meta.get("applied_version", 0))
        before = review_store.read_plan_item(self.table, recipe_id)
        toolbox = self._toolbox(recipe_id, meta, saved, before, applied)
        for row in saved:
            if row.version <= applied or row.version > version:
                continue
            try:
                toolbox.keep(row.answer)
            except ToolRefused:
                review_store.refuse(self.table, recipe_id, row)
                log.warning("answer refused by the checks: kind=%s", row.answer.kind)
        self._save(recipe_id, meta, version, toolbox, before)
        return toolbox

    def _toolbox(self, recipe_id: str, meta: dict, saved: list[SavedAnswer], before, applied: int) -> Toolbox:
        """The recipe as it was after the answers up to this version, with the cards she was shown."""
        now = self._recipe(recipe_id, meta)
        now.answers = {row.answer.key: row.answer for row in saved
                       if row.version <= applied and not row.refused}
        shown = before.shown if before else ()
        tips = before.tips_shown if before else ()
        seen = {key for card in shown for key in card}
        # She may tap a question she was not asked. It is on her screen then, like the others
        tapped = [row.answer for row in saved if row.answer.key not in {*seen, *tips}]
        now.cards = (*shown, *((given.key,) for given in tapped if given.kind not in TIP_KINDS))
        now.tips_asked = (*tips, *(given.key for given in tapped if given.kind in TIP_KINDS))
        now.left_out = frozenset(before.left_out if before else ()) - {given.key for given in tapped}
        return Toolbox(now, measurer=self._measurer(recipe_id))

    def publish(self, recipe_id: str, owner: str) -> dict:
        """Her tap, once her last answer is in. Either the recipe is published, or META says why not
        (rule names and fixed phrases only, never her words) and she goes on in review."""
        meta = review_store.claim(self.table, recipe_id, owner, self._now())
        if meta is None:
            if self._status(recipe_id) == "review":
                raise RuntimeError("another run is at work")  # Lambda starts this job again by itself
            return {"status": "not_in_review"}
        try:
            version = int(meta.get("answers_version", 0))
            if meta.get("publish_requested") != version or int(meta.get("applied_version", 0)) != version:
                self._refuse_publish(recipe_id, ["her answers changed after the tap"])
                return {"status": "refused", "why": ["answers changed"]}
            saved = review_store.read_answers(self.table, recipe_id)
            toolbox = self._toolbox(recipe_id, meta, saved, review_store.read_plan_item(self.table, recipe_id),
                                    version)
            toolbox.publisher = self._publisher(recipe_id, meta, version, owner)
            try:
                outcome = toolbox.publish(her_tap=True)
            except CardFailedItsCheck as failed:
                outcome = {"published": False, "why": failed.args[0]}
            if not outcome["published"]:
                self._refuse_publish(recipe_id, outcome["why"])
                return {"status": "refused", "why": outcome["why"]}
            return {"status": "published"}
        except review_store.NotSaved:
            self._refuse_publish(recipe_id, ["her answers changed after the tap"])
            return {"status": "refused", "why": ["answers changed"]}
        finally:
            review_store.let_go(self.table, recipe_id, owner)

    def _media(self, recipe_id: str, cook_id: str, draft: Draft) -> published.Media:
        """What the card may point at: only kept copies (clips/, utensils/), so it is still there when
        the card is read. The picture of each look cue is checked again."""
        rows, start = [], {}
        while True:
            page = self.table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id))
                                    & Key("sk").begins_with("CLIP#"), ConsistentRead=True, **start)
            rows += [_plain(row) for row in page["Items"]]
            if not page.get("LastEvaluatedKey"):
                break
            start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}
        item = self.table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.PICTURES_SK}).get("Item")
        return published.Media(
            loops=[row for row in rows if row["kind"] == ClipKind.PHASE_LOOP.value],
            clips=[row for row in rows if row["kind"] == ClipKind.HER_ORIGINAL.value],
            pictures=pictures.for_publishing(draft.view, work_out(draft.view).done_moments, _plain(item)),
            utensil_photos={one.vessel.vessel_id: one.photo_key
                            for one in kitchen_api.list_utensils(self.table, cook_id) if one.photo_key})

    def _publisher(self, recipe_id: str, meta: dict, version: int, owner: str):
        def save(draft: Draft) -> None:
            english, _ = translate.translate_draft(draft, None, translate.read_english(self.table, recipe_id))
            published_at = self._now().isoformat()
            recipe = published.build_card(english, recipe_id, published_at,
                                          self._media(recipe_id, meta["cook_id"], english),
                                          meta.get("english_title", ""))
            problems = check_card(english, recipe)
            if problems:
                raise CardFailedItsCheck([f"{issue.rule} {issue.segment_id or '-'}" for issue in problems])
            key = store.published_key(recipe_id)
            stages.write_json(self.s3, self.bucket, key, recipe)
            try:
                self.table.update_item(
                    Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                    UpdateExpression="SET #status = :published, published_key = :key, published_at = :at "
                                     "REMOVE publish_requested, publish_refused, apply_owner, apply_until",
                    ConditionExpression="#status = :review AND answers_version = :version AND apply_owner = :me",
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={":published": "published", ":review": "review", ":key": key,
                                               ":at": published_at, ":version": version, ":me": owner})
            except ClientError as error:
                if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                    raise review_store.NotSaved("her answers changed while the recipe was being published") from error
                raise
        return save

    def _refuse_publish(self, recipe_id: str, why: list[str]) -> None:
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
            UpdateExpression="SET publish_refused = :why REMOVE publish_requested",
            ExpressionAttributeValues={":why": [str(reason)[:200] for reason in why][:10]})

    def _status(self, recipe_id: str) -> str:
        return self.table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                                   ConsistentRead=True)["Item"]["status"]

    def _save(self, recipe_id: str, meta: dict, version: int, toolbox: Toolbox, before) -> None:
        now = toolbox.now
        draft, _ = translate.translate_draft(toolbox.draft, None, translate.read_english(self.table, recipe_id))
        plan = toolbox.code_plan()
        raised = (*draft.questions, *draft.tips)
        start = review_store.SavedPlan(plan, now.cards, now.tips_asked, tuple(sorted(now.left_out)))
        stages.write_json(self.s3, self.bucket, store.draft_key(recipe_id), to_saved(draft))
        learned = learned_from(now.answers.values(), recipe_id, toolbox.dish_kind, draft.lines,
                               taught(draft.utensils, now.held))
        if learned != now.memory.learned.get(recipe_id, cook_memory.Learned()):
            cook_memory.learn(self.table, meta["cook_id"], recipe_id, learned, self._now().isoformat())
        self._make_saver().save_answered(
            recipe_id, version, draft, store.draft_key(recipe_id),
            review_store.plan_item(recipe_id, review_store.next_plan(plan, raised, start)))

    def _translate_again(self, recipe_id: str, toolbox: Toolbox) -> None:
        """After the lease is given back. Every step has the code's English by now, and a sentence is
        saved only where the facts are still the same, so nothing here can harm the recipe."""
        try:
            translate.improve(self.table, recipe_id, toolbox.draft, self.translator, TRANSLATE_SECONDS)
        except Exception as error:  # noqa: BLE001 - her answer is in the recipe already
            log.warning("translation stopped: %s", type(error).__name__)

    def _match_replies(self, recipe_id: str, toolbox: Toolbox) -> str:
        """After everything is saved and the lease is given back, so she never waits for the model."""
        if self.client is None:
            return run.RULES
        typed = {given.key for given in run.replies_to_match(toolbox)}
        mine: dict[str, SavedAnswer] = {
            row.answer.key: row for row in review_store.read_answers(self.table, recipe_id)
            if row.answer.key in typed and review_store.claim_match(self.table, recipe_id, row)}
        outcome = run.match_replies(toolbox, self.client,
                                    review_store.request_counter(self.table, recipe_id), mine.keys())
        for key, row in mine.items():
            if toolbox.now.answers[key].suggestion:
                review_store.save_suggestion(self.table, recipe_id, row, toolbox.now.answers[key].suggestion)
        return outcome.status


_runs = None


def handler(event, context):
    global _runs
    if _runs is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        palm = os.environ.get("PALM_FUNCTION")
        _runs = AgentRuns(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"], model_from_setting(),
                          translator=translate.client_from_settings(),
                          measure=palm_measurer(boto3.client("lambda"), palm) if palm else None)
    return _runs.run(event, context.aws_request_id)
