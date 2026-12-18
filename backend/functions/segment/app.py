"""Segment step: Transcribe's word list becomes numbered segments S1, S2... cut at pauses.
Reads and writes stages/ only; AI is not involved."""

import os

import boto3
from andaaz import partstate, stages, store
from andaaz.segmenter import segment_words
from andaaz.transcript import words_from_transcribe


class Segmenter:
    def __init__(self, table, s3, bucket: str):
        self.table, self.s3, self.bucket = table, s3, bucket

    def run(self, event: dict) -> dict:
        part, transcribe = event["part"], event["transcribe"]
        recipe_id, part_number = part["recipe_id"], part["part_number"]
        result = stages.read_json(self.s3, self.bucket, transcribe["output_key"])
        words = words_from_transcribe(result)
        segments = segment_words(words, part_number)
        key = store.stage_key(recipe_id, part_number, "segments")
        stages.write_json(self.s3, self.bucket, key, stages.segments_to_saved(part_number, segments, len(words)))
        partstate.set_part(
            self.table, recipe_id, part_number, "segmented",
            segments_key=key, word_count=len(words), segment_count=len(segments),
        )
        return {"segments_key": key, "word_count": len(words), "segment_count": len(segments)}


_segmenter = None


def handler(event, context):
    global _segmenter
    if _segmenter is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _segmenter = Segmenter(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _segmenter.run(event)
