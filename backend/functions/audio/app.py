"""Audio step: the uploaded recording becomes mono 16 kHz FLAC at audio/{recipe}/part-{nn}.flac.

The part is downloaded to /tmp, converted by ffmpeg (from the layer) and uploaded back.
Nothing here is billed by the hour; the work is bounded by the 60 minute cap.

A whole upload (one finished recording, `part.whole`) longer than 10 minutes is cut into
5 to 10 minute pieces at pauses, each starting a few seconds early. Every piece becomes a
part of its own (part-01 to part-0k), and the state machine's Map state runs them side by
side. A recorded part, or an upload made in parts, is never cut: it is one piece.
"""

import os
import shutil
import tempfile
from pathlib import Path

import boto3
from andaaz import ffmpeg, partstate, store


class Audio:
    def __init__(self, table, s3, bucket: str, extract=ffmpeg.extract_audio,
                 find_silences=ffmpeg.find_silences, cut=ffmpeg.cut_piece):
        self.table, self.s3, self.bucket = table, s3, bucket
        self.extract, self.find_silences, self.cut = extract, find_silences, cut

    def run(self, event: dict) -> dict:
        part = event["part"]
        recipe_id = part["recipe_id"]
        work = Path(tempfile.mkdtemp(prefix="audio-"))  # under /tmp on Lambda
        try:
            source, whole_audio = work / f"raw.{store.raw_extension(part['raw_key'])}", work / "audio.flac"
            self.s3.download_file(self.bucket, part["raw_key"], str(source))
            seconds = self.extract(str(source), str(whole_audio))
            if seconds > ffmpeg.MAX_AUDIO_SECONDS:
                # The browser could not read the length before uploading, so this is where it is
                # checked. failure_code and failure_minutes let the page show the same Hindi message.
                partstate.set_part(self.table, recipe_id, part["part_number"], "failed",
                                   failure_code="over_60_minutes", failure_minutes=int(seconds // 60) + 1)
                raise ffmpeg.AudioError("over_60_minutes")
            seconds = round(seconds, 2)
            if part.get("claimed_seconds"):
                partstate.correct_claimed_seconds(
                    self.table, recipe_id, part["part_number"], part["claimed_seconds"], seconds,
                    part.get("cook_id"), part.get("usage_day"))
            if part.get("whole") and seconds > ffmpeg.PIECE_MAX_SECONDS:
                pieces = self._split(work, whole_audio, part, seconds)
            else:
                key = store.audio_key(recipe_id, part["part_number"])
                self.s3.upload_file(str(whole_audio), self.bucket, key)
                pieces = [self._piece(part, key, seconds, offset=0.0, overlap=0.0)]
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return {"audio_key": pieces[0]["audio"]["audio_key"], "audio_seconds": pieces[0]["audio"]["audio_seconds"],
                "pieces": pieces}

    def _split(self, work: Path, whole_audio: Path, part: dict, total_seconds: float) -> list[dict]:
        plans = ffmpeg.plan_pieces(total_seconds, self.find_silences(str(whole_audio), total_seconds))
        keys = {plan.number: store.audio_key(part["recipe_id"], plan.number) for plan in plans}
        for plan in plans:
            target = work / f"piece-{plan.number:02d}.flac"
            self.cut(str(whole_audio), str(target), plan)
            self.s3.upload_file(str(target), self.bucket, keys[plan.number])
        # Only now do the pieces become parts. If a cut fails, no part is left waiting for ever.
        return [self._piece(part, keys[plan.number], round(plan.end - plan.start, 2),
                            offset=round(plan.start, 2), overlap=plan.overlap_before,
                            number=plan.number, whole_seconds=total_seconds) for plan in plans]

    def _piece(self, part: dict, key: str, seconds: float, offset: float, overlap: float,
               number: int | None = None, whole_seconds: float | None = None) -> dict:
        number = number or part["part_number"]
        recipe_id = part["recipe_id"]
        fields = {"audio_key": key, "audio_seconds": seconds}
        if whole_seconds is not None:
            # Times inside a piece start at 0. offset_seconds puts them on the whole recording's
            # clock; the first overlap_before seconds are already covered by the previous piece.
            # Her one file is on the server, so every piece of it is too: Finish looks at this.
            fields.update(offset_seconds=offset, overlap_before=overlap, piece_of_whole=True,
                          whole_seconds=whole_seconds, raw_key=part["raw_key"], upload_complete=True)
        partstate.set_part(self.table, recipe_id, number, "audio_ready", **fields)
        piece_part = {**part, "part_number": number, "sk": store.part_sk(number),
                      "offset_seconds": offset, "overlap_before": overlap}
        return {"part": piece_part, "audio": {"audio_key": key, "audio_seconds": seconds}}


_audio = None


def handler(event, context):
    global _audio
    if _audio is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _audio = Audio(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _audio.run(event)
