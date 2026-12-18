"""API Lambda behind a function URL.

Routes:
  POST /recipes               create a recipe, return its edit token once
  POST /recipes/{id}/parts    reserve the next part number, return presigned multipart links

Security notes:
  - The function URL has no IAM auth. The edit token is the access control.
  - Only the token's SHA-256 hash is stored. Tokens, hashes, upload ids and presigned
    links are never written to logs. Log lines carry the route and status only.
"""

import json
import logging
import math
import os
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

import boto3
from andaaz import auth, store
from botocore.config import Config
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_RECIPE_SECONDS = 60 * 60
PRESIGN_SECONDS = 15 * 60
MAX_CHUNKS_PER_PART = 200
COOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
RECIPE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
TOKEN_HEADER = "x-edit-token"


@dataclass
class Settings:
    table_name: str
    media_bucket: str
    daily_seconds_per_cook: int = 120 * 60


class ApiError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body),
    }


def _read_json(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ApiError(400, "invalid_json")
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json")
    return data


def _seconds_from_minutes(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ApiError(400, "minutes_required")
    if not math.isfinite(value) or value <= 0:
        raise ApiError(400, "minutes_must_be_positive")
    return max(1, math.ceil(value * 60))


class Api:
    def __init__(self, table, s3, settings: Settings, now=None):
        self.table = table
        self.s3 = s3
        self.settings = settings
        self._now = now or (lambda: datetime.now(UTC))

    def handle(self, event: dict) -> dict:
        http = event.get("requestContext", {}).get("http", {})
        method = http.get("method", "")
        path = event.get("rawPath", "")
        try:
            response = self._route(method, path, event)
        except ApiError as err:
            response = _response(err.status, {"error": err.code})
        log.info("%s %s -> %s", method, "parts" if path.endswith("/parts") else "other", response["statusCode"])
        return response

    def _route(self, method: str, path: str, event: dict) -> dict:
        if method == "POST" and path == "/recipes":
            return self.create_recipe(_read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/parts", path)
        if match and method == "POST":
            token = (event.get("headers") or {}).get(TOKEN_HEADER)
            return self.create_part(match.group(1), token, _read_json(event))
        raise ApiError(404, "not_found")

    def create_recipe(self, body: dict) -> dict:
        cook_id = body.get("cook_id") or secrets.token_hex(16)
        if not isinstance(cook_id, str) or not COOK_ID_PATTERN.match(cook_id):
            raise ApiError(400, "invalid_cook_id")
        recipe_id = secrets.token_hex(16)
        token = auth.new_token()
        created_at = self._now().isoformat()
        self.table.put_item(
            Item={
                "pk": store.recipe_pk(recipe_id),
                "sk": store.META_SK,
                "status": "recording",
                "cook_id": cook_id,
                "token_hash": auth.hash_token(token),
                "part_count": 0,
                "total_seconds": 0,
                "finish_requested": False,
                "edited": False,
                "created_at": created_at,
                "gsi1pk": store.cook_pk(cook_id),
                "gsi1sk": created_at,
            },
            ConditionExpression="attribute_not_exists(pk)",
        )
        return _response(201, {"recipe_id": recipe_id, "cook_id": cook_id, "edit_token": token})

    def create_part(self, recipe_id: str, token: str | None, body: dict) -> dict:
        if not RECIPE_ID_PATTERN.match(recipe_id):
            raise ApiError(404, "recipe_not_found")
        meta = self._load_meta(recipe_id)
        if not auth.token_matches(token, meta["token_hash"]):
            raise ApiError(403, "bad_token")
        if meta["status"] != "recording":
            raise ApiError(409, "recipe_not_recording")

        seconds = _seconds_from_minutes(body.get("minutes"))
        chunks = body.get("chunks", 1)
        if isinstance(chunks, bool) or not isinstance(chunks, int) or not 1 <= chunks <= MAX_CHUNKS_PER_PART:
            raise ApiError(400, "invalid_chunks")
        if int(meta["total_seconds"]) + seconds > MAX_RECIPE_SECONDS:
            raise ApiError(422, "over_60_minutes")

        part_number = self._reserve_recipe_seconds(recipe_id, meta["token_hash"], seconds)
        try:
            self._reserve_daily_seconds(meta["cook_id"], seconds)
        except ApiError:
            self._release_recipe_seconds(recipe_id, seconds)
            raise

        key = store.raw_part_key(recipe_id, part_number)
        upload = self.s3.create_multipart_upload(
            Bucket=self.settings.media_bucket, Key=key, ContentType="video/webm"
        )
        upload_id = upload["UploadId"]
        urls = [
            self.s3.generate_presigned_url(
                "upload_part",
                Params={
                    "Bucket": self.settings.media_bucket,
                    "Key": key,
                    "UploadId": upload_id,
                    "PartNumber": number,
                },
                ExpiresIn=PRESIGN_SECONDS,
            )
            for number in range(1, chunks + 1)
        ]
        self.table.put_item(
            Item={
                "pk": store.recipe_pk(recipe_id),
                "sk": store.part_sk(part_number),
                "status": "uploading",
                "s3_key": key,
                "seconds": seconds,
                "upload_id": upload_id,
            }
        )
        return _response(
            201,
            {
                "part_number": part_number,
                "key": key,
                "upload_id": upload_id,
                "upload_urls": urls,
                "expires_in": PRESIGN_SECONDS,
            },
        )

    def _load_meta(self, recipe_id: str) -> dict:
        item = self.table.get_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}, ConsistentRead=True
        ).get("Item")
        if not item:
            raise ApiError(404, "recipe_not_found")
        return item

    def _reserve_recipe_seconds(self, recipe_id: str, token_hash: str, seconds: int) -> int:
        """Atomically take the next part number and the minutes. The token, status and 60 minute
        cap are re-checked inside the same write so two parallel calls cannot both slip through."""
        try:
            result = self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET part_count = part_count + :one, total_seconds = total_seconds + :s",
                ConditionExpression=(
                    "token_hash = :h AND #status = :recording AND total_seconds <= :room"
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":one": 1,
                    ":s": seconds,
                    ":h": token_hash,
                    ":recording": "recording",
                    ":room": MAX_RECIPE_SECONDS - seconds,
                },
                ReturnValues="UPDATED_NEW",
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(422, "over_60_minutes_or_changed")
            raise
        return int(result["Attributes"]["part_count"])

    def _release_recipe_seconds(self, recipe_id: str, seconds: int) -> None:
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
            UpdateExpression="SET total_seconds = total_seconds - :s",
            ExpressionAttributeValues={":s": seconds},
        )

    def _reserve_daily_seconds(self, cook_id: str, seconds: int) -> None:
        day = self._now().date().isoformat()
        try:
            self.table.update_item(
                Key={"pk": store.cook_pk(cook_id), "sk": store.usage_sk(day)},
                UpdateExpression="ADD seconds_used :s",
                ConditionExpression="attribute_not_exists(seconds_used) OR seconds_used <= :room",
                ExpressionAttributeValues={
                    ":s": seconds,
                    ":room": self.settings.daily_seconds_per_cook - seconds,
                },
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(429, "daily_minutes_limit")
            raise


def build_s3_client():
    """Presigned links must be SigV4 on the regional host. The default signs with the old
    SigV2 against s3.amazonaws.com, which S3 answers with a 307 redirect that a browser
    upload cannot follow. SigV4 alone still names the global host; "virtual" fixes that."""
    return boto3.client(
        "s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
    )


_api: Api | None = None


def handler(event, context):
    global _api
    if _api is None:
        settings = Settings(
            table_name=os.environ["TABLE_NAME"],
            media_bucket=os.environ["MEDIA_BUCKET"],
            daily_seconds_per_cook=int(os.environ.get("DAILY_MINUTES_PER_COOK", "120")) * 60,
        )
        table = boto3.resource("dynamodb").Table(settings.table_name)
        _api = Api(table, build_s3_client(), settings)
    return _api.handle(event)
