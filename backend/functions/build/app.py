"""Finish pipeline, step 2: builds the recipe from the joined parts, checks it and saves it.

Plain code, no model. Running it again gives the same recipe and writes only what is different.
"""

import logging
import os

import boto3
from andaaz import palm_frames, question_plan, review_store, stages, store, translate
from andaaz.cook_memory import read_memory
from andaaz.draft import build_draft, to_saved
from andaaz.recipe_items import RecipeSaver, read_current_meta
from andaaz.saved_parts import from_saved

log = logging.getLogger()
log.setLevel(logging.INFO)

SAVE_SECONDS = 240  # of the function's 300


class Building:
    def __init__(self, table, s3, bucket: str, make_saver=None):
        self.table, self.s3, self.bucket = table, s3, bucket
        self.make_saver = make_saver or (lambda: RecipeSaver(table, SAVE_SECONDS))

    def run(self, event: dict) -> dict:
        recipe_id, attempt = event["recipe_id"], event["attempt"]
        meta = read_current_meta(self.table, recipe_id, attempt)
        joined = stages.read_json(self.s3, self.bucket, event["joined_key"])
        recipe = from_saved(joined)
        tapped = meta.get("servings_answer")
        draft = build_draft(recipe, edited=bool(meta.get("edited")),
                            tapped_servings=int(tapped) if tapped is not None else None,
                            memory=read_memory(self.table, meta["cook_id"]), recipe_id=recipe_id,
                            held=palm_frames.held_from_meta(meta))
        # The English that code makes, so every step has it whatever happens to a model later
        draft, _ = translate.translate_draft(draft, None, translate.read_english(self.table, recipe_id))
        key = store.draft_key(recipe_id)
        stages.write_json(self.s3, self.bucket, key, to_saved(draft))
        stages.write_json(self.s3, self.bucket, store.kept_parts_key(recipe_id), joined)
        # The questions code chooses. Saved before any model is asked, so they are always there
        plan = review_store.next_plan(question_plan.choose(draft.questions, draft.tips),
                                      (*draft.questions, *draft.tips))
        counts = self.make_saver().save(recipe_id, attempt, draft, key, recipe.join_model_status,
                                        review_store.plan_item(recipe_id, plan))
        return {"draft_key": key, "step_count": len(draft.plan.steps),
                "phase_count": len(draft.plan.phases), "question_count": len(draft.questions), **counts}


_building = None


def handler(event, context):
    global _building
    if _building is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _building = Building(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _building.run(event)
