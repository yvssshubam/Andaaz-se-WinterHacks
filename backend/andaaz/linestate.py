"""Saves one part's recipe lines as LINE# items in DynamoDB."""

from decimal import Decimal

from boto3.dynamodb.conditions import Key

from andaaz import store
from andaaz.contracts import Line, to_plain
from andaaz.lines import LINES_PER_PART


def save_lines(table, recipe_id: str, part_number: int, lines: list[Line]) -> int:
    """Replace this part's lines. Lines left over from an earlier run of the part are
    removed, so a re-run never mixes old and new. Returns how many lines were saved."""
    first = part_number * LINES_PER_PART
    for line in lines:
        if not first < line.line_number < first + LINES_PER_PART:
            raise ValueError(f"line {line.line_number} does not belong to part {part_number}")
    keep = {store.line_sk(line.line_number) for line in lines}
    pk = store.recipe_pk(recipe_id)
    with table.batch_writer() as batch:
        for old in _saved_sort_keys(table, pk, first):
            if old not in keep:
                batch.delete_item(Key={"pk": pk, "sk": old})
        for line in lines:
            item = _for_dynamodb(to_plain(line))
            batch.put_item(Item={"pk": pk, "sk": store.line_sk(line.line_number),
                                 "part_number": part_number, **item})
    return len(lines)


def _saved_sort_keys(table, pk: str, first: int) -> list[str]:
    condition = Key("pk").eq(pk) & Key("sk").between(
        store.line_sk(first + 1), store.line_sk(first + LINES_PER_PART - 1)
    )
    found, start = [], None
    while True:
        extra = {"ExclusiveStartKey": start} if start else {}
        page = table.query(KeyConditionExpression=condition, ProjectionExpression="sk",
                           ConsistentRead=True, **extra)
        found.extend(row["sk"] for row in page["Items"])
        start = page.get("LastEvaluatedKey")
        if not start:
            return found


def _for_dynamodb(value):
    """DynamoDB refuses Python floats. Seconds are stored as exact decimals."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {name: _for_dynamodb(item) for name, item in value.items()}
    if isinstance(value, list):
        return [_for_dynamodb(item) for item in value]
    return value
