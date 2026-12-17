import base64
import json

import boto3
import pytest
from functions.site.app import clean_key, handle
from moto import mock_aws

REGION = "ap-southeast-2"
BUCKET = "site-test"


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client = boto3.client("s3", region_name=REGION)
        client.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        client.put_object(Bucket=BUCKET, Key="index.html", Body=b"<h1>hi</h1>")
        client.put_object(Bucket=BUCKET, Key="js/app.js", Body=b"export {};")
        client.put_object(Bucket=BUCKET, Key="secret/outside.txt", Body=b"x")
        yield client


def get(s3, path, method="GET"):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path}
    response = handle(event, s3, BUCKET, "https://api.example")
    return response, base64.b64decode(response["body"])


def test_root_serves_index(s3):
    response, body = get(s3, "/")
    assert response["statusCode"] == 200
    assert body == b"<h1>hi</h1>"
    assert response["headers"]["content-type"].startswith("text/html")


def test_js_module_content_type(s3):
    response, _ = get(s3, "/js/app.js")
    assert "javascript" in response["headers"]["content-type"]


def test_config_json_has_api_url(s3):
    _response, body = get(s3, "/config.json")
    assert json.loads(body) == {"api_url": "https://api.example"}


def test_missing_is_404_and_post_is_405(s3):
    assert get(s3, "/nope.html")[0]["statusCode"] == 404
    assert get(s3, "/", method="POST")[0]["statusCode"] == 405


def test_head_has_no_body(s3):
    response, body = get(s3, "/", method="HEAD")
    assert response["statusCode"] == 200 and body == b""


@pytest.mark.parametrize("path", ["/../etc/passwd", "/a/../../x", "/%2e%2e/x", "/a\\b", "/%00"])
def test_path_escape_refused(path):
    assert clean_key(path) is None


def test_clean_key_normal_paths():
    assert clean_key("/") == "index.html"
    assert clean_key("/js/app.js") == "js/app.js"
    assert clean_key("/sub/") == "sub/index.html"
