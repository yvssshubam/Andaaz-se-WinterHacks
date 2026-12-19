"""The part pipeline's Lambdas, run in order against mocked AWS and the real Transcribe fixture."""

import json
from pathlib import Path

import boto3
import pytest
from andaaz import ffmpeg, labeller, store
from boto3.dynamodb.conditions import Key
from functions.audio.app import Audio
from functions.begin.app import Begin, UnknownPart
from functions.check.app import Checking
from functions.label.app import Labelling
from functions.segment.app import Segmenter
from functions.transcribe.app import (
    MAX_POLLS,
    TranscribeFailed,
    TranscribeGaveUp,
    Transcriber,
    job_name,
)
from moto import mock_aws

REGION = "ap-southeast-2"
BUCKET = "media-test"
RECIPE = "a" * 32
FIXTURE = Path(__file__).parent.parent / "fixtures" / "transcribe_part01.json"
EXECUTION = "arn:aws:states:ap-southeast-2:1:execution:m:run-1"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        table = boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName="t",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1), "status": "uploading"})
        yield table, s3


def part_item(table):
    return table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)})["Item"]


def begin(table, execution=EXECUTION):
    return Begin(table).run({"key": store.raw_part_key(RECIPE, 1), "execution_id": execution})


# Begin

def test_begin_reads_the_key_and_claims_the_part(env):
    table, _ = env
    part = begin(table)
    assert part["recipe_id"] == RECIPE and part["part_number"] == 1 and part["duplicate"] is False
    assert (part["pk"], part["sk"]) == (f"RECIPE#{RECIPE}", "PART#01")
    assert part_item(table)["status"] == "processing"


def test_a_second_execution_for_the_same_part_is_a_duplicate(env):
    table, _ = env
    begin(table)
    assert begin(table, "arn:other-execution")["duplicate"] is True


def test_a_retry_of_the_same_execution_is_let_through(env):
    table, _ = env
    begin(table)
    assert begin(table)["duplicate"] is False


def test_a_failed_part_can_be_run_again(env):
    table, _ = env
    begin(table)
    table.update_item(
        Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)},
        UpdateExpression="SET #s = :f", ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":f": "failed"},
    )
    assert begin(table, "arn:new")["duplicate"] is False


def test_an_object_with_no_part_item_is_refused(env):
    table, _ = env
    stray = store.raw_part_key("b" * 32, 1)
    with pytest.raises(UnknownPart):
        Begin(table).run({"key": stray, "execution_id": EXECUTION})


def test_a_key_that_is_not_a_part_is_refused(env):
    table, _ = env
    with pytest.raises(ValueError):
        Begin(table).run({"key": "raw/oops.webm", "execution_id": EXECUTION})


# Keys

def test_stage_and_audio_keys_are_zero_padded():
    assert store.audio_key(RECIPE, 3) == f"audio/{RECIPE}/part-03.flac"
    assert store.stage_key(RECIPE, 3, "segments") == f"stages/{RECIPE}/part-03.segments.json"
    assert store.parse_raw_key(f"raw/{RECIPE}/part-12.webm") == (RECIPE, 12)


# ffmpeg helpers

def test_duration_is_read_from_ffmpeg_text():
    assert ffmpeg.duration_from_ffmpeg_text("  Duration: 00:01:02.50, start: 0.0") == 62.5
    assert ffmpeg.duration_from_ffmpeg_text("  Duration: N/A, bitrate: N/A") is None


def test_convert_command_keeps_only_mono_audio():
    command = ffmpeg.convert_command("ffmpeg", "in.webm", "out.flac")
    assert "-vn" in command and command[command.index("-ac") + 1] == "1"
    assert command[-1] == "out.flac"


# Audio

def fake_extract(seconds):
    def extract(source, target):
        assert Path(source).read_bytes() == b"video bytes"
        Path(target).write_bytes(b"flac bytes")
        return seconds
    return extract


def audio_event():
    return {"part": {"recipe_id": RECIPE, "part_number": 1, "raw_key": store.raw_part_key(RECIPE, 1)}}


def test_audio_uploads_flac_and_records_the_length(env):
    table, s3 = env
    s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1), Body=b"video bytes")
    out = Audio(table, s3, BUCKET, fake_extract(41.604)).run(audio_event())
    assert (out["audio_key"], out["audio_seconds"]) == (store.audio_key(RECIPE, 1), 41.6)
    assert len(out["pieces"]) == 1 and out["pieces"][0]["part"]["part_number"] == 1  # a recorded part is never cut
    assert s3.get_object(Bucket=BUCKET, Key=out["audio_key"])["Body"].read() == b"flac bytes"
    item = part_item(table)
    assert item["status"] == "audio_ready" and float(item["audio_seconds"]) == 41.6


def test_audio_over_sixty_minutes_is_refused_and_not_uploaded(env):
    table, s3 = env
    s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1), Body=b"video bytes")
    with pytest.raises(ffmpeg.AudioError, match="over_60_minutes"):
        Audio(table, s3, BUCKET, fake_extract(3601)).run(audio_event())
    assert "Contents" not in s3.list_objects_v2(Bucket=BUCKET, Prefix="audio/")


# Transcribe

class FakeTranscribe:
    class exceptions:
        class ConflictException(Exception):
            pass

    def __init__(self, statuses=("COMPLETED",), conflict=False):
        self.started, self.statuses, self.conflict = [], list(statuses), conflict

    def start_transcription_job(self, **arguments):
        self.started.append(arguments)
        if self.conflict:
            raise self.exceptions.ConflictException()

    def get_transcription_job(self, TranscriptionJobName):
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return {"TranscriptionJob": {"TranscriptionJobStatus": status, "FailureReason": "bad audio"}}


def transcribe_event(**extra):
    return {
        "part": {"recipe_id": RECIPE, "part_number": 1}, "execution_id": EXECUTION,
        "audio": {"audio_key": store.audio_key(RECIPE, 1), "audio_seconds": 41.6}, **extra,
    }


def test_transcribe_starts_one_hindi_job_with_the_word_list(env):
    table, _ = env
    client = FakeTranscribe()
    out = Transcriber(table, client, BUCKET, "andaaz-words").run({"action": "start", **transcribe_event()})
    sent = client.started[0]
    assert sent["LanguageCode"] == "hi-IN" and sent["MediaFormat"] == "flac"
    assert sent["Settings"] == {"VocabularyName": "andaaz-words"}
    assert sent["Media"]["MediaFileUri"] == f"s3://{BUCKET}/audio/{RECIPE}/part-01.flac"
    assert (sent["OutputBucketName"], sent["OutputKey"]) == (BUCKET, f"stages/{RECIPE}/part-01.transcribe.json")
    assert out["job_name"] == sent["TranscriptionJobName"] == job_name(RECIPE, 1, EXECUTION)
    assert part_item(table)["status"] == "transcribing"


def test_transcribe_start_twice_in_one_execution_is_not_an_error(env):
    table, _ = env
    out = Transcriber(table, FakeTranscribe(conflict=True), BUCKET, None).run({"action": "start", **transcribe_event()})
    assert out["polls"] == 0


def test_without_a_word_list_the_job_has_no_settings(env):
    table, _ = env
    client = FakeTranscribe()
    Transcriber(table, client, BUCKET, None).run({"action": "start", **transcribe_event()})
    assert "Settings" not in client.started[0]


def poll(table, client, polls=0):
    state = {"job_name": "j", "output_key": "k", "status": "QUEUED", "polls": polls}
    return Transcriber(table, client, BUCKET, None).run({"action": "poll", **transcribe_event(transcribe=state)})


def test_poll_counts_and_reports_the_status(env):
    table, _ = env
    out = poll(table, FakeTranscribe(["IN_PROGRESS"]))
    assert (out["status"], out["polls"]) == ("IN_PROGRESS", 1)
    assert part_item(table)["status"] == "uploading"  # unchanged until it completes


def test_poll_completed_marks_the_part_transcribed(env):
    table, _ = env
    assert poll(table, FakeTranscribe())["status"] == "COMPLETED"
    assert part_item(table)["status"] == "transcribed"


def test_poll_failed_raises_with_the_reason(env):
    table, _ = env
    with pytest.raises(TranscribeFailed, match="bad audio"):
        poll(table, FakeTranscribe(["FAILED"]))


def test_poll_gives_up_after_thirty_minutes(env):
    table, _ = env
    with pytest.raises(TranscribeGaveUp):
        poll(table, FakeTranscribe(["IN_PROGRESS"]), polls=MAX_POLLS)


# Segment, label, check: the whole stage chain on the real P4 transcript

def run_chain(table, s3):
    s3.put_object(Bucket=BUCKET, Key=f"stages/{RECIPE}/part-01.transcribe.json", Body=FIXTURE.read_bytes())
    part = {"recipe_id": RECIPE, "part_number": 1}
    transcribe = {"output_key": f"stages/{RECIPE}/part-01.transcribe.json"}
    segment = Segmenter(table, s3, BUCKET).run({"part": part, "transcribe": transcribe})
    label = Labelling(table, s3, BUCKET).run({"part": part, "segment": segment})
    check = Checking(table, s3, BUCKET).run({"part": part, "segment": segment, "label": label})
    return segment, label, check


def saved(s3, key):
    return json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def test_segments_are_saved_with_every_word(env):
    table, s3 = env
    segment, _, _ = run_chain(table, s3)
    data = saved(s3, segment["segments_key"])
    assert data["word_count"] == 105 == sum(len(s["words"]) for s in data["segments"])
    assert segment["segment_count"] == len(data["outline"]) > 5
    assert data["outline"][0]["segment_id"] == "S1"
    assert part_item(table)["segment_count"] == segment["segment_count"]


def test_the_rule_based_labeller_is_the_default(env, monkeypatch):
    monkeypatch.delenv(labeller.SETTING, raising=False)
    table, s3 = env
    segment, label, check = run_chain(table, s3)
    answer = saved(s3, label["labels_key"])
    assert answer["labeller_status"] == "rules" and len(answer["labels"]) == 26
    verdict = saved(s3, check["checked_key"])
    assert verdict["retried"] is False and verdict["not_understood"] == []
    assert len(verdict["labels"]) == segment["segment_count"] == 26
    item = part_item(table)
    assert item["labeller_status"] == "rules" and item["label_count"] == 26
    assert item["question_count"] == 2  # the suspect "35 कटोरी" and the unsure correction
    assert item["line_count"] == check["line_count"] > 0


def line_items(table):
    rows = table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE))
                       & Key("sk").begins_with("LINE#"))
    return rows["Items"]


def test_the_check_step_saves_one_line_item_per_ingredient_in_her_words(env, monkeypatch):
    monkeypatch.delenv(labeller.SETTING, raising=False)
    table, s3 = env
    segment, _, check = run_chain(table, s3)
    segments = saved(s3, segment["segments_key"])["segments"]
    sentences = {f"P1S{row['number']}": " ".join(word["text"] for word in row["words"])
                 for row in segments}
    items = line_items(table)
    assert len(items) == check["line_count"] and items[0]["sk"] == "LINE#1001"
    assert [item["sk"] for item in items] == sorted(item["sk"] for item in items)
    assert all(item["her_words"] == sentences[item["segment_id"]] for item in items)
    assert {item["segment_id"] for item in items} == set(sentences)  # nothing dropped


def test_the_stub_labeller_saves_no_lines(env, monkeypatch):
    monkeypatch.setenv(labeller.SETTING, "stub")
    table, s3 = env
    _, _, check = run_chain(table, s3)
    assert check["line_count"] == 0 and line_items(table) == []


def test_the_stub_setting_invents_nothing(env, monkeypatch):
    monkeypatch.setenv(labeller.SETTING, "stub")
    table, s3 = env
    _, label, _ = run_chain(table, s3)
    answer = saved(s3, label["labels_key"])
    assert answer["labels"] == [] and answer["labeller_status"] == labeller.STUB_STATUS
    assert part_item(table)["labeller_status"] == "not_wired"


@pytest.mark.parametrize("choice, error", [("bedrock", NotImplementedError), ("nova", ValueError)])
def test_a_labeller_that_is_not_built_fails_the_part_instead_of_faking(env, monkeypatch,
                                                                       choice, error):
    monkeypatch.setenv(labeller.SETTING, choice)
    table, s3 = env
    with pytest.raises(error):
        run_chain(table, s3)


def test_with_no_labels_every_segment_goes_to_we_didnt_understand(env, monkeypatch):
    monkeypatch.setenv(labeller.SETTING, "stub")
    table, s3 = env
    segment, _, check = run_chain(table, s3)
    verdict = saved(s3, check["checked_key"])
    assert verdict["labels"] == [] and verdict["retried"] is True
    assert len(verdict["not_understood"]) == segment["segment_count"]
    first = verdict["not_understood"][0]
    assert first["segment_id"] == "P1S1" and first["her_words"] and first["end"] > first["start"]
    assert verdict["labeller_status"] == "not_wired"
    item = part_item(table)
    assert item["status"] == "checked" and item["not_understood_count"] == segment["segment_count"]


def test_a_part_with_no_speech_checks_cleanly(env):
    table, s3 = env
    empty = {"results": {"items": []}}
    s3.put_object(Bucket=BUCKET, Key=f"stages/{RECIPE}/part-01.transcribe.json", Body=json.dumps(empty).encode())
    part = {"recipe_id": RECIPE, "part_number": 1}
    segment = Segmenter(table, s3, BUCKET).run({"part": part, "transcribe": {"output_key": f"stages/{RECIPE}/part-01.transcribe.json"}})
    label = Labelling(table, s3, BUCKET).run({"part": part, "segment": segment})
    check = Checking(table, s3, BUCKET).run({"part": part, "segment": segment, "label": label})
    verdict = saved(s3, check["checked_key"])
    assert segment["segment_count"] == 0 and verdict["no_speech"] is True and verdict["not_understood"] == []
    assert check["line_count"] == 0 and line_items(table) == []
