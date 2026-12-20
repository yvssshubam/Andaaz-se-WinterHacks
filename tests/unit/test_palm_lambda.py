"""S14: the palm step against mocked AWS, a fake ffmpeg and a fake measurer (the made-up hands of
palm_synthetic in place of MediaPipe, which runs only in the container)."""

import boto3
import pytest
from andaaz import palm_frames, stages, store
from andaaz.recipe_items import StaleRun
from andaaz.saved_parts import PartTimes, SavedRecipe, to_saved
from checker_helpers import labelled_recipe
from functions.palm.app import Palming, Ran
from moto import mock_aws
from test_clips_lambda import REGION
from test_palm_frames import RICE, synthetic

BUCKET, RECIPE, JOINED = "media-test", "d" * 32, "stages/joined.json"
VIDEO = "  Stream #0:0: Video: vp8, yuv420p, 1080x1920\n  Stream #0:1: Audio: opus"
AUDIO = "  Stream #0:0: Audio: opus"


class FakeFfmpeg:
    def __init__(self, probe=VIDEO, fail_after=None):
        self.commands, self.probe, self.fail_after = [], probe, fail_after

    def __call__(self, command):
        self.commands.append(command)
        if command[-1] == "-":
            if self.fail_after is not None and len(self.cuts) > self.fail_after:
                return Ran(1, b"", "no frame")
            return Ran(0, b"png")
        return Ran(1, b"", self.probe)  # `ffmpeg -i file` exits 1 and lists the streams

    @property
    def cuts(self):
        return [command for command in self.commands if command[-1] == "-"]


class FakeMeasure:
    """Her hand on a 12 cm katori just before she says it, and her open hand at other times."""

    def __init__(self, katori_seconds=(15.0, 21.0), fails=False):
        self.asked, self.katori_seconds, self.fails = [], katori_seconds, fails

    def __call__(self, png, name, seconds):
        assert png == b"png"
        self.asked.append((name, seconds))
        if self.fails:
            raise RuntimeError("MediaPipe fell over")
        holding = self.katori_seconds[0] <= seconds <= self.katori_seconds[1]
        return {**synthetic(name, seconds, 12.0 if holding else None, seed=len(self.asked)), "name": name}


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
                             "raw_key": store.raw_part_key(RECIPE, 1), "offset_seconds": 0})
        s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1), Body=b"video")
        stages.write_json(s3, BUCKET, JOINED, to_saved(SavedRecipe(parts=labelled_recipe(*RICE),
                                                                   times=[PartTimes(1, 0.0, 90.0)])))
        yield table, s3


def meta(table):
    return table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.META_SK})["Item"]


def run(table, s3, measure=None, ffmpeg=None, **more):
    palming = Palming(table, s3, BUCKET, measure or FakeMeasure(), run=ffmpeg or FakeFfmpeg(), **more)
    return palming.run({"recipe_id": RECIPE, "attempt": 1, "joined_key": JOINED})


def test_her_katori_is_measured_against_her_hand_and_held_for_build(env):
    table, s3 = env
    measure, ffmpeg = FakeMeasure(), FakeFfmpeg()
    result = run(*env, measure, ffmpeg)
    assert result == {"palm": "ok", "lines": 1, "held": 1, "frames": 48}
    saved = meta(table)
    assert saved["palm_status"] == "ok" and saved["palm_attempt"] == 1
    held = palm_frames.held_from_meta(saved)
    assert len(held) == 1 and held[0].ratio.palms.low < 1.5 < held[0].ratio.palms.high
    # The katori frames first, at the seconds before "कटोरी" (20.3 s), then the whole video
    assert [seconds for _, seconds in measure.asked[:8]] == pytest.approx(
        [18.3, 18.59, 18.87, 19.16, 19.44, 19.73, 20.01, 20.3])
    assert all("scale" not in " ".join(command) for command in ffmpeg.cuts)
    stage = stages.read_json(s3, BUCKET, store.palm_key(RECIPE))
    assert stage["learned_shape"] and len(stage["frames"]) == 48 and stage["clips"][0]["ratio"] is not None


def test_a_piece_of_a_whole_upload_is_cut_at_its_place_in_the_file(env):
    table, s3 = env
    table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)},
                      UpdateExpression="SET offset_seconds = :o", ExpressionAttributeValues={":o": 300})
    ffmpeg = FakeFfmpeg()
    run(table, s3, ffmpeg=ffmpeg)
    first = ffmpeg.cuts[0]
    assert first[first.index("-ss") + 1] == "318.300"


def test_a_recipe_without_a_katori_cuts_nothing(env):
    table, s3 = env
    stages.write_json(s3, BUCKET, JOINED, to_saved(SavedRecipe(
        parts=labelled_recipe("कुकर गरम करो", "दो चम्मच नमक डालो"), times=[PartTimes(1, 0.0, 90.0)])))
    ffmpeg = FakeFfmpeg()
    assert run(table, s3, ffmpeg=ffmpeg) == {"palm": "no_katori", "lines": 0}
    assert ffmpeg.commands == [] and meta(table)["palm_held"] == []


def test_an_audio_only_recording_has_no_hand_to_measure(env):
    assert run(*env, ffmpeg=FakeFfmpeg(probe=AUDIO))["palm"] == "audio_only"
    assert meta(env[0])["palm_held"] == []


def test_a_recording_already_cleared_from_raw_is_said_so(env):
    table, s3 = env
    s3.delete_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1))
    assert run(table, s3)["palm"] == "no_recording"


def test_whatever_goes_wrong_the_recipe_goes_on_without_her_hand(env):
    table, s3 = env
    assert run(table, s3, FakeMeasure(fails=True)) == {"palm": "failed"}
    saved = meta(table)
    assert saved["palm_status"] == "failed" and saved["palm_held"] == [] and saved["palm_failure"] == "RuntimeError"
    assert palm_frames.held_from_meta(saved) == ()


def test_an_older_attempt_changes_nothing(env):
    table, s3 = env
    table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.META_SK},
                      UpdateExpression="SET finish_attempt = :a", ExpressionAttributeValues={":a": 2})
    with pytest.raises(StaleRun):
        run(table, s3)
    assert "palm_status" not in meta(table)


def test_when_time_runs_out_the_katori_frames_were_cut_first(env):
    clock = iter([0.0] + [0.0] * 10 + [10_000.0] * 100)
    measure = FakeMeasure()
    result = run(*env, measure, clock=lambda: next(clock))
    assert result["frames"] == 10 and len(measure.asked) == 10  # one frame for each tick of the clock
    assert all(18.3 <= seconds <= 20.3 for _, seconds in measure.asked[:8])


def test_frames_past_the_end_of_the_video_are_left_out(env):
    measure = FakeMeasure()
    result = run(*env, measure, FakeFfmpeg(fail_after=10))
    assert result["frames"] == 10 and result["palm"] == "ok"


# The agent's measure_frame

def palming(table, s3, ffmpeg=None):
    return Palming(table, s3, BUCKET, FakeMeasure(), run=ffmpeg or FakeFfmpeg())


def test_measure_frame_cuts_that_second_at_full_size(env):
    ffmpeg = FakeFfmpeg()
    record = palming(*env, ffmpeg).run({"job": "measure_frame", "recipe_id": RECIPE, "frame": "F1T19160"})
    assert record["name"] == "F1T19160" and record["seconds"] == 19.16
    assert ffmpeg.cuts[0][ffmpeg.cuts[0].index("-ss") + 1] == "19.160"


@pytest.mark.parametrize("frame, says", [("F2T1000", "no such part"), ("P1S2", "not a frame id")])
def test_measure_frame_refuses_what_is_not_there(env, frame, says):
    with pytest.raises(ValueError, match=says):
        palming(*env).run({"job": "measure_frame", "recipe_id": RECIPE, "frame": frame})


def test_measure_frame_after_seven_days_says_the_recording_is_gone(env):
    table, s3 = env
    s3.delete_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1))
    with pytest.raises(ValueError, match="no longer kept"):
        palming(table, s3).run({"job": "measure_frame", "recipe_id": RECIPE, "frame": "F1T1000"})


def test_measure_frame_of_an_audio_recording(env):
    with pytest.raises(ValueError, match="no picture"):
        palming(*env, FakeFfmpeg(probe=AUDIO)).run({"job": "measure_frame", "recipe_id": RECIPE,
                                                     "frame": "F1T1000"})


# The agent's side: measure_frame through the palm Lambda

class FakeLambda:
    def __init__(self, body, error=None):
        self.body, self.error, self.sent = body, error, []

    def invoke(self, FunctionName, Payload):
        import io
        import json

        self.sent.append((FunctionName, json.loads(Payload)))
        reply = {"Payload": io.BytesIO(json.dumps(self.body).encode())}
        return {**reply, "FunctionError": self.error} if self.error else reply


def test_the_agent_asks_the_palm_lambda_for_one_frame():
    from functions.agent.app import palm_measurer

    client = FakeLambda({"name": "F1T1000"})
    assert palm_measurer(client, "palm")(RECIPE, "F1T1000") == {"name": "F1T1000"}
    assert client.sent == [("palm", {"job": "measure_frame", "recipe_id": RECIPE, "frame": "F1T1000"})]


@pytest.mark.parametrize("body, says", [
    ({"errorType": "ValueError", "errorMessage": "the recording is no longer kept"}, "no longer kept"),
    ({"errorType": "Runtime.ExitError", "errorMessage": "out of memory at 0x7f"}, "could not be measured"),
])
def test_a_failed_palm_lambda_is_a_plain_refusal(body, says):
    from functions.agent.app import palm_measurer

    with pytest.raises(ValueError, match=says):
        palm_measurer(FakeLambda(body, "Unhandled"), "palm")(RECIPE, "F1T1000")
