"""Last step of every part run: if she tapped Finish and this was the last part, the finish run
starts here. The API tries the same when she taps (finishing.py says why that is safe)."""

import os

import boto3
from andaaz.finishing import FinishStarter

_starter = None


def handler(event, context):
    global _starter
    if _starter is None:
        _starter = FinishStarter(
            boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]),
            boto3.client("stepfunctions"), os.environ["FINISH_MACHINE_ARN"],
        )
    return {"outcome": _starter.try_start(event["recipe_id"]).value}
