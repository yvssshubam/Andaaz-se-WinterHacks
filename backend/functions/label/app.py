"""Label step: asks the labeller chosen by LABELLER and saves its raw answer unchanged.

The answer is not trusted here. The check step reads it, and nothing is used before
it passes the checker.
"""

import logging
import os

import boto3
from andaaz import labeller, partstate, stages, store

logging.getLogger().setLevel(logging.INFO)  # the tokens of every model call are logged


class Labelling:
    def __init__(self, table, s3, bucket: str, ask=labeller.label_segments):
        self.table, self.s3, self.bucket, self.ask = table, s3, bucket, ask

    def run(self, event: dict) -> dict:
        part, segment_info = event["part"], event["segment"]
        recipe_id, part_number = part["recipe_id"], part["part_number"]
        segments = stages.segments_from_saved(
            stages.read_json(self.s3, self.bucket, segment_info["segments_key"])
        )
        answer = self.ask(segments) if segments else {"labels": []}
        key = store.stage_key(recipe_id, part_number, "labels")
        stages.write_json(self.s3, self.bucket, key, answer)
        status = answer.get("labeller_status", "ok")
        partstate.set_part(
            self.table, recipe_id, part_number, "labelled", labels_key=key, labeller_status=status
        )
        return {"labels_key": key, "labeller_status": status}


_labelling = None


def handler(event, context):
    global _labelling
    if _labelling is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _labelling = Labelling(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _labelling.run(event)
