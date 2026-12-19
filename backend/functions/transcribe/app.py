"""Transcribe step: start one hi-IN batch job for a part, then check on it every 20 s
(the Wait state sits in the state machine). The result is written by Transcribe straight
to stages/{recipe}/part-{nn}.transcribe.json.

Cost: about $0.006 per audio minute (verify Sydney price). A part is never transcribed
twice by this code: a retry of the same execution finds the same job name, and a part tried
again after its transcript was saved uses that transcript.
"""

import hashlib
import os

import boto3
from andaaz import partstate, store

LANGUAGE = "hi-IN"
MAX_POLLS = 90  # 90 polls x 20 s = 30 minutes, then give up


class TranscribeFailed(Exception):
    pass


class TranscribeGaveUp(Exception):
    pass


def job_name(recipe_id: str, part_number: int, execution_id: str) -> str:
    suffix = hashlib.sha256(execution_id.encode()).hexdigest()[:10]
    return f"andaaz-{recipe_id}-p{part_number:02d}-{suffix}"


class Transcriber:
    def __init__(self, table, client, bucket: str, vocabulary: str | None):
        self.table, self.client, self.bucket, self.vocabulary = table, client, bucket, vocabulary

    def run(self, event: dict) -> dict:
        if event["action"] == "start":
            return self.start(event)
        if event["action"] == "poll":
            return self.poll(event)
        raise ValueError(f"unknown action {event['action']!r}")

    def start(self, event: dict) -> dict:
        part, audio = event["part"], event["audio"]
        recipe_id, part_number = part["recipe_id"], part["part_number"]
        if part.get("transcribe_key"):
            return {"job_name": None, "output_key": part["transcribe_key"], "status": "COMPLETED", "polls": 0}
        name = job_name(recipe_id, part_number, event["execution_id"])
        output_key = store.stage_key(recipe_id, part_number, "transcribe")
        arguments = {
            "TranscriptionJobName": name,
            "LanguageCode": LANGUAGE,
            "MediaFormat": "flac",
            "Media": {"MediaFileUri": f"s3://{self.bucket}/{audio['audio_key']}"},
            "OutputBucketName": self.bucket,
            "OutputKey": output_key,
        }
        if self.vocabulary:
            arguments["Settings"] = {"VocabularyName": self.vocabulary}
        try:
            self.client.start_transcription_job(**arguments)
        except self.client.exceptions.ConflictException:
            pass  # a retry of this same execution: the job is already running
        partstate.set_part(
            self.table, recipe_id, part_number, "transcribing",
            transcribe_job=name, transcribe_audio_seconds=audio["audio_seconds"],
        )
        return {"job_name": name, "output_key": output_key, "status": "QUEUED", "polls": 0}

    def poll(self, event: dict) -> dict:
        part, state = event["part"], event["transcribe"]
        if state["status"] == "COMPLETED":
            return state
        polls = state["polls"] + 1
        job = self.client.get_transcription_job(TranscriptionJobName=state["job_name"])["TranscriptionJob"]
        status = job["TranscriptionJobStatus"]
        if status == "FAILED":
            raise TranscribeFailed(job.get("FailureReason", "no reason given")[:200])
        if status != "COMPLETED" and polls > MAX_POLLS:
            raise TranscribeGaveUp(f"job still {status} after {MAX_POLLS} checks")
        if status == "COMPLETED":
            partstate.set_part(
                self.table, part["recipe_id"], part["part_number"], "transcribed",
                transcribe_key=state["output_key"],
            )
        return {**state, "status": status, "polls": polls}


_transcriber = None


def handler(event, context):
    global _transcriber
    if _transcriber is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _transcriber = Transcriber(
            table, boto3.client("transcribe"), os.environ["MEDIA_BUCKET"],
            os.environ.get("VOCABULARY_NAME") or None,
        )
    return _transcriber.run(event)
