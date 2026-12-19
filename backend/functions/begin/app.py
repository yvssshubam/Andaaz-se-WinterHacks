"""First step of the part pipeline: read the uploaded key and claim the part.

S3 events can arrive twice. The part item records which Step Functions execution owns
it, so a second execution for the same part stops here instead of running again, while
a retry of the owning execution (same execution id) is let through.
"""

import os

import boto3
from andaaz import store
from botocore.exceptions import ClientError


class UnknownPart(Exception):
    """An object appeared under raw/ with no part item behind it. Not our upload."""


class Begin:
    def __init__(self, table):
        self.table = table

    def run(self, event: dict) -> dict:
        key = event["key"]
        recipe_id, part_number = store.parse_raw_key(key)
        part = {
            "recipe_id": recipe_id,
            "part_number": part_number,
            "raw_key": key,
            "pk": store.recipe_pk(recipe_id),
            "sk": store.part_sk(part_number),
        }
        claimed = self._claim(part, event["execution_id"], key)
        part["duplicate"] = claimed is None
        part["claimed_seconds"] = int(claimed.get("seconds", 0)) if claimed else 0  # what the browser said it was
        if claimed and claimed.get("usage_day"):
            part["cook_id"], part["usage_day"] = claimed["cook_id"], claimed["usage_day"]
        part["whole"] = bool(claimed and claimed.get("whole"))  # one finished recording, split by the audio step
        return part

    def _claim(self, part: dict, execution_id: str, key: str) -> dict | None:
        """The part item after claiming it, or None when another execution owns it."""
        item_key = {"pk": part["pk"], "sk": part["sk"]}
        try:
            claimed = self.table.update_item(
                Key=item_key,
                UpdateExpression="SET #status = :processing, execution_id = :me, raw_key = :key",
                ConditionExpression=(
                    "attribute_exists(pk) AND (attribute_not_exists(execution_id) "
                    "OR execution_id = :me OR #status IN (:failed, :retrying))"
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":processing": "processing", ":me": execution_id, ":key": key, ":failed": "failed",
                    ":retrying": "retrying",
                },
                ReturnValues="ALL_NEW",
            )
            return claimed["Attributes"]
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        if "Item" not in self.table.get_item(Key=item_key, ConsistentRead=True):
            raise UnknownPart(key)
        return None


_begin = None


def handler(event, context):
    global _begin
    if _begin is None:
        _begin = Begin(boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]))
    return _begin.run(event)
