"""Clips step (part pipeline, after the labeller, before the checker): candidate frames and her own
short clips, cut from the recording while it still exists (raw/ is cleared after 7 days).

For every labelled moment of the part (frames.moments_in) it jumps to the second without decoding
the video before it, writes a frame to frames/ and measures how bright and sharp it is. A 3 second
clip with sound is cut where she confirms a cue, at the end of the part, and a 2 second one where
she says "aise". Clips go to clips/ (kept, H.264 MP4) and a CLIP# item for each. What was cut is
saved to stages/{recipe}/part-{nn}.frames.json for the picking step.

Pictures never stop a recipe: any failure here is saved on the part as pictures_status=failed and the
part goes on to the checker. A recording with no picture (audio only) is pictures_status=audio_only.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import boto3
from andaaz import ffmpeg, frames, partstate, pictures, stages, store
from andaaz.checker.retry import read_answer
from andaaz.contracts import Clip, ClipKind, to_plain
from andaaz.view import LabelledPart

log = logging.getLogger()
log.setLevel(logging.INFO)

BUDGET_SECONDS = 420.0  # of the function's 600: after this no more frames are cut, what exists is kept
MOST_CLIPS_PER_PART = 99  # CLIP# numbers are part * 100 + n


@dataclass(frozen=True)
class Ran:
    returncode: int
    stdout: bytes = b""
    stderr: str = ""


def run_ffmpeg(command: list[str]) -> Ran:
    done = subprocess.run(command, check=False, capture_output=True, timeout=120)
    return Ran(done.returncode, done.stdout, done.stderr.decode("utf-8", "replace"))


class Clipping:
    def __init__(self, table, s3, bucket: str, run=run_ffmpeg, ffmpeg_path: str | None = None,
                 clock=time.monotonic):
        self.table, self.s3, self.bucket, self.run_ffmpeg, self.clock = table, s3, bucket, run, clock
        self.ffmpeg_path = ffmpeg_path

    def run(self, event: dict) -> dict:
        part = event["part"]
        recipe_id, number = part["recipe_id"], part["part_number"]
        try:
            return self._cut(event, recipe_id, number)
        except Exception as error:
            log.exception("clips failed")
            partstate.set_fields(self.table, recipe_id, number, pictures_status="failed",
                                 pictures_failure=type(error).__name__)
            return {"pictures": "failed"}

    def _cut(self, event: dict, recipe_id: str, number: int) -> dict:
        part, seconds = event["part"], float(event["audio"]["audio_seconds"])
        offset = float(part.get("offset_seconds", 0.0))
        segments = stages.segments_from_saved(stages.read_json(self.s3, self.bucket, event["segment"]["segments_key"]))
        if not segments:
            return self._nothing(recipe_id, number, "no_speech")
        labels, _ = read_answer(stages.read_json(self.s3, self.bucket, event["label"]["labels_key"]), number)
        moments = frames.moments_in(LabelledPart(number, tuple(segments), tuple(labels)), seconds)
        work = Path(tempfile.mkdtemp(prefix="clips-"))
        try:
            source = work / f"raw.{store.raw_extension(part['raw_key'])}"
            self.s3.download_file(self.bucket, part["raw_key"], str(source))
            ff = self.ffmpeg_path or ffmpeg.runnable_ffmpeg()
            if not frames.has_video(self.run_ffmpeg(frames.probe_command(ff, str(source))).stderr):
                return self._nothing(recipe_id, number, "audio_only")
            shots = self._frames(ff, source, work, recipe_id, number, moments, offset)
            clips, aise, amount = self._clips(ff, source, work, recipe_id, number, moments, shots, offset)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        key = store.stage_key(recipe_id, number, "frames")
        stages.write_json(self.s3, self.bucket, key, pictures.part_to_saved(
            number, seconds, shots, moments, clips, aise, amount))
        partstate.set_fields(self.table, recipe_id, number, pictures_status="ok", frames_key=key,
                             frame_count=len(shots), aise_clips=sorted(aise),
                             amount_clips=sorted(amount))
        return {"pictures": "ok", "frames": len(shots), "clips": len(clips) + len(aise) + len(amount)}

    def _nothing(self, recipe_id: str, number: int, status: str) -> dict:
        partstate.set_fields(self.table, recipe_id, number, pictures_status=status, aise_clips=[])
        return {"pictures": status}

    def _frames(self, ff, source, work, recipe_id, number, moments, offset) -> list[frames.Shot]:
        shots, started = [], self.clock()
        for time_in_part in frames.frame_times(moments, in_order_of_need=True):
            if self.clock() - started > BUDGET_SECONDS:
                log.warning("frame budget used up after %d frames", len(shots))
                break
            target = work / "frame.jpg"
            target.unlink(missing_ok=True)
            at = frames.clock_in_file(time_in_part, offset)
            if self.run_ffmpeg(frames.frame_command(ff, str(source), str(target), at)).returncode != 0 \
                    or not target.exists():
                continue  # past the end of a video that is shorter than its audio, for one
            grey = self.run_ffmpeg(frames.grey_command(ff, str(target)))
            try:
                brightness, sharpness = frames.brightness_and_sharpness(grey.stdout)
            except ValueError:
                continue
            key = frames.frame_key(recipe_id, number, time_in_part)
            self.s3.upload_file(str(target), self.bucket, key, ExtraArgs={"ContentType": "image/jpeg"})
            shots.append(frames.Shot(time_in_part, key, brightness, sharpness))
        return sorted(shots, key=lambda shot: shot.time)

    def _clips(self, ff, source, work, recipe_id, number, moments, shots, offset
               ) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
        clips: dict[str, str] = {}
        aise: dict[str, str] = {}
        amount: dict[str, str] = {}
        for moment in moments:
            if moment.clip is None or len(clips) + len(aise) + len(amount) >= MOST_CLIPS_PER_PART:
                continue
            if moment.why is frames.Why.AISE and not any(
                    shot.usable and moment.frame_times[0] - 0.01 <= shot.time <= moment.frame_times[-1] + 0.01
                    for shot in shots):
                continue  # all poor: no clip, so the question stays
            start, end = moment.clip
            kept = frames.clip_key(recipe_id, number, start, moment.why.value)
            target = work / "clip.mp4"
            target.unlink(missing_ok=True)
            at = frames.clock_in_file(start, offset)
            if self.run_ffmpeg(frames.clip_command(ff, str(source), str(target), at, at + (end - start))
                               ).returncode != 0 or not target.exists():
                continue
            self.s3.upload_file(str(target), self.bucket, kept, ExtraArgs={"ContentType": "video/mp4"})
            where = {frames.Why.AISE: aise, frames.Why.SENSITIVE: amount, frames.Why.UNCLEAR_AMOUNT: amount}.get(moment.why, clips)
            where[moment.segment_id] = kept
            self._save_clip_item(recipe_id, number, len(clips) + len(aise) + len(amount), moment, start, end, kept)
        return clips, aise, amount

    def _save_clip_item(self, recipe_id, number, index, moment, start, end, kept) -> None:
        clip = Clip(number * 100 + index, ClipKind.HER_ORIGINAL, number, start, end)
        self.table.put_item(Item={
            "pk": store.recipe_pk(recipe_id), "sk": store.clip_sk(clip.clip_number),
            **{name: (Decimal(str(value)) if isinstance(value, float) else value)
               for name, value in to_plain(clip).items() if value is not None},
            "key": kept, "segment_id": moment.segment_id, "purpose": moment.why.value})


_clipping = None


def handler(event, context):
    global _clipping
    if _clipping is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _clipping = Clipping(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _clipping.run(event)
