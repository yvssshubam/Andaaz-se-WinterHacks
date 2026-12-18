import json
import logging
from datetime import UTC, datetime

import boto3
import pytest
from andaaz import auth, store
from functions.api.app import MAX_RECIPE_SECONDS, Api, Settings
from moto import mock_aws

REGION = "ap-southeast-2"
BUCKET = "media-test"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        db = boto3.resource("dynamodb", region_name=REGION)
        table = db.create_table(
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


def make_api(env, daily_minutes=120, now=None):
    table, s3 = env
    settings = Settings("t", BUCKET, daily_seconds_per_cook=daily_minutes * 60)
    return Api(table, s3, settings, now=now)


def call(api, method, path, body=None, token=None):
    event = {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "headers": {"x-edit-token": token} if token else {},
        "body": json.dumps(body) if body is not None else None,
    }
    response = api.handle(event)
    return response["statusCode"], json.loads(response["body"])


def new_recipe(api, cook_id=None):
    status, body = call(api, "POST", "/recipes", {"cook_id": cook_id} if cook_id else {})
    assert status == 201
    return body["recipe_id"], body["edit_token"]


def test_create_recipe_stores_only_token_hash(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    item = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": "META"})["Item"]
    assert item["status"] == "recording"
    assert item["token_hash"] == auth.hash_token(token)
    assert token not in json.dumps(item, default=str)
    assert item["gsi1pk"].startswith("COOK#")


def test_write_without_or_with_wrong_token_is_refused(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    path = f"/recipes/{recipe_id}/parts"
    assert call(api, "POST", path, {"minutes": 5})[0] == 403
    assert call(api, "POST", path, {"minutes": 5}, token="wrong")[0] == 403
    assert call(api, "POST", path, {"minutes": 5}, token=token)[0] == 201


def test_unknown_recipe_and_bad_id(env):
    api = make_api(env)
    assert call(api, "POST", f"/recipes/{'a' * 32}/parts", {"minutes": 1}, token="x")[0] == 404
    assert call(api, "POST", "/recipes/not-an-id/parts", {"minutes": 1}, token="x")[0] == 404
    assert call(api, "GET", "/recipes")[0] == 404


def test_part_numbers_are_server_assigned_in_order(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    path = f"/recipes/{recipe_id}/parts"
    numbers = []
    for _ in range(3):
        # a client-chosen part_number must be ignored
        status, body = call(api, "POST", path, {"minutes": 10, "part_number": 9}, token=token)
        assert status == 201
        numbers.append(body["part_number"])
    assert numbers == [1, 2, 3]
    assert body["key"] == f"raw/{recipe_id}/part-03.webm"
    item = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(3)})["Item"]
    assert item["status"] == "uploading"


def test_presigned_links_expire_in_15_minutes_and_match_chunks(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, body = call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": 9, "chunks": 4}, token=token)
    assert body["expires_in"] == 900
    assert len(body["upload_urls"]) == 4
    assert all("X-Amz-Expires=900" in url or "Expires=" in url for url in body["upload_urls"])
    assert all("partNumber=" in url for url in body["upload_urls"])


def test_60_minute_cap_is_exact(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    path = f"/recipes/{recipe_id}/parts"
    for _ in range(5):
        assert call(api, "POST", path, {"minutes": 10}, token=token)[0] == 201
    assert call(api, "POST", path, {"minutes": 10}, token=token)[0] == 201  # exactly 60
    status, body = call(api, "POST", path, {"minutes": 0.1}, token=token)
    assert (status, body["error"]) == (422, "over_60_minutes")
    meta = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": "META"})["Item"]
    assert int(meta["total_seconds"]) == MAX_RECIPE_SECONDS
    assert int(meta["part_count"]) == 6


def test_single_part_over_60_minutes_refused(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    status, _ = call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": 61}, token=token)
    assert status == 422


@pytest.mark.parametrize("minutes", [None, 0, -3, "5", True, float("inf")])
def test_bad_minutes_refused(env, minutes):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    status, _ = call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": minutes}, token=token)
    assert status == 400


def test_daily_limit_per_cook_and_released_recipe_minutes(env):
    api = make_api(env, daily_minutes=15)
    cook = "cook-abcdefgh"
    recipe_id, token = new_recipe(api, cook)
    path = f"/recipes/{recipe_id}/parts"
    assert call(api, "POST", path, {"minutes": 10}, token=token)[0] == 201
    status, body = call(api, "POST", path, {"minutes": 10}, token=token)
    assert (status, body["error"]) == (429, "daily_minutes_limit")
    meta = env[0].get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": "META"})["Item"]
    assert int(meta["total_seconds"]) == 600  # refused part's minutes were given back
    assert int(meta["part_count"]) == 2  # the number is burned, which is harmless
    # another cook is not affected
    other_id, other_token = new_recipe(api, "other-cook-1")
    assert call(api, "POST", f"/recipes/{other_id}/parts", {"minutes": 10}, token=other_token)[0] == 201


def test_daily_limit_resets_next_day(env):
    clock = {"now": datetime(2026, 12, 17, 10, tzinfo=UTC)}
    api = make_api(env, daily_minutes=10, now=lambda: clock["now"])
    recipe_id, token = new_recipe(api, "cook-abcdefgh")
    path = f"/recipes/{recipe_id}/parts"
    assert call(api, "POST", path, {"minutes": 10}, token=token)[0] == 201
    assert call(api, "POST", path, {"minutes": 1}, token=token)[0] == 429
    clock["now"] = datetime(2026, 12, 18, 0, 1, tzinfo=UTC)
    assert call(api, "POST", path, {"minutes": 1}, token=token)[0] == 201


def test_part_refused_when_recipe_not_recording(env):
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    env[0].update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": "META"},
        UpdateExpression="SET #s = :p",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":p": "processing"},
    )
    status, _ = call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": 1}, token=token)
    assert status == 409


def test_invalid_cook_id_and_json(env):
    api = make_api(env)
    assert call(api, "POST", "/recipes", {"cook_id": "../x"})[0] == 400
    event = {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/recipes", "body": "{nope"}
    assert api.handle(event)["statusCode"] == 400


def test_token_and_presigned_urls_never_logged(env, caplog):
    caplog.set_level(logging.INFO)  # the level the Lambda runs at; botocore DEBUG would log signatures
    api = make_api(env)
    recipe_id, token = new_recipe(api)
    _, body = call(api, "POST", f"/recipes/{recipe_id}/parts", {"minutes": 1}, token=token)
    logs = caplog.text
    assert token not in logs
    assert auth.hash_token(token) not in logs
    assert body["upload_id"] not in logs
    assert body["upload_urls"][0] not in logs
    assert "X-Amz-Signature" not in logs


def test_presigned_upload_links_are_sigv4_on_the_regional_host(env):
    from urllib.parse import urlparse

    from functions.api.app import build_s3_client

    url = build_s3_client().generate_presigned_url(
        "upload_part",
        Params={"Bucket": BUCKET, "Key": "raw/x/part-01.webm", "UploadId": "u", "PartNumber": 1},
        ExpiresIn=900,
    )
    assert urlparse(url).netloc == f"{BUCKET}.s3.{REGION}.amazonaws.com"
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in url and "Signature=" in url
