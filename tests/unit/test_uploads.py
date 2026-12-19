"""S09: uploads in parts and whole, discard and resume, and cutting a long upload into pieces.
No AWS: moto for DynamoDB and S3, a fake ffmpeg."""

import itertools
import json
from datetime import UTC, datetime
from pathlib import Path

import boto3
import pytest
from andaaz import auth, ffmpeg, store
from andaaz.contracts import Word
from functions.api.app import Api, Settings
from functions.audio.app import Audio
from functions.begin.app import Begin
from functions.segment.app import drop_words_in_overlap
from moto import mock_aws

REGION = "ap-southeast-2"
BUCKET = "media-test"
EXECUTION = "arn:aws:states:ap-southeast-2:1:execution:m:run-1"
MINUTE = 60.0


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
        yield table, s3


def make_api(env):
    table, s3 = env
    return Api(table, s3, Settings("t", BUCKET))


def call(api, method, path, body=None, token=None):
    event = {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "headers": {"x-edit-token": token} if token else {},
        "body": json.dumps(body) if body is not None else None,
    }
    response = api.handle(event)
    return response["statusCode"], json.loads(response["body"])


def new_recipe(api, **body):
    status, answer = call(api, "POST", "/recipes", body)
    assert status == 201, answer
    return answer["recipe_id"], answer["edit_token"]


def add_part(api, recipe_id, token, **body):
    return call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": 5, **body}, token)


def upload_part(env, api, recipe_id, token, content=b"x" * 10, **body):
    """Add a part, upload one chunk straight to S3 (as the browser would) and complete it."""
    _, s3 = env
    status, part = add_part(api, recipe_id, token, **body)
    assert status == 201, part
    uploaded = s3.upload_part(
        Bucket=BUCKET, Key=part["key"], UploadId=part["upload_id"], PartNumber=1, Body=content
    )
    status, answer = call(
        api, "POST", f"/recipes/{recipe_id}/parts/{part['part_number']}/complete", {"etags": [uploaded["ETag"]]}, token
    )
    assert status == 200, answer
    return part


def meta_of(env, recipe_id):
    return env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK})["Item"]


def keys_in(env, prefix):
    return [obj["Key"] for obj in env[1].list_objects_v2(Bucket=BUCKET, Prefix=prefix).get("Contents", [])]


# ---- the two optional questions ----

def test_the_two_optional_answers_are_saved_and_both_may_be_left_out(env):
    api = make_api(env)
    recipe_id, _ = new_recipe(api)
    meta = meta_of(env, recipe_id)
    assert meta["edited"] is False and "servings_answer" not in meta  # no typical value is filled in
    recipe_id, _ = new_recipe(api, edited=True, servings_answer=4)
    meta = meta_of(env, recipe_id)
    assert meta["edited"] is True and int(meta["servings_answer"]) == 4


@pytest.mark.parametrize("body", [{"edited": "yes"}, {"servings_answer": 0}, {"servings_answer": 2.5},
                                  {"servings_answer": True}, {"servings_answer": 101}])
def test_bad_answers_are_refused(env, body):
    assert call(make_api(env), "POST", "/recipes", body)[0] == 400


# ---- formats and kinds ----

@pytest.mark.parametrize("extension", ["webm", "mp4", "mov", "m4a", "mp3", "ogg", "wav"])
def test_every_listed_format_is_accepted_for_an_upload(env, extension):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    status, part = add_part(api, recipe_id, token, kind="uploaded_part", extension=extension)
    assert status == 201 and part["key"] == f"raw/{recipe_id}/part-01.{extension}"
    assert store.parse_raw_key(part["key"]) == (recipe_id, 1)


@pytest.mark.parametrize("extension", ["exe", "avi", "WEBM", "", "../x"])
def test_other_formats_are_refused(env, extension):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension=extension)[1] == {"error": "unsupported_format"}


def test_a_recorded_part_is_webm_and_at_most_fifteen_minutes(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert add_part(api, recipe_id, token, extension="mp4")[0] == 400
    assert add_part(api, recipe_id, token, minutes=15.5)[1] == {"error": "part_too_long"}
    assert add_part(api, recipe_id, token, minutes=14)[0] == 201


def test_an_unknown_kind_is_refused(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert add_part(api, recipe_id, token, kind="surprise")[1] == {"error": "invalid_kind"}


def test_an_upload_keeps_its_content_type(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, part = add_part(api, recipe_id, token, kind="uploaded_part", extension="m4a")
    assert env[1].list_multipart_uploads(Bucket=BUCKET)["Uploads"][0]["Key"] == part["key"]


# ---- whole uploads ----

def test_a_whole_upload_is_one_part_and_nothing_can_be_added_after_it(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    status, part = add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=40)
    assert status == 201 and part["part_number"] == 1
    assert env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]["whole"] is True
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension="mp4")[1] == {"error": "whole_upload_is_one_part"}


def test_a_whole_upload_needs_an_empty_recipe(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token)
    assert add_part(api, recipe_id, token, kind="whole", extension="mp4")[1] == {"error": "whole_upload_needs_an_empty_recipe"}


def test_two_whole_uploads_cannot_both_be_started(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=10)
    assert add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=10)[0] == 409


def test_a_whole_upload_over_sixty_minutes_is_refused(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    status, answer = add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=61)
    assert (status, answer["error"]) == (422, "over_60_minutes")
    assert add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=60)[0] == 201


def test_a_refused_whole_upload_gives_its_part_number_back(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    api.settings.daily_seconds_per_cook = 60
    assert add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=30)[0] == 429
    api.settings.daily_seconds_per_cook = 7200
    assert add_part(api, recipe_id, token, kind="whole", extension="mp4", minutes=30)[0] == 201


# ---- parts in order ----

def test_the_server_numbers_parts_and_warns_when_a_new_one_looks_older(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, first = add_part(api, recipe_id, token, kind="uploaded_part", extension="mp4",
                        recorded_at="2026-12-19T10:00:00Z", part_number=7)
    _, second = add_part(api, recipe_id, token, kind="uploaded_part", extension="mp4",
                         recorded_at="2026-12-19T09:00:00Z")
    _, third = add_part(api, recipe_id, token, kind="uploaded_part", extension="mp4",
                        recorded_at="2026-12-19T11:00:00Z")
    assert (first["part_number"], second["part_number"], third["part_number"]) == (1, 2, 3)
    assert "warning" not in first and "warning" not in third
    assert second["warning"] == {"code": "older_than_part", "part_number": 1}
    assert second["upload_urls"]  # a warning, never a refusal


def test_a_part_with_no_recording_time_gives_no_warning(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token, recorded_at="2026-12-19T10:00:00Z")
    assert "warning" not in add_part(api, recipe_id, token)[1]


def test_a_bad_recording_time_is_refused(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert add_part(api, recipe_id, token, recorded_at="yesterday")[1] == {"error": "invalid_recorded_at"}


# ---- completing an upload starts the part pipeline ----

def test_completing_creates_the_object_which_is_what_starts_the_pipeline(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    part = upload_part(env, api, recipe_id, token)
    assert keys_in(env, "raw/") == [part["key"]]
    item = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]
    assert item["upload_complete"] is True and item["status"] == "uploading"  # the pipeline owns the status


def test_completing_twice_does_nothing_more(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    status, answer = call(api, "POST", f"/recipes/{recipe_id}/parts/1/complete", {"etags": ["x"]}, token)
    assert (status, answer["already_complete"]) == (200, True)


def test_complete_needs_the_token_and_real_etags(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token)
    path = f"/recipes/{recipe_id}/parts/1/complete"
    assert call(api, "POST", path, {"etags": ["x"]}, "wrong")[0] == 403
    assert call(api, "POST", path, {"etags": []}, token)[1] == {"error": "invalid_etags"}
    assert call(api, "POST", path, {"etags": [5]}, token)[1] == {"error": "invalid_etags"}
    assert call(api, "POST", path, {"etags": ['"nope"']}, token)[1] == {"error": "upload_incomplete"}
    assert call(api, "POST", f"/recipes/{recipe_id}/parts/9/complete", {"etags": ["x"]}, token)[0] == 404
    assert keys_in(env, "raw/") == []


# ---- status, resume, finish ----

def test_the_state_route_gives_what_resume_needs(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert call(api, "GET", f"/recipes/{recipe_id}")[0] == 403
    upload_part(env, api, recipe_id, token, minutes=9)
    add_part(api, recipe_id, token, minutes=3)  # an upload that never finished
    status, state = call(api, "GET", f"/recipes/{recipe_id}", token=token)
    assert status == 200 and state["status"] == "recording" and state["total_seconds"] == 12 * 60
    assert [(p["part_number"], p["upload_complete"]) for p in state["parts"]] == [(1, True), (2, False)]
    assert "token_hash" not in json.dumps(state) and "upload_id" not in json.dumps(state)


def test_finish_needs_one_finished_part_and_only_records_the_tap(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token)
    assert call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)[1] == {"error": "no_finished_part"}
    call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)
    upload_part(env, api, recipe_id, token)
    assert call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)[0] == 200
    meta = meta_of(env, recipe_id)
    assert meta["finish_requested"] is True and meta["status"] == "recording"  # S10 moves it to processing
    assert call(api, "POST", f"/recipes/{recipe_id}/finish", token="wrong")[0] == 403


# ---- discard ----

def put_pipeline_leftovers(env, recipe_id, number):
    table, s3 = env
    padded = f"part-{number:02d}"
    for folder, suffix in (("audio", "flac"), ("stages", "segments.json")):
        s3.put_object(Bucket=BUCKET, Key=f"{folder}/{recipe_id}/{padded}.{suffix}", Body=b"x")
    table.put_item(Item={"pk": store.recipe_pk(recipe_id), "sk": store.line_sk(number * 1000 + 1), "text": "x"})
    table.put_item(Item={"pk": store.recipe_pk(recipe_id), "sk": store.line_sk(number * 1000 + 2), "text": "x"})


def mark(env, recipe_id, number, status):
    env[0].update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(number)},
        UpdateExpression="SET #s = :s", ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": status},
    )


def test_discard_last_part_removes_only_the_last_part_and_gives_its_minutes_back(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    for _ in range(2):
        upload_part(env, api, recipe_id, token, minutes=9)
    for number in (1, 2):
        mark(env, recipe_id, number, "checked")
        put_pipeline_leftovers(env, recipe_id, number)
    status, answer = call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)
    assert (status, answer) == (200, {"part_count": 1})
    assert sorted(keys_in(env, "raw/") + keys_in(env, "audio/") + keys_in(env, "stages/")) == [
        f"audio/{recipe_id}/part-01.flac", f"raw/{recipe_id}/part-01.webm", f"stages/{recipe_id}/part-01.segments.json"]
    sort_keys = [i["sk"] for i in env[0].query(
        KeyConditionExpression=boto3.dynamodb.conditions.Key("pk").eq(store.recipe_pk(recipe_id)))["Items"]]
    assert sort_keys == ["LINE#1001", "LINE#1002", "META", "PART#01"]
    meta = meta_of(env, recipe_id)
    assert int(meta["part_count"]) == 1 and int(meta["total_seconds"]) == 9 * 60
    _, again = add_part(api, recipe_id, token)
    assert again["part_number"] == 2  # added again in the same place, so the order is never broken


def test_discarding_an_unfinished_upload_aborts_it(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token)
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)[0] == 200
    assert env[1].list_multipart_uploads(Bucket=BUCKET).get("Uploads", []) == []


def test_a_part_the_pipeline_is_working_on_is_not_discarded(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    mark(env, recipe_id, 1, "transcribing")
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)[1] == {"error": "part_still_processing"}
    assert keys_in(env, "raw/")


def test_discarding_with_no_part_or_a_wrong_token(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)[1] == {"error": "no_part"}
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token="wrong")[0] == 403


def test_discarding_a_whole_upload_removes_all_its_pieces_and_allows_a_new_start(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="whole", extension="mp4", minutes=30)
    for number in (1, 2, 3):
        env[0].put_item(Item={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(number), "status": "checked",
                              "seconds": 600, "whole": number == 1})
    status, answer = call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)
    assert (status, answer) == (200, {"part_count": 0})
    meta = meta_of(env, recipe_id)
    assert int(meta["total_seconds"]) == 0 and "whole" not in meta
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension="mp4")[0] == 201


def test_discard_everything_removes_every_prefix_item_and_open_upload(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    other_id, _ = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    put_pipeline_leftovers(env, recipe_id, 1)
    for folder in ("frames", "clips", "out"):
        env[1].put_object(Bucket=BUCKET, Key=f"{folder}/{recipe_id}/x.jpg", Body=b"x")
    env[1].put_object(Bucket=BUCKET, Key=f"raw/{other_id}/part-01.webm", Body=b"keep")
    add_part(api, recipe_id, token)  # a second upload left open
    assert call(api, "DELETE", f"/recipes/{recipe_id}", token="wrong")[0] == 403
    assert call(api, "DELETE", f"/recipes/{recipe_id}", token=token) == (200, {"discarded": True})
    assert [k for p in store.recipe_prefixes(recipe_id) for k in keys_in(env, p)] == []
    assert env[1].list_multipart_uploads(Bucket=BUCKET).get("Uploads", []) == []
    assert keys_in(env, "raw/") == [f"raw/{other_id}/part-01.webm"]  # another recipe is untouched
    left = env[0].query(KeyConditionExpression=boto3.dynamodb.conditions.Key("pk").eq(store.recipe_pk(recipe_id)))
    assert left["Items"] == []
    assert call(api, "GET", f"/recipes/{recipe_id}", token=token)[0] == 404


@pytest.mark.parametrize("status", ["processing", "published"])
def test_a_recipe_being_processed_or_published_is_not_discarded_here(env, status):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    env[0].update_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}, UpdateExpression="SET #s = :s",
                       ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": status})
    assert call(api, "DELETE", f"/recipes/{recipe_id}", token=token)[0] == 409


def test_nothing_secret_reaches_the_log(env, caplog):
    api = make_api(env)
    with caplog.at_level("INFO"):
        recipe_id, token = new_recipe(api, cook_id="cook-12345678")
        add_part(api, recipe_id, token)
        call(api, "GET", "/cooks/cook-12345678/kitchen-set")
    text = caplog.text
    assert token not in text and recipe_id not in text and "cook-12345678" not in text and "UploadId" not in text


# ---- her kitchen set, for the "set up first" check ----

def test_the_kitchen_set_route_gives_a_count_and_the_model_setting_and_nothing_else(env):
    api = make_api(env)
    assert call(api, "GET", "/cooks/cook-12345678/kitchen-set") == (200, {"utensil_count": 0, "model_setting": "on"})
    for utensil in ("a", "b"):
        env[0].put_item(Item={"pk": store.cook_pk("cook-12345678"), "sk": store.utensil_sk(utensil), "name": "badi katori"})
    env[0].put_item(Item={"pk": store.cook_pk("cook-12345678"), "sk": store.PROFILE_SK})
    assert call(api, "GET", "/cooks/cook-12345678/kitchen-set") == (200, {"utensil_count": 2, "model_setting": "on"})
    assert call(api, "GET", "/cooks/x/kitchen-set")[0] == 400


# ---- cutting a long upload ----

def silence(*pairs):
    return [(start * MINUTE, end * MINUTE) for start, end in pairs]


def test_a_short_recording_stays_one_piece():
    plans = ffmpeg.plan_pieces(9.5 * MINUTE, [])
    assert [(p.number, p.start, p.end, p.overlap_before) for p in plans] == [(1, 0.0, 9.5 * MINUTE, 0.0)]


def test_cuts_land_in_the_middle_of_the_longest_pause_between_eight_and_ten_minutes():
    plans = ffmpeg.plan_pieces(
        25 * MINUTE, silence((3, 3.5), (8.2, 8.4), (9.0, 9.8), (10.5, 11)) + silence((17.9, 18.1), (19, 19.4)))
    assert plans[0].end == pytest.approx(9.4 * MINUTE)  # the 0.8 minute pause, not the 0.2 one or the one at 3
    assert plans[1].start == pytest.approx(9.4 * MINUTE - ffmpeg.OVERLAP_SECONDS)
    assert plans[1].overlap_before == ffmpeg.OVERLAP_SECONDS


def test_with_no_pause_the_cut_is_at_ten_minutes():
    plans = ffmpeg.plan_pieces(25 * MINUTE, [])
    assert plans[0].end == 10 * MINUTE


@pytest.mark.parametrize("minutes", [10.2, 11, 12, 14.9, 15, 20, 31.3, 45, 59.9, 60])
def test_every_piece_is_five_to_ten_minutes_and_the_pieces_cover_everything(minutes):
    total = minutes * MINUTE
    plans = ffmpeg.plan_pieces(total, [])
    assert plans[0].start == 0 and plans[-1].end == total
    assert len(plans) <= ffmpeg.MAX_PIECES
    for earlier, later in itertools.pairwise(plans):
        assert later.start == pytest.approx(earlier.end - ffmpeg.OVERLAP_SECONDS)
    for plan in plans:
        length = plan.end - plan.start - plan.overlap_before  # what the piece adds
        assert 5 * MINUTE - 1 <= length <= 10 * MINUTE + 1, (minutes, plan)


def test_a_sixty_minute_recording_fits_in_the_nine_parts_the_line_numbers_allow():
    assert len(ffmpeg.plan_pieces(60 * MINUTE, [])) <= 9


def test_silence_lines_are_read_from_ffmpegs_text():
    text = """[silencedetect @ 0x1] silence_start: 12.5
[silencedetect @ 0x1] silence_end: 13.7 | silence_duration: 1.2
[silencedetect @ 0x1] silence_start: 99
"""
    assert ffmpeg.parse_silences(text, 100.0) == [(12.5, 13.7), (99.0, 100.0)]
    assert ffmpeg.parse_silences("nothing here", 100.0) == []
    assert ffmpeg.parse_silences("silence_start: -0.003\nsilence_end: 1", 5) == [(0.0, 1.0)]


def test_the_cut_command_takes_audio_only_between_the_two_times():
    plan = ffmpeg.PiecePlan(2, 597.0, 1200.0, 3.0)
    command = ffmpeg.piece_command("ffmpeg", "in.flac", "out.flac", plan)
    assert command[command.index("-ss") + 1] == "597.000" and command[command.index("-t") + 1] == "603.000"
    assert command[-1] == "out.flac"


# ---- the audio step for a whole upload ----

RECIPE = "b" * 32


def whole_event(whole=True, number=1, extension="mp4"):
    return {"part": {"recipe_id": RECIPE, "part_number": number, "whole": whole,
                     "raw_key": store.raw_part_key(RECIPE, number, extension)}}


def audio_for(env, seconds, pauses=()):
    table, s3 = env
    s3.put_object(Bucket=BUCKET, Key=store.raw_part_key(RECIPE, 1, "mp4"), Body=b"video bytes")
    table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1), "status": "processing"})
    cuts = []

    def extract(source, target):
        assert source.endswith(".mp4") and Path(source).read_bytes() == b"video bytes"
        Path(target).write_bytes(b"whole flac")
        return seconds

    def cut(source, target, plan):
        cuts.append(plan)
        Path(target).write_bytes(f"piece {plan.number}".encode())

    return Audio(table, s3, BUCKET, extract, lambda source, total: list(pauses), cut), cuts


def test_a_long_whole_upload_is_cut_into_pieces_that_become_parts(env):
    audio, cuts = audio_for(env, 25 * MINUTE + 0.4)
    out = audio.run(whole_event())
    assert [p["part"]["part_number"] for p in out["pieces"]] == [1, 2, 3] and len(cuts) == 3
    assert [p["audio"]["audio_key"] for p in out["pieces"]] == [store.audio_key(RECIPE, n) for n in (1, 2, 3)]
    assert env[1].get_object(Bucket=BUCKET, Key=store.audio_key(RECIPE, 2))["Body"].read() == b"piece 2"
    first, second = out["pieces"][0]["part"], out["pieces"][1]["part"]
    assert first["offset_seconds"] == 0 and first["overlap_before"] == 0
    assert second["overlap_before"] == ffmpeg.OVERLAP_SECONDS and second["sk"] == "PART#02"
    assert second["offset_seconds"] == pytest.approx(10 * MINUTE - ffmpeg.OVERLAP_SECONDS)
    assert (out["audio_key"], out["audio_seconds"]) == (store.audio_key(RECIPE, 1), out["pieces"][0]["audio"]["audio_seconds"])
    item = env[0].get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(3)})["Item"]
    assert item["status"] == "audio_ready" and item["piece_of_whole"] is True
    assert float(item["whole_seconds"]) == pytest.approx(25 * MINUTE + 0.4)


def test_a_whole_upload_of_ten_minutes_or_less_is_not_cut(env):
    audio, cuts = audio_for(env, 8 * MINUTE)
    out = audio.run(whole_event())
    assert len(out["pieces"]) == 1 and cuts == []
    assert env[1].get_object(Bucket=BUCKET, Key=store.audio_key(RECIPE, 1))["Body"].read() == b"whole flac"


def test_a_part_recorded_or_uploaded_in_order_is_never_cut_however_long(env):
    audio, cuts = audio_for(env, 14 * MINUTE)
    out = audio.run(whole_event(whole=False))
    assert len(out["pieces"]) == 1 and cuts == []


def test_a_whole_upload_over_sixty_minutes_is_refused_before_anything_is_stored(env):
    audio, _ = audio_for(env, 3601)
    with pytest.raises(ffmpeg.AudioError, match="over_60_minutes"):
        audio.run(whole_event())
    assert keys_in(env, "audio/") == []


# ---- the overlap is not heard twice ----

def word(text, start, end):
    return Word(text, start, end, 0.9)


def test_words_said_inside_the_overlap_are_dropped_from_the_later_piece():
    words = (word("namak", 0.2, 0.8), word("ek", 2.0, 2.9), word("chammach", 2.8, 3.6), word("daalo", 4.0, 4.5))
    kept = drop_words_in_overlap(words, 3.0)
    assert [w.text for w in kept] == ["chammach", "daalo"]  # one that runs across the end stays
    assert drop_words_in_overlap(words, 0.0) == words


# ---- Begin and the template ----

def test_begin_tells_the_pipeline_a_part_is_a_whole_upload(env):
    table, _ = env
    table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1), "status": "uploading", "whole": True})
    part = Begin(table).run({"key": store.raw_part_key(RECIPE, 1, "mov"), "execution_id": EXECUTION})
    assert part["whole"] is True and part["part_number"] == 1 and part["duplicate"] is False
    duplicate = Begin(table).run({"key": store.raw_part_key(RECIPE, 1, "mov"), "execution_id": EXECUTION + "2"})
    assert duplicate["duplicate"] is True and duplicate["whole"] is False


def test_the_api_can_do_what_discard_and_complete_need():
    template = Path(__file__).parent.parent.parent.joinpath("template.yaml").read_text(encoding="utf-8")
    api = template.split("ApiFunction:")[1].split("FunctionUrlConfig")[0]
    for permission in ("dynamodb:Query", "dynamodb:DeleteItem", "s3:DeleteObject", "s3:ListBucketMultipartUploads"):
        assert permission in api
    cors = template.split("FunctionUrlConfig")[1].split("AllowHeaders")[0]
    assert "GET" in cors and "DELETE" in cors


def test_the_audio_function_can_hold_a_long_upload():
    template = Path(__file__).parent.parent.parent.joinpath("template.yaml").read_text(encoding="utf-8")
    audio = template.split("AudioFunction:")[1].split("TranscribeLogGroup")[0]
    assert "Size: 10240" in audio and "Timeout: 900" in audio
    machine = json.loads((Path(__file__).parent.parent.parent / "backend/statemachines/part.asl.json").read_text(encoding="utf-8"))
    assert machine["States"]["PrepareAudio"]["TimeoutSeconds"] > 900


def test_a_token_is_still_hashed(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert meta_of(env, recipe_id)["token_hash"] == auth.hash_token(token)


# ---- a failed upload never traps her or touches parts already sent ----

def test_finish_waits_for_an_unsent_part_instead_of_leaving_it_behind(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    add_part(api, recipe_id, token)  # part 2 never finished
    assert call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)[1] == {"error": "part_not_uploaded"}
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)[0] == 200
    assert call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)[0] == 200


def test_discarding_an_unsent_part_leaves_the_sent_ones_exactly_as_they_were(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, minutes=9)
    upload_part(env, api, recipe_id, token, minutes=8)
    mark(env, recipe_id, 1, "checked")
    mark(env, recipe_id, 2, "checked")
    put_pipeline_leftovers(env, recipe_id, 1)
    before = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]
    add_part(api, recipe_id, token, minutes=7)  # part 3 fails to upload
    assert call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)[0] == 200
    after = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]
    assert after == before
    assert env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(2)}).get("Item")
    assert keys_in(env, "raw/") == [f"raw/{recipe_id}/part-01.webm", f"raw/{recipe_id}/part-02.webm"]
    assert keys_in(env, "stages/") and keys_in(env, "audio/")
    meta = meta_of(env, recipe_id)
    assert int(meta["part_count"]) == 2 and int(meta["total_seconds"]) == 17 * 60


def test_a_part_that_failed_to_upload_does_not_stop_a_sent_part_from_being_read_or_finished(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    add_part(api, recipe_id, token)
    _, state = call(api, "GET", f"/recipes/{recipe_id}", token=token)
    assert [(p["part_number"], p["upload_complete"]) for p in state["parts"]] == [(1, True), (2, False)]
    assert call(api, "POST", f"/recipes/{recipe_id}/parts/1/complete", {"etags": ["x"]}, token)[1]["already_complete"]


def test_resume_lists_what_s3_holds_and_gives_fresh_links_for_every_chunk(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, part = add_part(api, recipe_id, token, chunks=3)
    sent = env[1].upload_part(Bucket=BUCKET, Key=part["key"], UploadId=part["upload_id"], PartNumber=2, Body=b"x" * 5)
    status, answer = call(api, "POST", f"/recipes/{recipe_id}/parts/1/resume", {"chunks": 3}, token)
    assert status == 200
    assert answer["uploaded"] == [{"chunk": 2, "etag": sent["ETag"], "size": 5}]
    assert len(answer["upload_urls"]) == 3 and "partNumber=1" in answer["upload_urls"][0]
    assert "upload_id" not in json.dumps(answer)


def test_resume_of_an_upload_s3_no_longer_knows_says_so(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, part = add_part(api, recipe_id, token)
    env[1].abort_multipart_upload(Bucket=BUCKET, Key=part["key"], UploadId=part["upload_id"])
    assert call(api, "POST", f"/recipes/{recipe_id}/parts/1/resume", {"chunks": 1}, token)[1] == {"error": "upload_gone"}


def test_resume_needs_the_token_a_real_unfinished_part_and_a_chunk_count(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    add_part(api, recipe_id, token)
    path = f"/recipes/{recipe_id}/parts/1/resume"
    assert call(api, "POST", path, {"chunks": 1}, "wrong")[0] == 403
    assert call(api, "POST", path, {}, token)[1] == {"error": "invalid_chunks"}
    assert call(api, "POST", f"/recipes/{recipe_id}/parts/5/resume", {"chunks": 1}, token)[0] == 404
    upload_part(env, api, recipe_id, token)
    assert call(api, "POST", path, {"chunks": 1}, token)[0] == 200
    assert call(api, "POST", f"/recipes/{recipe_id}/parts/2/resume", {"chunks": 1}, token)[1] == {"error": "part_already_complete"}


# ---- a length the browser could not read: the audio step is the check ----

def test_the_audio_step_records_why_an_over_long_upload_failed_so_the_page_can_say_it(env):
    audio, _ = audio_for(env, 75 * MINUTE + 10)
    with pytest.raises(ffmpeg.AudioError, match="over_60_minutes"):
        audio.run(whole_event())
    item = env[0].get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)})["Item"]
    assert item["status"] == "failed" and item["failure_code"] == "over_60_minutes"
    assert int(item["failure_minutes"]) == 76
    assert keys_in(env, "audio/") == []  # nothing stored, nothing transcribed, nothing billed


def test_exactly_sixty_minutes_of_real_audio_is_fine(env):
    audio, _ = audio_for(env, 60 * MINUTE)
    assert len(audio.run(whole_event())["pieces"]) == 6
    item = env[0].get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(1)})["Item"]
    assert "failure_code" not in item


def test_the_state_route_gives_the_failure_code_and_minutes_and_no_secrets(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="whole", extension="mp4", minutes=60)
    env[0].update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)},
        UpdateExpression="SET #s = :s, failure_code = :c, failure_minutes = :m",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "failed", ":c": "over_60_minutes", ":m": 76},
    )
    _, state = call(api, "GET", f"/recipes/{recipe_id}", token=token)
    part = state["parts"][0]
    assert (part["status"], part["failure_code"], part["failure_minutes"]) == ("failed", "over_60_minutes", 76)
    assert "upload_id" not in json.dumps(state)


def test_an_unknown_length_upload_can_claim_the_whole_cap_and_no_more(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert add_part(api, recipe_id, token, kind="whole", extension="mp3", minutes=60)[0] == 201  # claim of all the room
    other, other_token = new_recipe(api)
    add_part(api, other, other_token, kind="uploaded_part", extension="mp3", minutes=13)
    assert add_part(api, other, other_token, kind="uploaded_part", extension="mp3", minutes=47)[0] == 201
    assert add_part(api, other, other_token, kind="uploaded_part", extension="mp3", minutes=1)[1] == {"error": "over_60_minutes"}


# ---- the real length replaces the claimed one as soon as the audio is measured ----

def run_audio_after_upload(env, api, recipe_id, real_seconds, extension="mp3"):
    """Begin claims the part, then the audio step measures it (fake ffmpeg)."""
    table, s3 = env
    part = Begin(table).run({"key": store.raw_part_key(recipe_id, 1, extension), "execution_id": EXECUTION})
    s3.put_object(Bucket=BUCKET, Key=part["raw_key"], Body=b"video bytes")

    def extract(source, target):
        Path(target).write_bytes(b"flac")
        return real_seconds

    return Audio(table, s3, BUCKET, extract).run({"part": part})


def test_an_unreadable_ten_minute_upload_leaves_fifty_minutes_of_room_after_the_audio_step(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)  # claims all the room
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=1)[1] == {"error": "over_60_minutes"}
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)
    assert int(meta_of(env, recipe_id)["total_seconds"]) == 10 * 60
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=50)[0] == 201
    assert add_part(api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=1)[1] == {"error": "over_60_minutes"}


def test_the_part_item_keeps_the_real_seconds_so_discarding_gives_back_the_right_amount(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE + 0.4)
    item = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]
    assert int(item["seconds"]) == 601
    mark(env, recipe_id, 1, "checked")
    call(api, "DELETE", f"/recipes/{recipe_id}/parts/last", token=token)
    assert int(meta_of(env, recipe_id)["total_seconds"]) == 0


def test_a_retried_audio_step_does_not_count_the_length_twice(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)
    assert int(meta_of(env, recipe_id)["total_seconds"]) == 600


def test_a_known_length_that_was_right_changes_nothing_and_a_longer_real_one_is_taken(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=10)
    run_audio_after_upload(env, api, recipe_id, 12 * MINUTE)  # the browser said 10, it is 12
    assert int(meta_of(env, recipe_id)["total_seconds"]) == 12 * 60


def test_a_part_that_failed_the_cap_keeps_its_claim_for_the_user_to_discard(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)
    with pytest.raises(ffmpeg.AudioError):
        run_audio_after_upload(env, api, recipe_id, 75 * MINUTE)
    assert int(meta_of(env, recipe_id)["total_seconds"]) == 3600


# ---- the daily count is corrected too ----

def used_today(env, cook_id, day):
    item = env[0].get_item(Key={"pk": store.cook_pk(cook_id), "sk": store.usage_sk(day)}).get("Item")
    return int(item["seconds_used"]) if item else 0


def test_an_unreadable_upload_does_not_use_up_the_daily_limit(env):
    api = make_api(env)  # 120 minutes a day
    recipe_id, token = new_recipe(api, cook_id="cook-12345678")
    day = datetime.now(UTC).date().isoformat()
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)
    assert used_today(env, "cook-12345678", day) == 3600
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)
    assert used_today(env, "cook-12345678", day) == 600
    second, second_token = new_recipe(api, cook_id="cook-12345678")  # another recipe of hers, same day
    assert add_part(api, second, second_token, kind="uploaded_part", extension="mp3", minutes=60)[0] == 201
    third, third_token = new_recipe(api, cook_id="cook-12345678")
    assert add_part(api, third, third_token, kind="uploaded_part", extension="mp3", minutes=51)[0] == 429  # 10+60+51 > 120


def test_the_daily_count_is_corrected_once_and_for_the_day_it_was_charged(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api, cook_id="cook-12345678")
    day = datetime.now(UTC).date().isoformat()
    upload_part(env, api, recipe_id, token, kind="uploaded_part", extension="mp3", minutes=60)
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)
    run_audio_after_upload(env, api, recipe_id, 10 * MINUTE)  # a retried step
    assert used_today(env, "cook-12345678", day) == 600
    item = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(1)})["Item"]
    assert item["usage_day"] == day and item["cook_id"] == "cook-12345678"


# ---- Finish after S09's split, and taking Finish back (S10 build step 1) ----

def split_a_whole_upload(env, api, recipe_id, token, seconds=25 * MINUTE):
    """Upload, Begin and the audio step with a fake ffmpeg, as the pipeline runs them."""
    table, s3 = env
    upload_part(env, api, recipe_id, token, kind="whole", extension="mp4", minutes=25)
    part = Begin(table).run({"key": store.raw_part_key(recipe_id, 1, "mp4"), "execution_id": EXECUTION})

    def extract(source, target):
        Path(target).write_bytes(b"flac")
        return seconds

    def cut(source, target, plan):
        Path(target).write_bytes(b"piece")

    return Audio(table, s3, BUCKET, extract, lambda source, total: [], cut).run({"part": part})


def test_finish_is_accepted_after_a_whole_upload_was_split(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    assert len(split_a_whole_upload(env, api, recipe_id, token)["pieces"]) == 3
    _, state = call(api, "GET", f"/recipes/{recipe_id}", token=token)
    assert [part["upload_complete"] for part in state["parts"]] == [True, True, True]
    status, answer = call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)
    assert (status, answer["finish_requested"]) == (200, True), answer


def test_a_split_that_breaks_half_way_leaves_no_piece_waiting_for_ever(env):
    table, _ = env
    audio, _ = audio_for(env, 25 * MINUTE)
    whole_cut = audio.cut

    def cut(source, target, plan):
        if plan.number == 3:
            raise ffmpeg.AudioError("disk full")
        whole_cut(source, target, plan)

    audio.cut = cut
    with pytest.raises(ffmpeg.AudioError):
        audio.run(whole_event())
    # Part 1 is marked failed by the state machine. A part 2 "audio_ready" would never end.
    assert "Item" not in table.get_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.part_sk(2)})


def test_going_on_with_the_recording_takes_finish_back(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    path = f"/recipes/{recipe_id}/finish"
    call(api, "POST", path, token=token)
    assert call(api, "DELETE", path, token="wrong")[0] == 403
    assert meta_of(env, recipe_id)["finish_requested"] is True
    assert call(api, "DELETE", path, token=token) == (200, {"finish_requested": False})
    assert meta_of(env, recipe_id)["finish_requested"] is False
    assert call(api, "DELETE", path, token=token)[0] == 200  # nothing to take back is fine


def test_finish_cannot_be_taken_back_once_the_recipe_is_being_made(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)
    set_recipe_status(env, recipe_id, "processing")
    assert call(api, "DELETE", f"/recipes/{recipe_id}/finish", token=token) == (409, {"error": "recipe_not_recording"})
    assert meta_of(env, recipe_id)["finish_requested"] is True


def test_adding_a_part_takes_finish_back_in_the_same_write(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)
    assert add_part(api, recipe_id, token)[0] == 201
    assert meta_of(env, recipe_id)["finish_requested"] is False


def test_a_refused_part_does_not_take_finish_back(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    call(api, "POST", f"/recipes/{recipe_id}/finish", token=token)
    api.settings.daily_seconds_per_cook = 60  # refused after the recipe's own minutes were taken
    assert add_part(api, recipe_id, token)[0] == 429
    assert meta_of(env, recipe_id)["finish_requested"] is True


def set_recipe_status(env, recipe_id, status):
    env[0].update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}, UpdateExpression="SET #s = :s",
        ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": status})


@pytest.mark.parametrize("status", ["recording", "processing", "review"])
def test_a_repeated_finish_is_a_yes_with_the_status_not_an_error(env, status):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    upload_part(env, api, recipe_id, token)
    path = f"/recipes/{recipe_id}/finish"
    assert call(api, "POST", path, token=token) == (200, {"finish_requested": True, "status": "recording"})
    set_recipe_status(env, recipe_id, status)  # the first answer was lost on the way to her phone
    assert call(api, "POST", path, token=token) == (200, {"finish_requested": True, "status": status})
    assert call(api, "POST", path, token="wrong")[0] == 403
