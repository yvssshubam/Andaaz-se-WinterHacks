"""Serves the static site from the private site bucket through a Lambda function URL.

Used instead of CloudFront while the account cannot create CloudFront resources.
A function URL is HTTPS, which the camera and WebXR need.
Only GET and HEAD. Paths are cleaned so a request can never leave the bucket's site files.
"""

import base64
import mimetypes
import os
import posixpath
from urllib.parse import unquote

import boto3
from botocore.exceptions import ClientError

CONFIG_PATH = "/config.json"
MAX_BODY_BYTES = 4 * 1024 * 1024  # a function URL response is capped near 6 MB; base64 adds a third

_s3 = None


def _client():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def _reply(status: int, body: bytes = b"", content_type: str = "text/plain; charset=utf-8", cache: str = "no-store") -> dict:
    return {
        "statusCode": status,
        "headers": {
            "content-type": content_type,
            "cache-control": cache,
            "x-content-type-options": "nosniff",
        },
        "body": base64.b64encode(body).decode("ascii"),
        "isBase64Encoded": True,
    }


def clean_key(raw_path: str) -> str | None:
    """Turn a URL path into an object key, or None if it tries to escape."""
    path = unquote(raw_path or "/")
    if "\x00" in path or "\\" in path:
        return None
    if ".." in path.split("/"):
        return None
    normalised = posixpath.normpath("/" + path)
    key = normalised.lstrip("/")
    if key == "" or path.endswith("/"):
        key = posixpath.join(key, "index.html")
    return key


def handle(event: dict, s3, bucket: str, api_url: str) -> dict:
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    if method not in ("GET", "HEAD"):
        return _reply(405)
    path = event.get("rawPath", "/")
    if path == CONFIG_PATH:
        import json

        return _reply(200, json.dumps({"api_url": api_url}).encode(), "application/json")
    key = clean_key(path)
    if key is None:
        return _reply(400)
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
    except ClientError as err:
        if err.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return _reply(404, b"not found")
        raise
    if obj["ContentLength"] > MAX_BODY_BYTES:
        return _reply(413)
    content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
        content_type += "; charset=utf-8"
    body = b"" if method == "HEAD" else obj["Body"].read()
    return _reply(200, body, content_type, cache="no-cache")


def handler(event, context):
    return handle(event, _client(), os.environ["SITE_BUCKET"], os.environ.get("API_URL", ""))
