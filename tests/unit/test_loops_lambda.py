"""S13: loops and the picture of each cue, against mocked AWS and a fake ffmpeg."""

from pathlib import Path

import boto3
import pytest
from andaaz import frames, loops, pictures, stages, store
from andaaz.contracts import PhaseKind
from andaaz.model_client import ModelUnavailable
from andaaz.saved_parts import PartTimes, SavedRecipe, to_saved
from checker_helpers import part_of
from functions.clips.app import Ran
from functions.loops.app import Pictures
from moto import mock_aws
from test_clips_lambda import REGION
from test_done_moment import CUE, MASALA, add, unlabelled

BUCKET, RECIPE = "media-test", "c" * 32
PART = part_of(MASALA, CUE, unlabelled("abhi nahi hua"), unlabelled("haan tel chhod diya"),
               add("ab paani daalo", 2))


def shot(time, sharp=200.0):
    return frames.Shot(time, frames.frame_key(RECIPE, 1, time), 100.0, sharp)


def fake_ffmpeg(command):
    if "-frames:v" in command or command[-1].endswith(".mp4"):
        Path(command[-1]).write_bytes(b"x")
    return Ran(0)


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
        table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.META_SK, "status": "processing",
                             "finish_attempt": 1, "cook_id": "cook1"})
        table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1), "status": "checked",
                             "raw_key": store.raw_part_key(RECIPE, 1), "offset_seconds": 0, "pictures_status": "ok",
                             "frames_key": "frames.json"})
        s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1), Body=b"video")
        stages.write_json(s3, BUCKET, store.kept_parts_key(RECIPE),
                          to_saved(SavedRecipe(parts=[PART], times=[PartTimes(1, 0.0, 90.0)])))
        shots = [shot(30.0), shot(36.0, 100.0), shot(38.0, 500.0), shot(39.0, 300.0)]
        for one in shots:
            s3.put_object(Bucket=BUCKET, Key=one.key, Body=b"jpeg")
        stages.write_json(s3, BUCKET, "frames.json", pictures.part_to_saved(
            1, 90.0, shots, [], {"P1S4": f"clips/{RECIPE}/her/done.mp4"}, {}))
        yield table, s3


def saved_pictures(table):
    return table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.PICTURES_SK})["Item"]


def run(table, s3, client=None):
    return Pictures(table, s3, BUCKET, client, fake_ffmpeg, "ff").run({"recipe_id": RECIPE, "attempt": 1})


def test_a_cue_gets_the_sharpest_frame_at_her_confirmation_kept_in_clips(env):
    table, s3 = env
    answer = run(table, s3)
    assert answer["pictures"] == "ok" and answer["cues"] == 1 and answer["looked_at"] == 0
    (cue,) = saved_pictures(table)["cues"]
    assert cue["evidence"] == "her_clip" and cue["chosen_by"] == "code"
    assert cue["done_frame"].startswith(f"clips/{RECIPE}/pictures/") and cue["done_frame"].endswith(".jpg")
    assert float(cue["done_time"]) == 38.0
    s3.head_object(Bucket=BUCKET, Key=cue["done_frame"])  # the kept copy exists
    assert saved_pictures(table)["model"] is False


def test_each_cooking_phase_gets_one_muted_loop_and_a_clip_item(env):
    table, s3 = env
    answer = run(table, s3)
    assert answer["loops"] >= 1
    item = table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.clip_sk(1)})["Item"]
    assert item["kind"] == "phase_loop" and item["key"] == f"clips/{RECIPE}/loops/phase-01.mp4"
    assert 4 <= float(item["end"]) - float(item["start"]) <= 8
    s3.head_object(Bucket=BUCKET, Key=item["key"])


def test_a_model_chooses_and_its_reason_is_saved(env):
    table, s3 = env

    class Client:
        model = "m"

        def deadline(self, seconds):
            return 1e12

        def look(self, task, prompt, question, images, schema, tokens, deadline):
            assert len(images) <= 3
            return {"picture": 1, "reason": "oil at the edge"}

    answer = run(table, s3, Client())
    (cue,) = saved_pictures(table)["cues"]
    assert answer["looked_at"] == 1 and cue["chosen_by"] == "model" and cue["reason"] == "oil at the edge"
    assert saved_pictures(table)["model"] is True


def test_a_model_that_is_down_leaves_no_clear_picture_and_the_clip_still_counts(env):
    table, s3 = env

    class Down:
        model = "m"

        def deadline(self, seconds):
            return 1e12

        def look(self, *args):
            raise ModelUnavailable("limit")

    run(table, s3, Down())
    (cue,) = saved_pictures(table)["cues"]
    assert cue["done_frame"] is None and cue["evidence"] == "her_clip"


def test_a_recipe_with_no_pictures_is_saved_as_such_and_never_fails(env):
    table, s3 = env
    table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)},
                      UpdateExpression="SET pictures_status = :a", ExpressionAttributeValues={":a": "audio_only"})
    assert run(table, s3) == {"pictures": "no_pictures", "loops": 0}
    assert saved_pictures(table)["cues"] == []


def test_loops_are_four_to_eight_seconds_end_at_her_confirmation_and_never_run_outside_the_file():
    from andaaz.checker.view import RecipeView
    from andaaz.lines import build_lines
    from andaaz.phases import plan
    from andaaz.state import work_out
    view = RecipeView([PART])
    state = work_out(view)
    the_plan = plan(view, state, build_lines([PART]))
    cooking = next(phase for phase in the_plan.phases if phase.kind is PhaseKind.COOKING)
    found = loops.loop_plan(cooking, the_plan.steps, view, state.done_moments, {1: 90.0})
    assert found.ends_at_done and found.end == 40.0 and found.end - found.start == 8.0
    short = loops.loop_plan(cooking, the_plan.steps, view, state.done_moments, {1: 3.0})
    assert short is None  # a recording shorter than a loop has none
    tight = loops._window(1, 1, 38.0, 40.0, 90.0, False, 0.0)
    assert tight.end - tight.start == 4.0  # keep more, never less
    assert loops.loop_key("r", 3) == "clips/r/loops/phase-03.mp4"
