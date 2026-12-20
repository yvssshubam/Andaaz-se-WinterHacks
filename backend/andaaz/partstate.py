"""Writes to one part's DynamoDB item, shared by the part pipeline's Lambdas."""

import math
from datetime import UTC, datetime
from decimal import Decimal

from andaaz import store


def set_part(table, recipe_id: str, part_number: int, status: str, **fields) -> None:
    """Set the part's status and any extra fields (keys, counts) in one update. progress_at is
    how a part that stopped without a word is found later (finishing.py)."""
    names = {"#status": "status"}
    values = {":status": status, ":progress": datetime.now(UTC).isoformat()}
    sets = ["#status = :status", "progress_at = :progress"]
    for index, (name, value) in enumerate(fields.items()):
        names[f"#f{index}"] = name
        # DynamoDB refuses Python floats
        values[f":f{index}"] = Decimal(str(value)) if isinstance(value, float) else value
        sets.append(f"#f{index} = :f{index}")
    table.update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number)},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def set_fields(table, recipe_id: str, part_number: int, **fields) -> None:
    """Extra fields on the part's item, with its status left as it is (the clips step: a part that
    has no pictures is still a part)."""
    names = {f"#f{index}": name for index, name in enumerate(fields)}
    values = {f":f{index}": Decimal(str(value)) if isinstance(value, float) else value
              for index, value in enumerate(fields.values())}
    table.update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number)},
        UpdateExpression="SET " + ", ".join(f"#f{index} = :f{index}" for index in range(len(fields))),
        ExpressionAttributeNames=names, ExpressionAttributeValues=values)


def correct_claimed_seconds(table, recipe_id: str, part_number: int, claimed: int, real_seconds: float,
                            cook_id: str | None = None, usage_day: str | None = None) -> None:
    """The browser could not always read a file's length, so the minutes it claimed may be wrong.
    Once the audio is measured, the recipe's total takes the real length instead, so the room left
    for more parts is right at once, and so is her count for the day (the daily limit is 120 minutes,
    so a claim of 60 for a 10 minute file would otherwise turn her next upload away). Done once per part: a retried step does not count it twice."""
    real = math.ceil(real_seconds)
    try:
        table.update_item(
            Key={"pk": store.recipe_pk(recipe_id), "sk": store.part_sk(part_number)},
            UpdateExpression="SET seconds = :real, seconds_corrected = :yes",
            ConditionExpression="attribute_exists(pk) AND attribute_not_exists(seconds_corrected)",
            ExpressionAttributeValues={":real": real, ":yes": True},
        )
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return
    if real == claimed:
        return
    table.update_item(
        Key={"pk": store.recipe_pk(recipe_id), "sk": store.META_SK},
        UpdateExpression="SET total_seconds = total_seconds + :change",
        ExpressionAttributeValues={":change": real - claimed},
    )
    if cook_id and usage_day:
        table.update_item(
            Key={"pk": store.cook_pk(cook_id), "sk": store.usage_sk(usage_day)},
            UpdateExpression="ADD seconds_used :change",
            ExpressionAttributeValues={":change": real - claimed},
        )
