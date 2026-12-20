"""The agent. Two jobs, both short:

choose: called by the finish run after Build, which has already saved the questions code chose. With
AGENT=model, the model may replace that choice as a whole, if it passes every check. Nothing here can
stop the recipe from reaching review: on any error the state machine goes on with what Build saved.

apply: started by the API after she answers. Puts her new answers into the recipe, has it checked again
and saves it. Code only. After that, with AGENT=model, the model may suggest which choice a typed reply
means; the suggestion waits for her tap. With TRANSLATOR=model, the English of the steps whose facts her
answers changed is then written again.
"""

import logging
import os
from datetime import UTC, datetime

import boto3
from andaaz import cook_memory, review_store, stages, store, translate
from andaaz.agent import run
from andaaz.agent.tools import RecipeNow, Toolbox, ToolRefused
from andaaz.answers import TIP_KINDS, learned_from
from andaaz.draft import to_saved
from andaaz.model_client import for_agent
from andaaz.question_plan import BY_MODEL
from andaaz.recipe_items import RecipeSaver, read_current_meta
from andaaz.review_store import SavedAnswer
from andaaz.saved_parts import from_saved
from andaaz.utensil_links import taught

log = logging.getLogger()
log.setLevel(logging.INFO)

SAVE_SECONDS = 80  # of the function's 180, with up to 60 for the model
TRANSLATE_SECONDS = 30  # after everything is saved: whatever does not fit is asked after her next answer
MOST_ROUNDS = 5  # she goes on answering while a run works: after this many, the next run takes over


def model_from_setting():
    setting = os.environ.get("AGENT", "rules").strip().lower()
    if setting not in {"rules", "model"}:
        raise ValueError(f"AGENT is {setting!r}; it must be rules or model")
    return for_agent() if setting == "model" else None


class AgentRuns:
    def __init__(self, table, s3, bucket: str, client=None, now=None, make_saver=None, translator=None):
        """client: None when the agent runs on the rules alone. translator: None when code alone makes
        the English."""
        self.translator = translator
        self.table, self.s3, self.bucket, self.client = table, s3, bucket, client
        self._now = now or (lambda: datetime.now(UTC))
        self._make_saver = make_saver or (lambda: RecipeSaver(table, SAVE_SECONDS))

    def run(self, event: dict, request_id: str) -> dict:
        if event["job"] == "choose":
            return self.choose(event["recipe_id"], event["attempt"])
        if event["job"] == "apply":
            return self.apply(event["recipe_id"], request_id)
        raise ValueError("no such job")

    def choose(self, recipe_id: str, attempt: int) -> dict:
        if self.client is None:
            return {"status": run.RULES}
        meta = read_current_meta(self.table, recipe_id, attempt)
        toolbox = Toolbox(self._recipe(recipe_id, meta))
        outcome = run.choose_questions(toolbox, self.client,
                                       review_store.request_counter(self.table, recipe_id))
        raised = (*toolbox.draft.questions, *toolbox.draft.tips)
        new = review_store.next_plan(outcome.plan, raised) if outcome.plan.chosen_by == BY_MODEL else None
        review_store.save_better_plan(self.table, recipe_id, attempt, outcome.status, new)
        return {"status": outcome.status, "requests": outcome.requests, "chosen_by": outcome.plan.chosen_by}

    def _recipe(self, recipe_id: str, meta: dict) -> RecipeNow:
        tapped = meta.get("servings_answer")
        return RecipeNow(
            recipe=from_saved(stages.read_json(self.s3, self.bucket, store.kept_parts_key(recipe_id))),
            recipe_id=recipe_id, edited=bool(meta.get("edited")),
            tapped_servings=int(tapped) if tapped is not None else None,
            memory=cook_memory.read_memory(self.table, meta["cook_id"]))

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
        toolbox = Toolbox(now)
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
        _runs = AgentRuns(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"], model_from_setting(),
                          translator=translate.client_from_settings())
    return _runs.run(event, context.aws_request_id)
