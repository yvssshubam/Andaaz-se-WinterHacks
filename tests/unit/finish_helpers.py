"""A mocked recipe that is ready, or nearly ready, to be finished. Not a test file."""

from datetime import UTC, datetime

import boto3
from andaaz import auth, store
from andaaz.finishing import FinishStarter
from andaaz.partretry import PartRetrier
from botocore.exceptions import ClientError
from functions.api.app import Api, Settings

REGION = "ap-southeast-2"
BUCKET = "media-test"
FINISH_ARN = "arn:aws:states:ap-southeast-2:1:stateMachine:finish"
PART_ARN = "arn:aws:states:ap-southeast-2:1:stateMachine:part"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
RECIPE = "b" * 32
TOKEN = "test-token"


def make_table():
    return boto3.resource("dynamodb", region_name=REGION).create_table(
        TableName="t",
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                              {"AttributeName": "sk", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


def make_bucket():
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
    return s3


class FakeStepFunctions:
    """Remembers what was started. Like the real one, it refuses a name it has seen."""

    def __init__(self, failing=0):
        self.started, self.failing, self.when_started = [], failing, None

    def start_execution(self, stateMachineArn, name, input):
        if self.failing:
            self.failing -= 1
            raise ClientError({"Error": {"Code": "ServiceUnavailable", "Message": ""}}, "StartExecution")
        if any(row["name"] == name for row in self.started):
            raise ClientError({"Error": {"Code": "ExecutionAlreadyExists", "Message": ""}}, "StartExecution")
        self.started.append({"arn": stateMachineArn, "name": name, "input": input})
        if self.when_started:
            self.when_started()


def put_recipe(table, parts, recipe_id=RECIPE, **meta):
    """parts: the status of each, or its fields."""
    table.put_item(Item={
        "pk": store.recipe_pk(recipe_id), "sk": store.META_SK, "status": "recording",
        "finish_requested": False, "token_hash": auth.hash_token(TOKEN), "part_count": len(parts),
        "total_seconds": 300 * len(parts), "edited": False, "created_at": NOW.isoformat(), "cook_id": "cook-12345678", **meta,
    })
    for number, part in enumerate(parts, start=1):
        fields = {"status": part} if isinstance(part, str) else part
        table.put_item(Item={
            "pk": store.recipe_pk(recipe_id), "sk": store.part_sk(number), "seconds": 300,
            "s3_key": store.raw_part_key(recipe_id, number), "upload_complete": True,
            "progress_at": NOW.isoformat(), **fields,
        })


def starter(table, stepfunctions, now=NOW):
    return FinishStarter(table, stepfunctions, FINISH_ARN, now=lambda: now)


def make_api(table, s3, stepfunctions, now=NOW):
    return Api(table, s3, Settings("t", BUCKET), now=lambda: now, finish=starter(table, stepfunctions, now),
               retrier=PartRetrier(table, stepfunctions, PART_ARN, now=lambda: now))


def meta_of(table, recipe_id=RECIPE):
    return table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK})["Item"]


def part_of_table(table, number, recipe_id=RECIPE):
    return table.get_item(Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(number)})["Item"]
