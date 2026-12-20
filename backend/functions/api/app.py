"""API Lambda behind a function URL.

Routes (every one except the first and the kitchen-set count needs the edit token):
  POST   /recipes                          create a recipe, return its edit token once
  GET    /recipes/{id}                     status, parts and minutes (resume, polling)
  DELETE /recipes/{id}                     discard the recording and everything made from it
  POST   /recipes/{id}/parts               reserve the next part number, return presigned multipart links
  POST   /recipes/{id}/parts/{n}/resume    what S3 already holds of an unfinished upload, plus fresh links
  POST   /recipes/{id}/parts/{n}/complete  finish the multipart upload, which starts the part pipeline
  DELETE /recipes/{id}/parts/last          discard the last part (a whole upload: all of its pieces)
  POST   /recipes/{id}/parts/{n}/retry     try a failed part again from its saved audio (at most twice)
  POST   /recipes/{id}/parts/{n}/leave-out go on without a failed part
  POST   /recipes/{id}/finish              she tapped Finish: the recipe is made once every part is read
  DELETE /recipes/{id}/finish              she goes on recording, so the tap no longer counts
  POST   /recipes/{id}/answers             one answer on the review page: a tap, a typed answer or a skip
  GET    /recipes/{id}/review              everything the review screen shows: questions, tips, names, her unplaced lines
  POST   /recipes/{id}/names               her English for a name the table does not know (saved to her dictionary)
  POST   /recipes/{id}/publish             she taps Publish: refused while any check fails or a question she was asked is open
  GET    /cooks/{id}/kitchen-set           how many utensils she has set up (a count, nothing else)

Her kitchen and dictionary (S12a). They come before her first recipe, so they use a cook token of
her own: POST /cooks/{id}/claim hands it out once, and every route below needs it in x-edit-token.
  POST   /cooks/{id}/claim                       the cook token, shown once
  GET    /cooks/{id}/utensils                    her utensils, with every size in its state, and her links
  POST   /cooks/{id}/utensils                    add one: kind, her names
  POST   /cooks/{id}/utensils/{uid}              change its names (or its kind, while it has no size)
  DELETE /cooks/{id}/utensils/{uid}              remove it
  POST   /cooks/{id}/utensils/{uid}/size         the AR capture's result: becomes Approximate, a range
  POST   /cooks/{id}/utensils/{uid}/weighed      one katori filled level, weighed (food, grams)
  POST   /cooks/{id}/utensils/{uid}/photo        a link to PUT its picture to
  POST   /cooks/{id}/utensils/{uid}/photo/done   the picture has arrived
  GET    /cooks/{id}/dictionary                  her words for ingredients
  POST   /cooks/{id}/dictionary                  save one: word, means
  POST   /cooks/{id}/dictionary/forget           remove one: word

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
from andaaz import (
    answers,
    auth,
    kitchen_api,
    model_use,
    review_screen,
    review_store,
    stages,
    store,
)
from andaaz.cook_memory import read_memory
from andaaz.finishing import (
    FinishNotStarted,
    FinishStarter,
    Outcome,
    part_number_of,
    part_status,
    pieces_cover_the_recording,
    recipe_status,
)
from andaaz.partretry import CannotRetry, PartRetrier, retries_left
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_RECIPE_SECONDS = 60 * 60
PRESIGN_SECONDS = 15 * 60
MAX_CHUNKS_PER_PART = 200
MAX_RECORDED_PART_SECONDS = 15 * 60  # the app's soft cap is about 12 minutes
MAX_SERVINGS_ANSWER = 100
LONGEST_TITLE = 100
PART_KINDS = ("recorded", "uploaded_part", "whole")
# A part in these states is finished or never started, so discarding it cannot race the pipeline.
DISCARDABLE_PART_STATES = ("checked", "failed")
COOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
RECIPE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
TOKEN_HEADER = "x-edit-token"


@dataclass
class Settings:
    table_name: str
    media_bucket: str
    daily_seconds_per_cook: int = 120 * 60
    model_setting: str = model_use.ON  # on, off; "on" whenever it is not known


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


def _iso_time(value) -> str:
    """A recording time from the browser (a file's last-modified time). Kept only to compare
    parts, so anything that is not an ISO time is refused."""
    try:
        return datetime.fromisoformat(value).astimezone(UTC).isoformat()
    except (ValueError, AttributeError):
        raise ApiError(400, "invalid_recorded_at")


def _route_name(path: str) -> str:
    """Only the kind of route goes in the log: the path holds recipe and cook ids."""
    if path.startswith("/cooks/"):
        return next((word for word in ("kitchen-set", "claim", "dictionary", "forget", "size", "weighed",
                                       "done", "photo", "utensils") if word in path.split("/")), "other")
    for word in ("kitchen-set", "resume", "complete", "last", "retry", "leave-out", "finish", "answers", "parts"):
        if path.endswith(word):
            return word
    return "recipe" if path.startswith("/recipes") else "other"


def _seconds_from_minutes(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ApiError(400, "minutes_required")
    if not math.isfinite(value) or value <= 0:
        raise ApiError(400, "minutes_must_be_positive")
    return max(1, math.ceil(value * 60))


class Api:
    def __init__(self, table, s3, settings: Settings, now=None,
                 finish: FinishStarter | None = None, retrier: PartRetrier | None = None, start_agent=None):
        """start_agent: called with a recipe id after an answer is saved. It only starts the run."""
        self.table = table
        self.s3 = s3
        self.settings = settings
        self.finish_starter = finish
        self.retrier = retrier
        self.start_agent = start_agent
        self._now = now or (lambda: datetime.now(UTC))

    def handle(self, event: dict) -> dict:
        http = event.get("requestContext", {}).get("http", {})
        method = http.get("method", "")
        path = event.get("rawPath", "")
        try:
            response = self._route(method, path, event)
        except ApiError as err:
            response = _response(err.status, {"error": err.code})
        log.info("%s %s -> %s", method, _route_name(path), response["statusCode"])
        return response

    def _route(self, method: str, path: str, event: dict) -> dict:
        token = (event.get("headers") or {}).get(TOKEN_HEADER)
        if method == "POST" and path == "/recipes":
            return self.create_recipe(_read_json(event))
        match = re.fullmatch(r"/cooks/([^/]+)/kitchen-set", path)
        if match and method == "GET":
            return self.kitchen_set(match.group(1))
        if path.startswith("/cooks/"):
            return self._cook_route(method, path, token, event)
        match = re.fullmatch(r"/recipes/([^/]+)", path)
        if match and method == "GET":
            return self.recipe_state(match.group(1), token)
        if match and method == "DELETE":
            return self.discard_recipe(match.group(1), token)
        match = re.fullmatch(r"/recipes/([^/]+)/parts", path)
        if match and method == "POST":
            return self.create_part(match.group(1), token, _read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/parts/(\d{1,2})/resume", path)
        if match and method == "POST":
            return self.resume_part(match.group(1), token, int(match.group(2)), _read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/parts/(\d{1,2})/complete", path)
        if match and method == "POST":
            return self.complete_part(match.group(1), token, int(match.group(2)), _read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/parts/last", path)
        if match and method == "DELETE":
            return self.discard_last_part(match.group(1), token)
        match = re.fullmatch(r"/recipes/([^/]+)/parts/(\d{1,2})/(retry|leave-out)", path)
        if match and method == "POST":
            route = self.retry_part if match.group(3) == "retry" else self.leave_out_part
            return route(match.group(1), token, int(match.group(2)))
        match = re.fullmatch(r"/recipes/([^/]+)/finish", path)
        if match and method == "POST":
            return self.finish(match.group(1), token)
        if match and method == "DELETE":
            return self.take_back_finish(match.group(1), token)
        match = re.fullmatch(r"/recipes/([^/]+)/answers", path)
        if match and method == "POST":
            return self.answer(match.group(1), token, _read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/review", path)
        if match and method == "GET":
            return self.review(match.group(1), token)
        match = re.fullmatch(r"/recipes/([^/]+)/names", path)
        if match and method == "POST":
            return self.save_name(match.group(1), token, _read_json(event))
        match = re.fullmatch(r"/recipes/([^/]+)/publish", path)
        if match and method == "POST":
            return self.publish(match.group(1), token)
        match = re.fullmatch(r"/recipes/([^/]+)/english-title", path)
        if match and method == "POST":
            return self.save_english_title(match.group(1), token, _read_json(event))
        raise ApiError(404, "not_found")

    def _cook_route(self, method: str, path: str, token: str | None, event: dict) -> dict:
        match = re.fullmatch(r"/cooks/([^/]+)/(claim|utensils|dictionary|dictionary/forget)", path)
        match_one = re.fullmatch(r"/cooks/([^/]+)/utensils/([^/]+)(?:/(size|weighed|photo|photo/done))?", path)
        if not (match or match_one):
            raise ApiError(404, "not_found")
        cook_id = (match or match_one).group(1)
        if not COOK_ID_PATTERN.match(cook_id):
            raise ApiError(400, "invalid_cook_id")
        try:
            if match and match.group(2) == "claim" and method == "POST":
                return _response(201, {"cook_token": kitchen_api.claim_cook(self.table, cook_id, self._now().isoformat())})
            kitchen_api.require_cook(self.table, cook_id, token)
            if match:
                return self._kitchen_and_words(method, match.group(2), cook_id, event)
            return self._one_utensil(method, cook_id, match_one.group(2), match_one.group(3), event)
        except kitchen_api.Refused as refused:
            raise ApiError(refused.status, refused.code) from refused

    def _kitchen_and_words(self, method: str, what: str, cook_id: str, event: dict) -> dict:
        now = self._now().isoformat()
        if what == "utensils" and method == "GET":
            memory = read_memory(self.table, cook_id)
            return _response(200, {"utensils": [kitchen_api.utensil_to_plain(u)
                                                for u in kitchen_api.list_utensils(self.table, cook_id)],
                                   "links": kitchen_api.link_states(memory)})
        if what == "utensils" and method == "POST":
            made = kitchen_api.add_utensil(self.table, cook_id, _read_json(event), now)
            return _response(201, kitchen_api.utensil_to_plain(made))
        if what == "dictionary" and method == "GET":
            return _response(200, {"words": kitchen_api.list_dictionary(self.table, cook_id)})
        if what == "dictionary" and method == "POST":
            return _response(200, kitchen_api.save_word(self.table, cook_id, _read_json(event), now))
        if what == "dictionary/forget" and method == "POST":
            kitchen_api.forget_word(self.table, cook_id, _read_json(event).get("word"))
            return _response(200, {"forgotten": True})
        raise ApiError(404, "not_found")

    def _one_utensil(self, method: str, cook_id: str, utensil_id: str, part: str | None, event: dict) -> dict:
        table, bucket = self.table, self.settings.media_bucket
        if part is None and method == "DELETE":
            photo = kitchen_api.remove_utensil(table, cook_id, utensil_id)
            if photo:
                self.s3.delete_object(Bucket=bucket, Key=photo)
            return _response(200, {"removed": True})
        if method != "POST":
            raise ApiError(404, "not_found")
        body = _read_json(event)
        if part is None:
            done = kitchen_api.change_utensil(table, cook_id, utensil_id, body)
        elif part == "size":
            done = kitchen_api.set_ar_size(table, cook_id, utensil_id, body)
        elif part == "weighed":
            done = kitchen_api.weigh_one(table, cook_id, utensil_id, body)
        elif part == "photo":
            return _response(200, kitchen_api.photo_upload(table, self.s3, bucket, cook_id, utensil_id))
        else:
            done = kitchen_api.photo_done(table, self.s3, bucket, cook_id, utensil_id, body.get("key"))
        return _response(200, kitchen_api.utensil_to_plain(done))

    def create_recipe(self, body: dict) -> dict:
        cook_id = body.get("cook_id") or secrets.token_hex(16)
        if not isinstance(cook_id, str) or not COOK_ID_PATTERN.match(cook_id):
            raise ApiError(400, "invalid_cook_id")
        edited = body.get("edited", False)
        if not isinstance(edited, bool):
            raise ApiError(400, "invalid_edited")
        servings = body.get("servings_answer")
        if servings is not None and (
            isinstance(servings, bool) or not isinstance(servings, int) or not 1 <= servings <= MAX_SERVINGS_ANSWER
        ):
            raise ApiError(400, "invalid_servings")
        recipe_id = secrets.token_hex(16)
        token = auth.new_token()
        created_at = self._now().isoformat()
        item = {
            "pk": store.recipe_pk(recipe_id),
            "sk": store.META_SK,
            "status": "recording",
            "cook_id": cook_id,
            "token_hash": auth.hash_token(token),
            "part_count": 0,
            "total_seconds": 0,
            "finish_requested": False,
            "edited": edited,  # an edited recording gets no durations (S10, S16)
            "created_at": created_at,
            "gsi1pk": store.cook_pk(cook_id),
            "gsi1sk": created_at,
        }
        if servings is not None:
            item["servings_answer"] = servings  # her own answer to "for how many people?"
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
        return _response(201, {"recipe_id": recipe_id, "cook_id": cook_id, "edit_token": token})

    def _owned_recipe(self, recipe_id: str, token: str | None) -> dict:
        if not RECIPE_ID_PATTERN.match(recipe_id):
            raise ApiError(404, "recipe_not_found")
        meta = self._load_meta(recipe_id)
        if not auth.token_matches(token, meta["token_hash"]):
            raise ApiError(403, "bad_token")
        return meta

    def create_part(self, recipe_id: str, token: str | None, body: dict) -> dict:
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] != "recording":
            raise ApiError(409, "recipe_not_recording")

        kind = body.get("kind", "recorded")
        if kind not in PART_KINDS:
            raise ApiError(400, "invalid_kind")
        extension = body.get("extension", "webm")
        if extension not in store.UPLOAD_CONTENT_TYPES or (kind == "recorded" and extension != "webm"):
            raise ApiError(400, "unsupported_format")
        if meta.get("whole"):
            raise ApiError(409, "whole_upload_is_one_part")
        if kind == "whole" and int(meta["part_count"]) > 0:
            raise ApiError(409, "whole_upload_needs_an_empty_recipe")

        seconds = _seconds_from_minutes(body.get("minutes"))
        if kind == "recorded" and seconds > MAX_RECORDED_PART_SECONDS:
            raise ApiError(422, "part_too_long")
        chunks = body.get("chunks", 1)
        if isinstance(chunks, bool) or not isinstance(chunks, int) or not 1 <= chunks <= MAX_CHUNKS_PER_PART:
            raise ApiError(400, "invalid_chunks")
        if int(meta["total_seconds"]) + seconds > MAX_RECIPE_SECONDS:
            raise ApiError(422, "over_60_minutes")
        recorded_at = body.get("recorded_at")
        if recorded_at is not None:
            recorded_at = _iso_time(recorded_at)

        part_number = self._reserve_recipe_seconds(recipe_id, meta["token_hash"], seconds, whole=kind == "whole")
        try:
            usage_day = self._now().date().isoformat()
            self._reserve_daily_seconds(meta["cook_id"], seconds, usage_day)
        except ApiError:
            self._release_recipe_seconds(recipe_id, seconds, whole=kind == "whole",
                                         finish_requested=bool(meta.get("finish_requested")))
            if meta.get("finish_requested"):
                self._start_if_ready(recipe_id)  # the last part may have been read meanwhile
            raise
        warning = self._older_than_previous(recipe_id, part_number, recorded_at)

        key = store.raw_part_key(recipe_id, part_number, extension)
        upload = self.s3.create_multipart_upload(
            Bucket=self.settings.media_bucket, Key=key, ContentType=store.UPLOAD_CONTENT_TYPES[extension]
        )
        upload_id = upload["UploadId"]
        urls = self._presigned_links(key, upload_id, chunks)
        item = {
            "pk": store.recipe_pk(recipe_id),
            "sk": store.part_sk(part_number),
            "status": "uploading",
            "s3_key": key,
            "seconds": seconds,
            "upload_id": upload_id,
            "kind": kind,
            "whole": kind == "whole",
            # which day's count took this part's minutes, so the audio step can correct it
            "cook_id": meta["cook_id"],
            "usage_day": usage_day,
        }
        if recorded_at:
            item["recorded_at"] = recorded_at
        self.table.put_item(Item=item)
        answer = {
            "part_number": part_number,
            "key": key,
            "upload_id": upload_id,
            "upload_urls": urls,
            "expires_in": PRESIGN_SECONDS,
        }
        if warning:
            answer["warning"] = warning
        return _response(201, answer)

    def _presigned_links(self, key: str, upload_id: str, chunks: int) -> list[str]:
        return [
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

    def resume_part(self, recipe_id: str, token: str | None, part_number: int, body: dict) -> dict:
        """After a failure, a reload or an expired link: which chunks S3 already has, and new links
        for all of them. The browser sends only the missing chunks. If S3 no longer knows the
        upload (aborted, or older than the lifecycle rule), the answer is 410 and the browser
        starts that part again from its saved copy."""
        self._owned_recipe(recipe_id, token)
        part = self._load_part(recipe_id, part_number)
        if part.get("upload_complete"):
            raise ApiError(409, "part_already_complete")
        chunks = body.get("chunks")
        if isinstance(chunks, bool) or not isinstance(chunks, int) or not 1 <= chunks <= MAX_CHUNKS_PER_PART:
            raise ApiError(400, "invalid_chunks")
        done, marker = [], 0
        while True:
            try:
                page = self.s3.list_parts(
                    Bucket=self.settings.media_bucket, Key=part["s3_key"], UploadId=part["upload_id"],
                    PartNumberMarker=marker,
                )
            except ClientError as err:
                if err.response["Error"]["Code"] == "NoSuchUpload":
                    raise ApiError(410, "upload_gone") from err
                raise
            done += [{"chunk": p["PartNumber"], "etag": p["ETag"], "size": p["Size"]} for p in page.get("Parts", [])]
            if not page.get("IsTruncated"):
                break
            marker = page["NextPartNumberMarker"]
        return _response(
            200,
            {
                "part_number": part_number,
                "uploaded": done,
                "upload_urls": self._presigned_links(part["s3_key"], part["upload_id"], chunks),
                "expires_in": PRESIGN_SECONDS,
            },
        )

    def _older_than_previous(self, recipe_id: str, part_number: int, recorded_at: str | None) -> dict | None:
        """The app never refuses a part for this: it only tells her ("This looks older than part 2")."""
        if not recorded_at or part_number < 2:
            return None
        previous = self.table.get_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number - 1)}
        ).get("Item")
        if previous and previous.get("recorded_at") and recorded_at < previous["recorded_at"]:
            return {"code": "older_than_part", "part_number": part_number - 1}
        return None

    def complete_part(self, recipe_id: str, token: str | None, part_number: int, body: dict) -> dict:
        """Join the uploaded pieces into one object. Creating the object is what starts the part
        pipeline (S3 -> EventBridge -> Step Functions), so the part is only started once, here."""
        self._owned_recipe(recipe_id, token)
        part = self._load_part(recipe_id, part_number)
        if part.get("upload_complete"):
            return _response(200, {"part_number": part_number, "already_complete": True})
        etags = body.get("etags")
        if (
            not isinstance(etags, list) or not etags or len(etags) > MAX_CHUNKS_PER_PART
            or not all(isinstance(tag, str) and 0 < len(tag) < 200 for tag in etags)
        ):
            raise ApiError(400, "invalid_etags")
        try:
            self.s3.complete_multipart_upload(
                Bucket=self.settings.media_bucket,
                Key=part["s3_key"],
                UploadId=part["upload_id"],
                MultipartUpload={"Parts": [{"ETag": tag, "PartNumber": n} for n, tag in enumerate(etags, start=1)]},
            )
        except ClientError as err:
            raise ApiError(422, "upload_incomplete") from err
        # Not the part's status: the pipeline may already have claimed it by now.
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number)},
            UpdateExpression="SET upload_complete = :yes, uploaded_at = :now",
            ExpressionAttributeValues={":yes": True, ":now": self._now().isoformat()},
        )
        return _response(200, {"part_number": part_number, "already_complete": False})

    def recipe_state(self, recipe_id: str, token: str | None) -> dict:
        meta = self._owned_recipe(recipe_id, token)
        now = self._now()
        items = self._parts(recipe_id)
        parts = [
            {
                "part_number": part_number_of(item),
                "status": part_status(item, now),
                "seconds": float(item.get("audio_seconds") or item.get("seconds") or 0),
                "upload_complete": bool(item.get("upload_complete")),
                "failure": item.get("failure"),
                "failure_code": item.get("failure_code"),
                "failure_minutes": int(item["failure_minutes"]) if item.get("failure_minutes") else None,
                "retries_left": retries_left(item),
                "left_out": bool(item.get("left_out")),
                "no_speech": bool(item.get("no_speech")),
            }
            for item in items
        ]
        return _response(
            200,
            {
                "status": recipe_status(meta, now),
                "finish_requested": bool(meta["finish_requested"]),
                "missing_parts": [int(number) for number in meta.get("missing_parts", [])],
                "model": model_use.in_use(self.settings.model_setting,
                                          [item.get("labeller_status") for item in items], meta.get("join_model_status"),
                                          meta.get("agent_status"), meta.get("translate_status")),
                "english_title": meta.get("english_title", ""),
                # While these two differ, her last answers are still being put into the recipe
                "answers_saved": int(meta.get("answers_version", 0)),
                "answers_applied": int(meta.get("applied_version", 0)),
                "publish_refused": list(meta.get("publish_refused", [])),
                "edited": bool(meta.get("edited")),
                "whole": bool(meta.get("whole")),
                "total_seconds": int(meta["total_seconds"]),
                "created_at": meta["created_at"],
                "parts": parts,
            },
        )

    def finish(self, recipe_id: str, token: str | None) -> dict:
        """She tapped Finish. The tap is saved first; the recipe is then made at once if every
        part is read, and otherwise by the last part's own run (finishing.py).

        Asking again is always a yes: the first answer may have been lost on the way to her
        phone. After a run that failed, asking again tries once more."""
        meta = self._owned_recipe(recipe_id, token)
        status = recipe_status(meta, self._now())
        if status == "finish_failed":
            started = self._start_if_ready(recipe_id, again=True)
            return _response(200, {"finish_requested": True, "status": "processing" if started else status})
        if status != "recording":
            return _response(200, {"finish_requested": True, "status": status})
        parts = self._parts(recipe_id)
        if not any(item.get("upload_complete") for item in parts):
            raise ApiError(409, "no_finished_part")
        if not all(item.get("upload_complete") for item in parts):
            raise ApiError(409, "part_not_uploaded")  # she retries or discards it first
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
            UpdateExpression="SET finish_requested = :yes, finish_requested_at = :now",
            ExpressionAttributeValues={":yes": True, ":now": self._now().isoformat()},
        )
        started = self._start_if_ready(recipe_id)
        return _response(200, {"finish_requested": True, "status": "processing" if started else "recording"})

    def _start_if_ready(self, recipe_id: str, again: bool = False) -> bool:
        """True when the recipe is being made now, whoever started it. A run that could not be
        started is not her problem: the tap is saved, and the page asks again."""
        if self.finish_starter is None:
            return False
        try:
            return self.finish_starter.try_start(recipe_id, again) in {Outcome.STARTED, Outcome.ALREADY}
        except FinishNotStarted:
            return False

    def _failed_part(self, recipe_id: str, token: str | None, part_number: int) -> tuple[dict, list[dict]]:
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] != "recording":
            raise ApiError(409, "recipe_not_recording")
        parts = self._parts(recipe_id)
        part = next((item for item in parts if part_number_of(item) == part_number), None)
        if part is None:
            raise ApiError(404, "part_not_found")
        if part_status(part, self._now()) != "failed":
            raise ApiError(409, "part_has_not_failed")
        return part, parts

    def retry_part(self, recipe_id: str, token: str | None, part_number: int) -> dict:
        part, parts = self._failed_part(recipe_id, token, part_number)
        try:
            left = self.retrier.retry(recipe_id, part, parts)
        except CannotRetry as reason:
            raise ApiError(409, str(reason)) from reason
        except ClientError as err:
            raise ApiError(503, "try_again") from err  # the part is as it was, with its tries
        return _response(200, {"part_number": part_number, "status": "retrying", "retries_left": left})

    def leave_out_part(self, recipe_id: str, token: str | None, part_number: int) -> dict:
        """She goes on without a part that failed. Only she decides that, it is written down
        (missing_parts), and a later retry takes it back."""
        part, parts = self._failed_part(recipe_id, token, part_number)
        now = self._now()
        others = [item for item in parts if item["sk"] != part["sk"]]
        if not any(part_status(item, now) != "failed" for item in others):
            raise ApiError(409, "nothing_would_be_left")
        if not pieces_cover_the_recording(parts):
            raise ApiError(409, "part_cannot_be_left_out")  # the pieces after it were never made
        try:
            self.table.update_item(
                Key={"pk": part["pk"], "sk": part["sk"]},
                # "failed" is written down too: a part that had only stopped would look alive again
                UpdateExpression="SET left_out = :yes, #status = :failed",
                ConditionExpression="#status = :was",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":yes": True, ":failed": "failed", ":was": part["status"]},
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "part_has_not_failed") from err
            raise
        started = self._start_if_ready(recipe_id)
        return _response(200, {"part_number": part_number, "left_out": True,
                               "status": "processing" if started else "recording"})

    def take_back_finish(self, recipe_id: str, token: str | None) -> dict:
        """She goes on recording. Without this the recipe could be made while she is still cooking
        the next part. Refused once it is being made: the page then shows that instead."""
        self._owned_recipe(recipe_id, token)
        try:
            self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET finish_requested = :no REMOVE finish_requested_at",
                ConditionExpression="#status = :recording",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":no": False, ":recording": "recording"},
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "recipe_not_recording") from err
            raise
        return _response(200, {"finish_requested": False})

    def answer(self, recipe_id: str, token: str | None, body: dict) -> dict:
        """Her answer is checked against its question, saved, and only then put into the recipe by a
        run of the agent. If that run cannot be started, the answer is kept: sending it again is safe."""
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] != "review":
            raise ApiError(409, "recipe_not_in_review")
        key, tapped, typed = body.get("question"), body.get("tapped"), body.get("typed")
        skipped = body.get("skipped", False)
        if not isinstance(key, str) or not isinstance(skipped, bool) or \
                not all(value is None or isinstance(value, str) for value in (tapped, typed)) or \
                [tapped is not None, typed is not None, skipped].count(True) != 1:
            raise ApiError(400, "invalid_answer")
        given = self._answers_on_this_card(recipe_id, key, tapped, typed, skipped)
        try:
            version = review_store.save_answers(self.table, recipe_id, meta, given)
        except review_store.NotSaved as reason:
            raise ApiError(409, "try_again") from reason
        return _response(202, {"saved": True, "version": version, "applying": self._start_agent(recipe_id)})

    def save_english_title(self, recipe_id: str, token: str | None, body: dict) -> dict:
        """Optional, and only what she types: the app never translates her title. Empty takes it away."""
        self._owned_recipe(recipe_id, token)
        title = body.get("title")
        if not isinstance(title, str) or len(title.strip()) > LONGEST_TITLE or not title.isprintable():
            raise ApiError(400, "invalid_title")
        try:
            self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET english_title = :title", ConditionExpression="#s = :review",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":title": title.strip(), ":review": "review"})
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "recipe_not_in_review") from None
            raise
        return _response(200, {"english_title": title.strip()})

    def review(self, recipe_id: str, token: str | None) -> dict:
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] not in ("review", "published"):
            raise ApiError(409, "recipe_not_in_review")
        return _response(200, review_screen.build_review(
            self.table, recipe_id, meta, self._not_understood(recipe_id, meta), self._now()))

    def _not_understood(self, recipe_id: str, meta: dict) -> list:
        """Her unplaced lines with her words and moment, from the saved draft."""
        if not meta.get("draft_key"):
            return []
        try:
            return list(stages.read_json(self.s3, self.settings.media_bucket, store.draft_key(recipe_id))
                        .get("not_understood", []))
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return []
            raise

    def save_name(self, recipe_id: str, token: str | None, body: dict) -> dict:
        """Her English for a name the table does not know. It goes to her dictionary, so her next recipes
        know it too, and a new version makes the agent build the English again. It is not a question:
        the cap of six is not touched."""
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] != "review":
            raise ApiError(409, "recipe_not_in_review")
        try:
            saved = kitchen_api.save_word(self.table, meta["cook_id"], body, self._now().isoformat())
        except kitchen_api.Refused as refused:
            raise ApiError(refused.status, refused.code) from None
        try:
            version = review_store.save_answers(self.table, recipe_id, meta, [])
        except review_store.NotSaved as reason:
            raise ApiError(409, "try_again") from reason
        return _response(202, {"saved": saved, "version": version, "applying": self._start_agent(recipe_id)})

    def publish(self, recipe_id: str, token: str | None) -> dict:
        """Her tap. Only the request is saved here: the agent builds the recipe once more from her saved
        answers, runs the checker, and saves the published recipe or says which checks failed. The page
        polls GET /recipes/{id} for status published, or publish_refused."""
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] == "published":
            return _response(200, {"status": "published"})
        if meta["status"] != "review":
            raise ApiError(409, "recipe_not_in_review")
        version = int(meta.get("answers_version", 0))
        if version != int(meta.get("applied_version", 0)) or review_store.is_being_changed(meta, self._now()):
            raise ApiError(409, "answers_not_in_yet")
        try:
            self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET publish_requested = :version REMOVE publish_refused",
                ConditionExpression="#status = :review AND "
                + ("answers_version = :version" if version else "attribute_not_exists(answers_version)"),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":review": "review", ":version": version})
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "try_again") from None
            raise
        return _response(202, {"publishing": self._start_agent(recipe_id, "publish")})

    def _answers_on_this_card(self, recipe_id: str, key: str, tapped, typed, skipped: bool) -> list:
        """One tap may answer several questions that were put on one card."""
        before = {row.answer.key: row.answer for row in review_store.read_answers(self.table, recipe_id)}
        questions = {question.key: question for question in self._questions(recipe_id)}
        saved = review_store.read_plan_item(self.table, recipe_id)
        card = next((card for card in saved.plan.cards if card.question == key), None) if saved else None
        given = []
        for one in (key, *(card.also if card else ())):
            question = questions.get(one) or (answers.asked_again(before[one]) if one in before else None)
            if question is None:
                if one == key:
                    raise ApiError(404, "question_not_found")
                continue  # the other question on this card is settled already
            try:
                given.append(answers.skip(question, before.get(one)) if skipped
                             else answers.answer(question, tapped, typed))
            except answers.NotAnAnswer as reason:
                raise ApiError(400, "answer_does_not_fit") from reason
        return given

    def _questions(self, recipe_id: str) -> list:
        found = []
        for prefix in ("QUESTION#", "TIP#"):
            start: dict = {}
            while True:
                page = self.table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id))
                                        & Key("sk").begins_with(prefix), ConsistentRead=True, **start)
                found += [answers.question_from_item(item) for item in page["Items"]]
                if not page.get("LastEvaluatedKey"):
                    break
                start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}
        return found

    def _start_agent(self, recipe_id: str, job: str = "apply") -> bool:
        if self.start_agent is None:
            return False
        try:
            self.start_agent(recipe_id) if job == "apply" else self.start_agent(recipe_id, job)
        except ClientError as error:
            log.error("agent run not started: %s", error.response["Error"]["Code"])
            return False
        return True

    def kitchen_set(self, cook_id: str) -> dict:
        """How many utensils she has set up. A count only: the cook id is not a secret strong enough
        to hand out sizes or names for."""
        if not COOK_ID_PATTERN.match(cook_id):
            raise ApiError(400, "invalid_cook_id")
        found = self.table.query(
            KeyConditionExpression=Key("pk").eq(store.cook_pk(cook_id)) & Key("sk").begins_with("UTENSIL#"),
            Select="COUNT",
        )
        return _response(200, {"utensil_count": int(found["Count"]), "model_setting": self.settings.model_setting})

    def discard_last_part(self, recipe_id: str, token: str | None) -> dict:
        meta = self._owned_recipe(recipe_id, token)
        if meta["status"] != "recording":
            raise ApiError(409, "recipe_not_recording")
        parts = self._parts(recipe_id)
        if not parts:
            raise ApiError(404, "no_part")
        last = parts[-1]
        removed = parts if meta.get("whole") else [last]  # a whole upload's pieces are one upload
        for part in removed:
            if not self._can_discard(part, self._now()):
                raise ApiError(409, "part_still_processing")
        left = parts[: len(parts) - len(removed)]
        released = int(last["seconds"]) if not meta.get("whole") else int(meta["total_seconds"])
        # META first: a finish run starting at this moment sees another part_count and gives up,
        # so it never reads a part that is being deleted. The count is the last number in use,
        # not how many there are: a number that was skipped must not be given out twice.
        try:
            self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET part_count = :count, total_seconds = total_seconds - :s"
                + (" REMOVE whole" if meta.get("whole") else ""),
                ConditionExpression="token_hash = :h AND #status = :recording",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":count": part_number_of(left[-1]) if left else 0, ":s": released,
                                           ":h": meta["token_hash"], ":recording": "recording"},
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "recipe_not_recording") from err
            raise
        for part in removed:
            self._delete_part(recipe_id, part)
        if left and meta.get("finish_requested"):
            self._start_if_ready(recipe_id)  # the discarded part may be what it was waiting for
        return _response(200, {"part_count": len(left)})

    def discard_recipe(self, recipe_id: str, token: str | None) -> dict:
        """Every part, transcript, label, clip and draft with this recording's id. Transcribe
        already done is still billed (cents)."""
        meta = self._owned_recipe(recipe_id, token)
        if recipe_status(meta, self._now()) in ("processing", "published"):
            raise ApiError(409, "recipe_cannot_be_discarded_now")
        if meta["status"] == "review":
            self._stop_changes(recipe_id)
        bucket = self.settings.media_bucket
        for upload in self.s3.list_multipart_uploads(Bucket=bucket, Prefix=f"raw/{recipe_id}/").get("Uploads", []):
            self.s3.abort_multipart_upload(Bucket=bucket, Key=upload["Key"], UploadId=upload["UploadId"])
        for prefix in store.recipe_prefixes(recipe_id):
            self._delete_prefix(prefix)
        for item in self._all_items(recipe_id):
            self.table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
        return _response(200, {"discarded": True})

    def _stop_changes(self, recipe_id: str) -> None:
        """From here on no run may begin to write this recipe, so nothing is left behind after it."""
        now = self._now().isoformat()
        try:
            self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET #status = :discarding",
                ConditionExpression="#status = :review AND (attribute_not_exists(apply_owner) OR apply_until < :now)",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":discarding": "discarding", ":review": "review", ":now": now})
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "recipe_cannot_be_discarded_now") from err
            raise

    # ---- helpers for the routes above ----

    def _can_discard(self, part: dict, now: datetime) -> bool:
        if part_status(part, now) in DISCARDABLE_PART_STATES:
            return True
        return part["status"] == "uploading" and not part.get("upload_complete")

    def _delete_part(self, recipe_id: str, part: dict) -> None:
        bucket = self.settings.media_bucket
        number = int(part["sk"].split("#")[1])
        if part["status"] == "uploading" and not part.get("upload_complete") and part.get("upload_id"):
            try:
                self.s3.abort_multipart_upload(Bucket=bucket, Key=part["s3_key"], UploadId=part["upload_id"])
            except ClientError:
                pass  # already completed or expired: the delete below handles the object
        padded = f"part-{number:0{store.PART_WIDTH}d}"
        for folder in ("raw", "audio", "stages", "frames", "clips"):
            self._delete_prefix(f"{folder}/{recipe_id}/{padded}")
        lines = self.table.query(
            KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id))
            & Key("sk").between(store.line_sk(number * 1000), store.line_sk(number * 1000 + 999))
        )["Items"]
        for item in [part, *lines]:
            self.table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})

    def _delete_prefix(self, prefix: str) -> None:
        bucket = self.settings.media_bucket
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            keys = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if keys:
                self.s3.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})

    def _parts(self, recipe_id: str) -> list[dict]:
        return self.table.query(
            KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id)) & Key("sk").begins_with("PART#"),
            ConsistentRead=True,
        )["Items"]

    def _all_items(self, recipe_id: str) -> list[dict]:
        items, start = [], None
        while True:
            extra = {"ExclusiveStartKey": start} if start else {}
            page = self.table.query(
                KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id)), ConsistentRead=True, **extra
            )
            items += page["Items"]
            start = page.get("LastEvaluatedKey")
            if not start:
                return items

    def _load_part(self, recipe_id: str, part_number: int) -> dict:
        item = self.table.get_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number)}, ConsistentRead=True
        ).get("Item")
        if not item:
            raise ApiError(404, "part_not_found")
        return item

    def _load_meta(self, recipe_id: str) -> dict:
        item = self.table.get_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK}, ConsistentRead=True
        ).get("Item")
        if not item:
            raise ApiError(404, "recipe_not_found")
        return item

    def _reserve_recipe_seconds(self, recipe_id: str, token_hash: str, seconds: int, whole: bool = False) -> int:
        """Atomically take the next part number and the minutes. The token, status and 60 minute
        cap are re-checked inside the same write so two parallel calls cannot both slip through.
        A new part also takes back an earlier Finish, so the recipe is never made without it."""
        try:
            result = self.table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
                UpdateExpression="SET part_count = part_count + :one, total_seconds = total_seconds + :s, "
                "finish_requested = :no" + (", whole = :yes" if whole else ""),
                ConditionExpression=(
                    "token_hash = :h AND #status = :recording AND total_seconds <= :room"
                    + (" AND part_count = :none" if whole else " AND attribute_not_exists(whole)")
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":one": 1,
                    ":no": False,
                    ":s": seconds,
                    ":h": token_hash,
                    ":recording": "recording",
                    ":room": MAX_RECIPE_SECONDS - seconds,
                    **({":yes": True, ":none": 0} if whole else {}),
                },
                ReturnValues="UPDATED_NEW",
            )
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(422, "over_60_minutes_or_changed")
            raise
        return int(result["Attributes"]["part_count"])

    def _release_recipe_seconds(self, recipe_id: str, seconds: int, whole: bool = False,
                                finish_requested: bool = False) -> None:
        self.table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
            # A burned part number stays burned (parallel calls may already hold the next ones).
            # A whole upload has no parallel calls: its single number can be given back.
            # The refused part took back her Finish, so it is put back as it was.
            UpdateExpression="SET total_seconds = total_seconds - :s, finish_requested = :finish"
            + (", part_count = :none REMOVE whole" if whole else ""),
            ExpressionAttributeValues={":s": seconds, ":finish": finish_requested,
                                       **({":none": 0} if whole else {})},
        )

    def _reserve_daily_seconds(self, cook_id: str, seconds: int, day: str) -> None:
        if seconds > self.settings.daily_seconds_per_cook:
            raise ApiError(429, "daily_minutes_limit")  # the condition below passes on a first call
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


def agent_starter(client, function_name: str):
    """Starts the agent Lambda and does not wait for it."""
    def start(recipe_id: str, job: str = "apply") -> None:
        client.invoke(FunctionName=function_name, InvocationType="Event",
                      Payload=json.dumps({"job": job, "recipe_id": recipe_id}).encode())
    return start


_api: Api | None = None


def handler(event, context):
    global _api
    if _api is None:
        settings = Settings(
            table_name=os.environ["TABLE_NAME"],
            media_bucket=os.environ["MEDIA_BUCKET"],
            daily_seconds_per_cook=int(os.environ.get("DAILY_MINUTES_PER_COOK", "120")) * 60,
            model_setting=model_use.setting_from(os.environ),
        )
        table = boto3.resource("dynamodb").Table(settings.table_name)
        stepfunctions = boto3.client("stepfunctions")
        _api = Api(
            table, build_s3_client(), settings,
            finish=FinishStarter(table, stepfunctions, os.environ["FINISH_MACHINE_ARN"]),
            retrier=PartRetrier(table, stepfunctions, os.environ["PART_MACHINE_ARN"]),
            start_agent=agent_starter(boto3.client("lambda"), os.environ["AGENT_FUNCTION"]),
        )
    return _api.handle(event)
