"""Finish pipeline, after the agent: a model may write the English step sentences (TRANSLATOR=model).

Build has already saved the English that code makes, so the recipe never waits for this: on any error
the state machine goes on to review. Off by default, and then this does nothing at all.
"""

import logging
import os

import boto3
from andaaz import palm_frames, stages, store, translate
from andaaz.cook_memory import read_memory
from andaaz.draft import build_draft
from andaaz.recipe_items import read_current_meta
from andaaz.saved_parts import from_saved

log = logging.getLogger()
log.setLevel(logging.INFO)


class Translating:
    def __init__(self, table, s3, bucket: str, client=None):
        """client: None when code alone makes the English."""
        self.table, self.s3, self.bucket, self.client = table, s3, bucket, client

    def run(self, event: dict) -> dict:
        if self.client is None:
            return {"status": translate.RULES}
        recipe_id, attempt = event["recipe_id"], event["attempt"]
        meta = read_current_meta(self.table, recipe_id, attempt)
        tapped = meta.get("servings_answer")
        # The same recipe as Build made: she cannot answer anything before review
        draft = build_draft(
            from_saved(stages.read_json(self.s3, self.bucket, store.kept_parts_key(recipe_id))),
            edited=bool(meta.get("edited")), tapped_servings=int(tapped) if tapped is not None else None,
            memory=read_memory(self.table, meta["cook_id"]), recipe_id=recipe_id,
            held=palm_frames.held_from_meta(meta))
        result = translate.improve(self.table, recipe_id, draft, self.client)
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
            UpdateExpression="SET translate_status = :status", ConditionExpression="finish_attempt = :attempt",
            ExpressionAttributeValues={":status": result.status, ":attempt": attempt})
        return {"status": result.status, "requests": result.requests}


_translating = None


def handler(event, context):
    global _translating
    if _translating is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _translating = Translating(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"],
                                   translate.client_from_settings())
    return _translating.run(event)
