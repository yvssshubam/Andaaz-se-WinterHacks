"""Audio step: the uploaded recording becomes mono 16 kHz FLAC at audio/{recipe}/part-{nn}.flac.

The part is downloaded to /tmp, converted by ffmpeg (from the layer) and uploaded back.
Nothing here is billed by the hour; the work is bounded by the 60 minute cap.
"""

import os
import shutil
import tempfile
from pathlib import Path

import boto3
from andaaz import ffmpeg, partstate, store


class Audio:
    def __init__(self, table, s3, bucket: str, extract=ffmpeg.extract_audio):
        self.table, self.s3, self.bucket, self.extract = table, s3, bucket, extract

    def run(self, event: dict) -> dict:
        part = event["part"]
        recipe_id, part_number = part["recipe_id"], part["part_number"]
        target_key = store.audio_key(recipe_id, part_number)
        work = Path(tempfile.mkdtemp(prefix="audio-"))  # under /tmp on Lambda
        try:
            source, target = work / "raw.webm", work / "audio.flac"
            self.s3.download_file(self.bucket, part["raw_key"], str(source))
            seconds = self.extract(str(source), str(target))
            if seconds > ffmpeg.MAX_AUDIO_SECONDS:
                raise ffmpeg.AudioError("over_60_minutes")
            self.s3.upload_file(str(target), self.bucket, target_key)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        seconds = round(seconds, 2)
        partstate.set_part(
            self.table, recipe_id, part_number, "audio_ready", audio_key=target_key, audio_seconds=seconds
        )
        return {"audio_key": target_key, "audio_seconds": seconds}


_audio = None


def handler(event, context):
    global _audio
    if _audio is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _audio = Audio(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _audio.run(event)
