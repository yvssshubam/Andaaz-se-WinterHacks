"""What the review screen needs from the API, in one read (GET /recipes/{id}/review).

Questions come in the order the plan chose, each with its own text and buttons (made by code, never
by a model), her clip, a guess if there is one (marked as a guess), and whether she answered, skipped
or has not yet. A question the plan did not ask is listed apart, as "not confirmed": it is published in
her words without grams, and she can still tap it. Nothing here changes the recipe.

Names the English table does not know are listed per step, each with a guess only if a model pointed
at a table entry. The guess is something to tap, never filled in (rule 5).
"""

from decimal import Decimal

from boto3.dynamodb.conditions import Key

from andaaz import review_store, store
from andaaz.answers import question_from_item
from andaaz.contracts import current_question_shape
from andaaz.finishing import recipe_status


def build_review(table, recipe_id: str, meta: dict, not_understood: list, now) -> dict:
    items = {prefix: _rows(table, recipe_id, prefix) for prefix in ("QUESTION#", "TIP#", "STEP#")}
    given = {row.answer.key: row for row in review_store.read_answers(table, recipe_id)}
    saved = review_store.read_plan_item(table, recipe_id)
    questions = {question_from_item(item).key: _question(item, given) for item in items["QUESTION#"]}
    tips = {question_from_item(item).key: _question(item, given) for item in items["TIP#"]}
    cards = saved.plan.cards if saved else ()
    on_cards = {key for card in cards for key in (card.question, *card.also)}
    asked_tips = list(dict.fromkeys((*(saved.tips_shown if saved else ()), *(saved.plan.tips if saved else ()))))
    shown = [card for card in cards if card.question in questions]
    return _plain({
        "status": recipe_status(meta, now),
        "answers_saved": int(meta.get("answers_version", 0)),
        "answers_applied": int(meta.get("applied_version", 0)),
        "publish_refused": list(meta.get("publish_refused", [])),
        "title": meta.get("title", ""),
        "english_title": meta.get("english_title", ""),
        "cards": [{"question": {**questions[card.question], "guess": card.prefill or questions[card.question]["guess"]},
                   "also": [questions[key] for key in card.also if key in questions]} for card in shown],
        "tips": [tips[key] for key in asked_tips if key in tips],
        "settled": _settled(saved, questions, tips, given),
        "not_confirmed": [question for key, question in questions.items() if key not in on_cards],
        "not_understood": not_understood,
        "names_not_translated": _names(items["STEP#"]),
        "blocking_open": sum(1 for card in shown if questions[card.question]["blocking"]
                             and questions[card.question]["state"] == "open"),
    })


def _rows(table, recipe_id: str, prefix: str) -> list[dict]:
    rows, start = [], {}
    while True:
        page = table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id))
                           & Key("sk").begins_with(prefix), ConsistentRead=True, **start)
        rows += page["Items"]
        if not page.get("LastEvaluatedKey"):
            return rows
        start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}


def _question(saved: dict, given: dict) -> dict:
    item = current_question_shape(saved)
    key = question_from_item(item).key
    row = given.get(key)
    state = "open" if row is None else "skipped" if row.answer.skipped else "answered"
    return {
        "key": key, "number": item["question_number"], "kind": item["kind"], "text": item.get("text", ""),
        "buttons": [{"value": button["value"], "text": button["text"]} for button in item.get("buttons") or ()],
        "choices": list(item.get("choices") or ()), "blocking": bool(item.get("blocking")),
        "segment_id": item.get("segment_id"), "clip_number": item.get("clip_number"),
        "clip_start": item.get("clip_start"), "clip_end": item.get("clip_end"),
        "about": item.get("about"), "guess": item.get("prefilled"), "state": state,
        "answer": None if state != "answered" else
        {"value": row.answer.value, "typed": row.answer.typed, "suggestion": row.answer.suggestion},
    }


def _settled(saved, questions: dict, tips: dict, given: dict) -> list[dict]:
    """Questions she was shown that the checker has stopped raising, because her answer settled them.
    Their text is gone with them: the page shows her answer and lets her change it with a new tap."""
    if saved is None:
        return []
    shown = [key for card in saved.shown for key in card] + list(saved.tips_shown)
    return [{"key": key, "kind": row.answer.kind, "about": row.answer.about, "state":
             "skipped" if row.answer.skipped else "answered", "choices": list(row.answer.offered),
             "answer": None if row.answer.skipped else {"value": row.answer.value, "typed": row.answer.typed,
                                                         "suggestion": row.answer.suggestion}}
            for key in dict.fromkeys(shown) if key not in questions and key not in tips
            for row in [given.get(key)] if row is not None]


def _names(steps: list[dict]) -> list[dict]:
    names = []
    for step in steps:
        english = step.get("english") or {}
        guesses = english.get("guesses") or {}
        names += [{"step": step["step_number"], "word": word, "guess": guesses.get(word)}
                  for word in english.get("names_not_translated") or ()]
    return names


def _plain(value):
    """DynamoDB gives Decimals, which JSON cannot hold."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value
