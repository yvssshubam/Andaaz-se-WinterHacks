"""Pictures step (finish pipeline, after the agent and the translation, before review): the loop of
each cooking phase and the picture of each look cue.

- Looks: for every look cue, the done frame is picked from the frames the clips step cut, only inside
  the moment she confirmed (pictures.py). With VISION=off code picks the sharpest frame; with
  VISION=model a picture model compares up to 3 frames a call, 2 calls a cue. Chosen frames are
  copied to clips/ (frames/ is cleared after 7 days). Her "aise" pictures are chosen the same way.
- Loops: one muted 4 to 8 second H.264 loop per cooking phase, cut once from the original (loops.py).
- Saved: a PICTURES item (what each cue shows and its evidence level, checked by check_pictures) and
  a CLIP# item (1 to 99) for each loop.

Nothing here can fail a recipe: an error, a failed check, or no pictures at all leaves every cue on
"her words only", and the recipe goes on to review. The finish state machine catches whatever is left.
"""

import logging
import os
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

import boto3
from andaaz import (
    ffmpeg,
    frames,
    loops,
    model_client,
    palm_frames,
    pan_video,
    pictures,
    saved_parts,
    stages,
    store,
    vision,
)
from andaaz.checker.view import RecipeView
from andaaz.contracts import Clip, ClipKind, to_plain
from andaaz.cook_memory import read_memory
from andaaz.draft import build_draft
from andaaz.finishing import read_parts
from andaaz.recipe_items import read_current_meta
from andaaz.saved_parts import from_saved
from andaaz.state import work_out
from functions.clips.app import run_ffmpeg

log = logging.getLogger()
log.setLevel(logging.INFO)

MOST_PICTURE_REQUESTS = 8  # a recipe's whole share of the picture model's free day


class Pictures:
    def __init__(self, table, s3, bucket: str, client=None, run=run_ffmpeg, ffmpeg_path: str | None = None):
        """client: the picture model, or None when VISION=off."""
        self.table, self.s3, self.bucket, self.client = table, s3, bucket, client
        self.run_ffmpeg, self.ffmpeg_path = run, ffmpeg_path

    def run(self, event: dict) -> dict:
        recipe_id, attempt = event["recipe_id"], event["attempt"]
        meta = read_current_meta(self.table, recipe_id, attempt)
        recipe = from_saved(stages.read_json(self.s3, self.bucket, store.kept_parts_key(recipe_id)))
        draft = build_draft(recipe, edited=bool(meta.get("edited")), memory=read_memory(self.table, meta["cook_id"]),
                            recipe_id=recipe_id, held=palm_frames.held_from_meta(meta))
        items = {int(item["sk"].split("#")[1]): item for item in read_parts(self.table, recipe_id)}
        saved_frames = [stages.read_json(self.s3, self.bucket, item["frames_key"])
                        for item in items.values() if item.get("pictures_status") == "ok"]
        if not saved_frames:
            self._save(recipe_id, [], {}, "no_pictures")
            return {"pictures": "no_pictures", "loops": 0}
        shelf = pictures.shelf_from_saved(saved_frames)
        state = work_out(draft.view)
        view, done_moments = draft.view, state.done_moments
        self._vote_on_pans(recipe_id, recipe, view, state, shelf)
        chooser = self._chooser()
        keep = self._keeper(recipe_id)
        looks = pictures.pick_pictures(view, done_moments, shelf, chooser, keep)
        aise = pictures.aise_pictures(view, shelf, chooser, keep)
        problems = pictures.check_pictures(view, done_moments, looks)
        status = "ok"
        if problems:
            log.error("pictures failed their check: %s", [(p.rule, p.segment_id) for p in problems])
            looks, aise, status = [], {}, "failed_check"
        self._save(recipe_id, looks, aise, status)
        made = self._loops(recipe_id, draft, view, done_moments, recipe, items)
        return {"pictures": status, "cues": len(looks), "aise": len(aise), "loops": made,
                "looked_at": sum(picture.looked_at for picture in looks)}

    def _vote_on_pans(self, recipe_id, recipe, view, state, shelf) -> None:
        """The video signal for pans, only with a picture model. The votes are saved with the kept
        parts, so every later build of the recipe (her next answer) reads them as one more signal."""
        if self.client is None:
            return
        votes = pan_video.votes_for(
            self.client, lambda key: self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read(),
            view, state.kitchen, shelf)
        if votes and votes != recipe.pan_votes:
            recipe.pan_votes = votes
            stages.write_json(self.s3, self.bucket, store.kept_parts_key(recipe_id), saved_parts.to_saved(recipe))

    def _chooser(self):
        if self.client is None:
            return None
        asked = []

        def read(key: str) -> bytes:
            return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()

        ask = vision.chooser(self.client, read)

        def limited(words, shots):
            if len(asked) >= MOST_PICTURE_REQUESTS:
                raise model_client.ModelUnavailable("this recipe has used its picture requests")
            asked.append(1)
            return ask(words, shots)

        return limited

    def _keeper(self, recipe_id: str):
        def keep(key: str) -> str:
            if key.startswith("clips/"):
                return key
            kept = loops.picture_key(recipe_id, key)
            self.s3.copy_object(Bucket=self.bucket, Key=kept, ContentType="image/jpeg",
                                MetadataDirective="REPLACE", CopySource={"Bucket": self.bucket, "Key": key})
            return kept
        return keep

    def _save(self, recipe_id: str, looks: list, aise: dict, status: str) -> None:
        self.table.put_item(Item={
            "pk": store.recipe_pk(recipe_id), "sk": store.PICTURES_SK, "status": status,
            "model": self.client is not None,
            "cues": [_decimals(pictures.picture_to_saved(picture)) for picture in looks],
            "aise": {full_id: _decimals(pictures.picture_to_saved(picture)) for full_id, picture in aise.items()}})

    def _loops(self, recipe_id, draft, view: RecipeView, done_moments, recipe, items) -> int:
        seconds = {time.part_number: time.audio_seconds for time in recipe.times}
        plans = [plan for phase in draft.plan.phases
                 if (plan := loops.loop_plan(phase, draft.plan.steps, view, done_moments, seconds))]
        usable = [plan for plan in plans if items.get(plan.part_number, {}).get("pictures_status") == "ok"]
        if not usable:
            return 0
        work, made = Path(tempfile.mkdtemp(prefix="loops-")), 0
        try:
            ff = self.ffmpeg_path or ffmpeg.runnable_ffmpeg()
            sources: dict[int, Path] = {}
            for plan in usable:
                item = items[plan.part_number]
                if plan.part_number not in sources:
                    sources[plan.part_number] = work / f"raw-{plan.part_number}.{store.raw_extension(item['raw_key'])}"
                    self.s3.download_file(self.bucket, item["raw_key"], str(sources[plan.part_number]))
                at = frames.clock_in_file(plan.start, float(item.get("offset_seconds", 0)))
                target = work / "loop.mp4"
                target.unlink(missing_ok=True)
                command = frames.clip_command(ff, str(sources[plan.part_number]), str(target), at,
                                              at + (plan.end - plan.start), with_sound=False)
                if self.run_ffmpeg(command).returncode != 0 or not target.exists():
                    continue
                key = loops.loop_key(recipe_id, plan.phase_number)
                self.s3.upload_file(str(target), self.bucket, key, ExtraArgs={"ContentType": "video/mp4"})
                self._save_loop(recipe_id, plan, key)
                made += 1
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return made

    def _save_loop(self, recipe_id: str, plan: loops.LoopPlan, key: str) -> None:
        clip = Clip(plan.phase_number, ClipKind.PHASE_LOOP, plan.part_number, plan.start, plan.end,
                    phase=plan.phase_number)
        self.table.put_item(Item={
            "pk": store.recipe_pk(recipe_id), "sk": store.clip_sk(clip.clip_number),
            **_decimals({name: value for name, value in to_plain(clip).items() if value is not None}),
            "key": key, "ends_at_done": plan.ends_at_done})


def _decimals(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {name: _decimals(item) for name, item in value.items()}
    if isinstance(value, list):
        return [_decimals(item) for item in value]
    return value


_pictures = None


def handler(event, context):
    global _pictures
    if _pictures is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        client = model_client.for_vision() if vision.setting() == vision.ON else None
        _pictures = Pictures(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"], client)
    return _pictures.run(event)
