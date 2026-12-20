"""Palm step (finish pipeline, between Join and Build) and the agent's measure_frame. A container image:
MediaPipe Hand Landmarker, OpenCV and ffmpeg (backend/functions/palm/Dockerfile).

Finish job: every "katori" line of the recipe (palm_frames.katori_moments), 8 frames in the 2 seconds
before she says it, and 40 frames over the whole video for her palm's shape. Each frame is cut at its
original size from raw/ (which exists for 7 days), measured (measure.py) and kept only as numbers.
palm.py reads each clip; each range in palms is saved on META as palm_held, with the attempt, for
Build, the agent and every later build of this recipe (palm_frames.held_from_meta). Every record and
reason is saved to stages/{recipe}/palm.json, so the maths can be run again without MediaPipe.

A palm step never stops a recipe: anything that goes wrong is palm_status=failed with nothing held,
and Build goes on as it did before S14 (the state machine's Catch does the same).

measure_frame job: one frame, by the id the picture tools give it ("F1T12000"), as a record of
docs/palm-input.md. Raises ValueError when the recording is gone or the frame cannot be cut.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import boto3
from andaaz import frames, palm_frames, stages, store
from andaaz.cook_memory import read_memory
from andaaz.draft import build_draft
from andaaz.finishing import part_number_of, read_parts
from andaaz.recipe_items import StaleRun, read_current_meta
from andaaz.saved_parts import from_saved

log = logging.getLogger()
log.setLevel(logging.INFO)

BUDGET_SECONDS = 600.0  # of the function's 840: after this no more frames are cut, what exists is read


@dataclass(frozen=True)
class Ran:
    returncode: int
    stdout: bytes = b""
    stderr: str = ""


def run_ffmpeg(command: list[str]) -> Ran:
    done = subprocess.run(command, check=False, capture_output=True, timeout=120)
    return Ran(done.returncode, done.stdout, done.stderr.decode("utf-8", "replace"))


Measure = Callable[[bytes, str, float], dict]  # a PNG, its name, its seconds -> one record


class Palming:
    def __init__(self, table, s3, bucket: str, measure: Measure, run=run_ffmpeg, ffmpeg_path: str = "ffmpeg",
                 clock=time.monotonic):
        self.table, self.s3, self.bucket, self.measure = table, s3, bucket, measure
        self.run_ffmpeg, self.ffmpeg_path, self.clock = run, ffmpeg_path, clock

    def run(self, event: dict) -> dict:
        if event.get("job") == "measure_frame":
            return self.one_frame(event["recipe_id"], event["frame"])
        recipe_id, attempt = event["recipe_id"], int(event["attempt"])
        meta = read_current_meta(self.table, recipe_id, attempt)
        try:
            return self._finish(recipe_id, attempt, meta, event["joined_key"])
        except StaleRun:
            raise
        except Exception as error:  # the palm step never stops a recipe
            log.exception("palm step failed")
            self._save(recipe_id, attempt, palm_frames.FAILED, (), failure=type(error).__name__)
            return {"palm": palm_frames.FAILED}

    # The finish job

    def _finish(self, recipe_id: str, attempt: int, meta: dict, joined_key: str) -> dict:
        recipe = from_saved(stages.read_json(self.s3, self.bucket, joined_key))
        draft = build_draft(recipe, edited=bool(meta.get("edited")), memory=read_memory(self.table, meta["cook_id"]),
                            recipe_id=recipe_id)
        moments, left_out = palm_frames.katori_moments(draft.view, draft.lines)
        if not moments:
            self._save(recipe_id, attempt, palm_frames.NO_KATORI, ())
            return {"palm": palm_frames.NO_KATORI, "lines": 0}
        items = {part_number_of(item): item for item in read_parts(self.table, recipe_id)}
        seconds = {time_.part_number: time_.audio_seconds for time_ in recipe.times}
        wanted = self._wanted(moments, seconds)
        work = Path(tempfile.mkdtemp(prefix="palm-"))
        try:
            records, status = self._measure_all(work, items, wanted)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if status != palm_frames.OK:
            self._save(recipe_id, attempt, status, ())
            return {"palm": status, "lines": len(moments)}
        readings = palm_frames.read_all(moments, records)
        key = store.palm_key(recipe_id)
        stages.write_json(self.s3, self.bucket, key, palm_frames.readings_to_saved(readings, left_out))
        self._save(recipe_id, attempt, palm_frames.OK, readings.held, stage_key=key, frames_measured=len(records))
        return {"palm": palm_frames.OK, "lines": len(moments), "held": len(readings.held), "frames": len(records)}

    @staticmethod
    def _wanted(moments, seconds: dict[int, float]) -> list[tuple[int, float]]:
        """(part, second) to cut, once each, the katori frames first: they matter most if time runs out."""
        katori = [(moment.part_number, at) for moment in moments for at in moment.times]
        whole = [(part, at) for part, times in palm_frames.whole_video_times(seconds).items() for at in times]
        return list(dict.fromkeys(katori + whole))

    def _measure_all(self, work: Path, items: dict[int, dict], wanted: list[tuple[int, float]]
                     ) -> tuple[dict[str, dict], str]:
        records: dict[str, dict] = {}
        started, sources, any_video, any_recording = self.clock(), {}, False, False
        for part, time_ in wanted:
            if self.clock() - started > BUDGET_SECONDS:
                log.warning("palm budget used up after %d frames", len(records))
                break
            item = items.get(part)
            if item is None or "raw_key" not in item:
                continue
            source = self._source(work, item["raw_key"], sources)
            if source is None:
                continue
            any_recording = True
            if source is False:
                continue
            any_video = True
            name = palm_frames.frame_name(part, time_)
            if name in records:
                continue
            record = self._one(source, name, frames.clock_in_file(time_, float(item.get("offset_seconds", 0))), time_)
            if record is not None:
                records[name] = record
        if not any_recording:
            return {}, palm_frames.NO_RECORDING
        if not any_video:
            return {}, palm_frames.AUDIO_ONLY
        return records, palm_frames.OK

    def _source(self, work: Path, raw_key: str, sources: dict):
        """The recording on local disk, False when it has no picture, None when it is gone."""
        if raw_key not in sources:
            target = work / f"raw-{len(sources)}.{store.raw_extension(raw_key)}"
            try:
                self.s3.download_file(self.bucket, raw_key, str(target))
            except Exception:  # noqa: BLE001 - raw/ is cleared after 7 days
                sources[raw_key] = None
                return None
            probe = self.run_ffmpeg(frames.probe_command(self.ffmpeg_path, str(target)))
            sources[raw_key] = target if frames.has_video(probe.stderr) else False
        return sources[raw_key]

    def _one(self, source: Path, name: str, at_in_file: float, seconds: float) -> dict | None:
        cut = self.run_ffmpeg(palm_frames.picture_command(self.ffmpeg_path, str(source), at_in_file))
        if cut.returncode != 0 or not cut.stdout:
            return None  # past the end of a video that is shorter than its audio, for one
        return self.measure(cut.stdout, name, seconds)

    def _save(self, recipe_id: str, attempt: int, status: str, held, **more) -> None:
        values = {":status": status, ":held": palm_frames.held_to_saved(held), ":attempt": attempt,
                  **{f":{name}": value for name, value in more.items()}}
        sets = ", ".join(["palm_status = :status", "palm_held = :held", "palm_attempt = :attempt",
                          *(f"palm_{name} = :{name}" for name in more)])
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}, UpdateExpression=f"SET {sets}",
            ConditionExpression="finish_attempt = :attempt", ExpressionAttributeValues=values)

    # The agent's tool

    def one_frame(self, recipe_id: str, frame: str) -> dict:
        part, seconds = palm_frames.frame_place(frame)
        item = next((item for item in read_parts(self.table, recipe_id) if part_number_of(item) == part), None)
        if item is None or "raw_key" not in item:
            raise ValueError("there is no such part")
        work = Path(tempfile.mkdtemp(prefix="palm-"))
        try:
            source = self._source(work, item["raw_key"], {})
            if source is None:
                raise ValueError("the recording is no longer kept (raw/ is cleared after 7 days)")
            if source is False:
                raise ValueError("this recording has no picture")
            record = self._one(source, frame, frames.clock_in_file(seconds, float(item.get("offset_seconds", 0))),
                               seconds)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if record is None:
            raise ValueError("no frame at this second")
        return record


def picture_measurer(model_path: str) -> Measure:
    """The real one: a PNG from ffmpeg into measure.py. Only in the container."""
    import cv2
    import measure
    import numpy as np

    finder = measure.HandFinder(model_path)

    def run(png: bytes, name: str, seconds: float) -> dict:
        picture = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if picture is None:
            raise ValueError("ffmpeg gave no picture")
        return measure.measure_picture(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB), name, seconds, finder)

    return run


_palming = None


def handler(event, context):
    global _palming
    if _palming is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _palming = Palming(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"],
                           picture_measurer(os.environ["HAND_MODEL"]), ffmpeg_path=os.environ["FFMPEG"])
    return _palming.run(event)
