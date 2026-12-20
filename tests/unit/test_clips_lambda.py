"""S13: the clips step against mocked AWS and a fake ffmpeg (nothing is cut for real here)."""

from pathlib import Path

import boto3
import pytest
from andaaz import frames, stages, store
from andaaz.contracts import to_plain
from boto3.dynamodb.conditions import Key
from checker_helpers import part_of
from functions.clips.app import Clipping, Ran
from moto import mock_aws
from test_done_moment import CUE, MASALA, add, unlabelled

REGION, BUCKET, RECIPE = "ap-southeast-2", "media-test", "b" * 32
PART = part_of(MASALA, CUE, unlabelled("abhi nahi hua"), unlabelled("haan tel chhod diya"),
               add("ab paani daalo", 2))
SIDE = frames.QUALITY_SIDE
SHARP = bytes(255 if (x + y) % 2 else 0 for y in range(SIDE) for x in range(SIDE))
VIDEO = "  Stream #0:0: Video: vp8, yuv420p, 1080x1920\n  Stream #0:1: Audio: opus"


class FakeFfmpeg:
    """Writes a file where ffmpeg would, and records every command."""

    def __init__(self, probe=VIDEO, grey=SHARP, fail_after=None):
        self.commands, self.probe, self.grey, self.fail_after = [], probe, grey, fail_after

    def __call__(self, command):
        self.commands.append(command)
        if command[-1] == "-" and "rawvideo" in command:
            return Ran(0, self.grey)
        if "-frames:v" in command or command[-1].endswith(".mp4"):
            if self.fail_after is not None and len(self.commands) > self.fail_after:
                return Ran(1, b"", "no frame")
            Path(command[-1]).write_bytes(b"x")
            return Ran(0)
        return Ran(1, b"", self.probe)  # `ffmpeg -i file` always exits 1 and lists the streams


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        table = boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName="t", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                  {"AttributeName": "sk", "AttributeType": "S"}])
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1), "status": "labelled"})
        s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1), Body=b"video")
        stages.write_json(s3, BUCKET, "seg.json", stages.segments_to_saved(1, PART.segments, 20))
        stages.write_json(s3, BUCKET, "labels.json", {"labels": to_plain(PART.labels)})
        yield table, s3


def event(offset=0.0, seconds=90.0):
    return {"part": {"recipe_id": RECIPE, "part_number": 1, "raw_key": store.raw_part_key(RECIPE, 1),
                     "offset_seconds": offset},
            "audio": {"audio_seconds": seconds}, "segment": {"segments_key": "seg.json"},
            "label": {"labels_key": "labels.json"}}


def part_item(table):
    return table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)})["Item"]


def test_frames_and_her_clips_are_cut_saved_and_listed(env):
    table, s3 = env
    fake = FakeFfmpeg()
    answer = Clipping(table, s3, BUCKET, fake, ffmpeg_path="ff").run(event())
    assert answer["pictures"] == "ok" and answer["frames"] > 20
    item = part_item(table)
    assert item["pictures_status"] == "ok" and item["status"] == "labelled"  # status is not touched
    saved = stages.read_json(s3, BUCKET, item["frames_key"])
    done_clip = saved["clips"]["P1S4"]
    assert done_clip.startswith(f"clips/{RECIPE}/her/") and done_clip.endswith(".mp4")
    assert "P1END" in saved["clips"]
    listed = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"frames/{RECIPE}/")["KeyCount"]
    assert listed == answer["frames"]
    items = table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE)) & Key("sk").begins_with("CLIP#"))
    assert {row["segment_id"] for row in items["Items"]} == {"P1S4", "P1END"}
    assert all(row["kind"] == "her_original" and row["sk"].startswith("CLIP#1") for row in items["Items"])


def test_seeking_uses_the_pieces_offset_on_a_whole_upload(env):
    table, s3 = env
    fake = FakeFfmpeg()
    Clipping(table, s3, BUCKET, fake, ffmpeg_path="ff").run(event(offset=600.0))
    seeks = [float(c[c.index("-ss") + 1]) for c in fake.commands if "-frames:v" in c]
    assert min(seeks) >= 600.0


def test_an_audio_only_recording_has_no_pictures_and_says_so(env):
    table, s3 = env
    fake = FakeFfmpeg(probe="  Stream #0:0: Audio: opus, 48000 Hz")
    assert Clipping(table, s3, BUCKET, fake, ffmpeg_path="ff").run(event()) == {"pictures": "audio_only"}
    assert part_item(table)["pictures_status"] == "audio_only" and part_item(table)["aise_clips"] == []
    assert s3.list_objects_v2(Bucket=BUCKET, Prefix="frames/").get("KeyCount", 0) == 0


def test_dark_frames_are_kept_but_flagged_unusable_and_no_aise_clip_is_made(env):
    table, s3 = env
    answer = Clipping(table, s3, BUCKET, FakeFfmpeg(grey=bytes([3]) * SIDE * SIDE), ffmpeg_path="ff").run(event())
    saved = stages.read_json(s3, BUCKET, part_item(table)["frames_key"])
    assert answer["pictures"] == "ok" and all(not (s["brightness"] >= frames.MIN_BRIGHTNESS) for s in saved["shots"])
    assert saved["aise_clips"] == {}


def test_a_failure_never_stops_the_part(env):
    table, s3 = env
    answer = Clipping(table, s3, BUCKET, lambda command: (_ for _ in ()).throw(OSError("no ffmpeg")),
                      ffmpeg_path="ff").run(event())
    assert answer == {"pictures": "failed"}
    assert part_item(table)["pictures_status"] == "failed" and part_item(table)["status"] == "labelled"


def test_the_frame_budget_stops_cutting_but_keeps_what_was_cut(env):
    table, s3 = env
    ticks = iter(range(0, 10_000, 100))
    clipping = Clipping(table, s3, BUCKET, FakeFfmpeg(), ffmpeg_path="ff", clock=lambda: next(ticks))
    answer = clipping.run(event())
    assert answer["pictures"] == "ok" and 0 < answer["frames"] < 10


def test_a_frame_ffmpeg_cannot_make_is_left_out(env):
    table, s3 = env
    answer = Clipping(table, s3, BUCKET, FakeFfmpeg(fail_after=7), ffmpeg_path="ff").run(event())
    assert answer["pictures"] == "ok" and 0 < answer["frames"] < 10


def test_aise_gets_a_clip_that_the_join_passes_on_so_the_question_is_not_asked(env):
    from andaaz import finishing
    from andaaz.checker.report import check_part
    from andaaz.checker.view import LabelledPart
    from andaaz.saved_parts import SavedRecipe, settings_for
    table, s3 = env
    aise = part_of(MASALA, ("aisa hona chahiye", {"type": "texture_target", "cue_words": [1, 2, 3],
                                                    "texture_family": "none"}))
    stages.write_json(s3, BUCKET, "seg.json", stages.segments_to_saved(1, aise.segments, 8))
    stages.write_json(s3, BUCKET, "labels.json", {"labels": to_plain(aise.labels)})
    Clipping(table, s3, BUCKET, FakeFfmpeg(), ffmpeg_path="ff").run(event(seconds=60.0))
    item = part_item(table)
    assert list(item["aise_clips"]) == ["P1S2"]
    recipe = SavedRecipe(parts=[aise], her_clips=list(item["aise_clips"]))
    report = check_part(LabelledPart(1, aise.segments, aise.labels), settings_for(recipe))
    assert "aise_needs_an_answer" not in [i.rule for i in report.questions]
    assert finishing  # the join reads aise_clips from the part item (functions/join/app.py)


def test_her_clip_is_cut_at_a_sensitive_amount_and_kept_apart_from_the_done_clips(env):
    table, s3 = env
    part = part_of(MASALA, CUE, add("ek chutki hing daalo", 3))
    stages.write_json(s3, BUCKET, "seg.json", stages.segments_to_saved(1, part.segments, 20))
    stages.write_json(s3, BUCKET, "labels.json", {"labels": to_plain(part.labels)})
    Clipping(table, s3, BUCKET, FakeFfmpeg(), ffmpeg_path="ff").run(event())
    item = part_item(table)
    saved = stages.read_json(s3, BUCKET, item["frames_key"])
    assert list(saved["amount_clips"]) == ["P1S3"] and "P1S3" not in saved["clips"]
    assert saved["amount_clips"]["P1S3"].startswith(f"clips/{RECIPE}/her/")  # kept, not frames/
    assert item["amount_clips"] == ["P1S3"]
    rows = table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE)) & Key("sk").begins_with("CLIP#"))["Items"]
    assert {row["purpose"] for row in rows} >= {"sensitive"}
