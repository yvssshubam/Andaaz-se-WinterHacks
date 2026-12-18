"""Writes to one part's DynamoDB item, shared by the part pipeline's Lambdas."""

from decimal import Decimal

from andaaz import store


def set_part(table, recipe_id: str, part_number: int, status: str, **fields) -> None:
    """Set the part's status and any extra fields (keys, counts) in one update."""
    names = {"#status": "status"}
    values = {":status": status}
    sets = ["#status = :status"]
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
