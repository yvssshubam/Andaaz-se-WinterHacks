"""The English of every step: code first, a model only for the connecting sentence (S12d gate 2).

Per step the facts are read by code (english.step_facts). With Translator=model, one batched structured
request per recipe asks for a sentence for each step that needs one; checker/translation.py proves each
sentence, one retry (with the reason) asks again for those that failed, and whatever still fails shows
the fallback: English ingredients and amounts with her sentence quoted. A model that is off, down or at
its limit gives the fallback for every step, so a recipe never fails because of the translation.

Saved with each step: the text, who made it ("model" or "rules"), and the hash of the facts it was made
from. The code-made English is always saved first, with the recipe. A model's sentence takes its place
later, and only while the step's facts are still the ones it was made from (save_english), so a late
answer of the model can never overwrite what she changed meanwhile.

A model also points at the table for an ingredient name the table lacks. That is only a guess, kept
apart from the text; she taps to accept it, and the English she types goes to her dictionary.
"""

import json
import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from andaaz import model_client, store
from andaaz.checker.translation import check_sentence, retry_reason
from andaaz.draft import Draft
from andaaz.english import ADD, StepFacts, fallback_step, step_facts
from andaaz.rules import english_words as table

log = logging.getLogger()

RULES, MODEL = "rules", "model"
WAIT_SECONDS = 90  # of the function's 120
STEPS_PER_REQUEST = 10
MOST_REQUESTS = 6  # one recipe, retries included, against 10 a minute and 100 a day
MAX_OUTPUT_TOKENS = 1800
MOST_UNKNOWN_NAMES = 20
NONE = "none"


@dataclass
class Translation:
    """What happened, for the log and for the recipe's record."""

    english: dict[int, dict] = field(default_factory=dict)  # step number -> {text, by, hash, tried, ...}
    guesses: dict[str, str] = field(default_factory=dict)  # her word -> table name, for her to tap
    status: str = RULES  # rules, ok, partly, unavailable, nothing_to_ask
    requests: int = 0
    asked_names: set[str] = field(default_factory=set)  # a model was asked about them, whatever it said


def setting_from(value: str | None) -> str:
    setting = (value or RULES).strip().lower()
    if setting not in {RULES, MODEL}:
        raise ValueError(f"TRANSLATOR is {setting!r}; it must be rules or model")
    return setting


def client_from_settings() -> model_client.ModelClient | None:
    return model_client.for_translator() if setting_from(os.environ.get("TRANSLATOR")) == MODEL else None


def translate_draft(draft: Draft, client: model_client.ModelClient | None, saved: Iterable[dict] = (),
                    wait_seconds: float = WAIT_SECONDS) -> tuple[Draft, Translation]:
    """The draft with its English. saved: what steps of this recipe had before (read_english). They are
    found again by their facts, because a step's number changes when she moves something."""
    facts = {step.step_number: step_facts(draft.view, draft.lines, step, draft.view.settings.aliases)
             for step in draft.plan.steps}
    result = _translate(facts, client, {row["hash"]: row for row in saved}, wait_seconds)
    return replace(draft, english=result.english), result


def read_english(table, recipe_id: str) -> list[dict]:
    """The saved rows of every step, whoever made them."""
    found: list[dict] = []
    start: dict = {}
    while True:
        page = table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(recipe_id))
                           & Key("sk").begins_with("STEP#"), ConsistentRead=True, **start)
        found += [item["english"] for item in page["Items"] if "english" in item]
        if not page.get("LastEvaluatedKey"):
            return found
        start = {"ExclusiveStartKey": page["LastEvaluatedKey"]}


def save_english(table, recipe_id: str, before: dict[int, dict], after: dict[int, dict]) -> int:
    """Writes the rows a model changed, each only where the step still has the same facts."""
    written = 0
    for number, row in after.items():
        if row == before.get(number):
            continue
        try:
            table.update_item(
                Key={"pk": store.recipe_pk(recipe_id), "sk": store.step_sk(number)},
                UpdateExpression="SET english = :row", ConditionExpression="english.#hash = :hash",
                ExpressionAttributeNames={"#hash": "hash"},  # a reserved word of DynamoDB
                ExpressionAttributeValues={":row": row, ":hash": row["hash"]})
            written += 1
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
    return written


def improve(table, recipe_id: str, draft: Draft, client: model_client.ModelClient,
            wait_seconds: float = WAIT_SECONDS) -> Translation:
    """Asks a model about the steps of a recipe that is already saved, and saves what passed."""
    saved = read_english(table, recipe_id)
    before, _ = translate_draft(draft, None, saved)
    after, result = translate_draft(draft, client, saved, wait_seconds)
    written = save_english(table, recipe_id, before.english, after.english)
    by_model = sum(row["by"] == MODEL for row in after.english.values())
    log.info("translation: status=%s requests=%d steps=%d by_model=%d written=%d",
             result.status, result.requests, len(after.english), by_model, written)
    return result


def _translate(facts: dict[int, StepFacts], client, saved: dict[str, dict], wait_seconds: float) -> Translation:
    result = Translation()
    names = _unknown_names(facts.values())
    result.guesses = {word: name for row in saved.values() for word, name in (row.get("guesses") or {}).items()
                      if word in names and name in table.INGREDIENTS}
    result.asked_names = {word for row in saved.values() for word in row.get("names_asked", ())
                          if word in names}
    for number, step in facts.items():
        row = saved.get(step.facts_hash)
        if row and row["tried"]:  # a sentence that passed, or one that failed its retry
            result.english[number] = _row(row["text"] if row["by"] == MODEL else fallback_step(step),
                                         row["by"], step, True)
        else:
            result.english[number] = _row(fallback_step(step), RULES, step, False)
    asked = [step for number, step in facts.items()
             if not result.english[number]["tried"] and _can_be_written(step)]
    new_names = [name for name in names if name not in result.asked_names]
    if client is None:
        _attach_guesses(result)
        return result
    if not asked and not new_names:
        result.status = "nothing_to_ask"
        _attach_guesses(result)
        return result
    try:
        _ask(result, client, asked, new_names, wait_seconds)
    except model_client.ModelError as error:
        log.warning("translation: model not available: %s", error)
        result.status = "unavailable" if result.requests <= 1 else "partly"
    _attach_guesses(result)
    return result


def _attach_guesses(result: Translation) -> None:
    """A guess sits with the steps that have that name. It is never part of the text."""
    for row in result.english.values():
        found = {word: result.guesses[word] for word in row["names_not_translated"] if word in result.guesses}
        if found:
            row["guesses"] = found
        asked = [word for word in row["names_not_translated"] if word in result.asked_names]
        if asked:
            row["names_asked"] = asked


def _row(text: str, by: str, facts: StepFacts, tried: bool) -> dict:
    return {"text": text, "by": by, "hash": facts.facts_hash, "tried": tried,
            "names_not_translated": list(facts.untranslated)}


def _can_be_written(facts: StepFacts) -> bool:
    """Without a verb there is no sentence to write, and some steps must stay in her words."""
    return facts.can_be_reworded


def _unknown_names(steps: Iterable[StepFacts]) -> list[str]:
    names = [name for step in steps for name in step.untranslated]
    return list(dict.fromkeys(names))[:MOST_UNKNOWN_NAMES]


def _ask(result: Translation, client, asked: list[StepFacts], names: list[str], wait_seconds: float) -> None:
    prompt, schema = model_client.read_prompt("translate"), model_client.read_schema("translate")
    deadline = client.deadline(wait_seconds)
    failed: dict[int, str] = {}
    reached: list[StepFacts] = []
    for number, batch in enumerate(_batches(asked) or [[]]):
        if result.requests >= MOST_REQUESTS - 1:  # keep one for the retry
            break
        answer = _one_request(result, client, prompt, schema, deadline, batch,
                              names if number == 0 else [], {})
        failed |= _accept(result, answer, batch)
        reached += batch
    again = [step for step in reached if step.step_number in failed]
    for batch in _batches(again):
        if result.requests >= MOST_REQUESTS:
            break
        _accept(result, _one_request(result, client, prompt, schema, deadline, batch, [], failed), batch)
    for step in reached:  # nothing more will be asked for them: the fallback stands
        if result.english[step.step_number]["by"] != MODEL:
            result.english[step.step_number]["tried"] = True
    shown = sum(result.english[step.step_number]["by"] == MODEL for step in asked)
    result.status = "ok" if shown == len(asked) else "partly"


def _batches(steps: list[StepFacts]) -> list[list[StepFacts]]:
    """Small enough that the answer is not cut off at the token limit."""
    return [steps[first:first + STEPS_PER_REQUEST] for first in range(0, len(steps), STEPS_PER_REQUEST)]


def _one_request(result: Translation, client, prompt, schema, deadline, steps: list[StepFacts],
                 names: list[str], problems: dict[int, str]) -> dict | None:
    if not steps and not names:
        return None
    result.requests += 1
    try:
        answer = client.ask("translate", prompt, _question(steps, names, problems), schema,
                            MAX_OUTPUT_TOKENS, deadline)
    except model_client.BadAnswer as error:
        log.warning("translation: answer not used: %s", error)
        return None
    result.asked_names |= set(names)
    _keep_guesses(result, answer, names)
    return answer


def _keep_guesses(result: Translation, answer: dict, names: list[str]) -> None:
    for guess in answer["guesses"]:
        word, name = guess["her_word"], guess["table_name"]
        if word in names and name in table.INGREDIENTS and word not in result.guesses:
            result.guesses[word] = name  # only a name from the table can be pointed at


def _accept(result: Translation, answer: dict | None, steps: list[StepFacts]) -> dict[int, str]:
    """Keeps the sentences that pass. Returns why the others did not."""
    by_step = {step.step_number: step for step in steps}
    given: dict[int, list[str]] = {}
    for row in (answer or {}).get("steps", ()):
        if row["step"] in by_step:  # it may only speak about the steps it was asked about
            given.setdefault(row["step"], []).append(row["sentence"])
    failed: dict[int, str] = {}
    for number, step in by_step.items():
        sentences = given.get(number, [])
        if len(sentences) != 1:
            failed[number] = "answer exactly one sentence for this step"
            continue
        problems = check_sentence(sentences[0], step)
        if problems:
            failed[number] = retry_reason(problems)
        else:
            result.english[number] = _row(sentences[0].strip(), MODEL, step, True)
    return failed


def _question(steps: list[StepFacts], names: list[str], problems: dict[int, str]) -> str:
    return json.dumps({
        "steps": [_for_the_model(step, problems.get(step.step_number)) for step in steps],
        "unknown_names": names,
        "table_names": sorted(table.INGREDIENTS) if names else [],
    }, ensure_ascii=False)


def _with_more(text: str, more: bool) -> str:
    """ "1 pinch more": in its place, because the model puts a loose "more" at the end."""
    return f"{text} more" if more else text


def _heat_to_say(level: str) -> str:
    return "gas off" if level == "off" else f"{level} heat"


def _qualifiers_and_choices(facts: StepFacts) -> list[str]:
    """ "Small kadhai or tadka pan" in one piece, and the qualifiers that are in no choice."""
    used = set()

    def with_its_own(names: tuple[str, ...]) -> str:
        amount = next((line.amount.text for line in facts.lines if line.amount and line.name in names), "")
        own = next((one for one in facts.qualifiers if set(one.things) & set(names)), None)
        used.add(own)
        return " ".join(part for part in (amount, own.text if own else names[0]) if part)

    choices = [f"{with_its_own(choice.one)} {table.OR} {with_its_own(choice.other)}" for choice in facts.choices]
    return [*(one.text for one in facts.qualifiers if one not in used), *choices]


def _cues_to_say(facts: StepFacts) -> list[str]:
    """Without the cues that a measure or a fixed phrase says already: "3 whistles", "let it crackle"."""
    said = " ".join([*(measure.text for measure in facts.measures), *facts.must_phrases,
                     *(choice.one[0] + " " + choice.other[0] for choice in facts.choices)])
    return [cue for cue in facts.cue_names if cue not in said]


def _for_the_model(facts: StepFacts, problem: str | None) -> dict:
    return {
        "step": facts.step_number, "her_words": list(facts.her_sentences),
        **({"starts_with": f"{facts.condition[0].upper()}{facts.condition[1:]},"} if facts.condition else {}),
        "ingredients": [{"name": line.name if line.translated else f'"{line.name}"',
                         "amount": _with_more(line.amount.text, line.more) if line.amount else
                         f'"{line.her_amount}"' if line.her_amount else None,
                         "comes": [table.PARTICIPLES[verb][0] for verb in line.prep]} for line in facts.lines],
        "also_named": list(facts.mentioned), "measures": [_with_more(measure.text, measure.more) for measure in facts.measures],
        "verbs": [table.VERB_TO_SAY[name] for name in facts.verb_names], "cues": _cues_to_say(facts),
        "heat": [_heat_to_say(level) for level in facts.heat],
        "must_say": [*_qualifiers_and_choices(facts), *facts.must_phrases,
                     *(names[0] for names in facts.said if set(names) & table.MUST_STAY)],
        # One name for each thing. Given all of them, the model used all of them ("gas flame heat stove")
        "may_say": [*(names[0] for names in facts.said if names[0] not in {"heat", "more"}
                      and not set(names) & table.MUST_STAY)],
        "negated": facts.negated, "keep_in_quotes": list(facts.quotes),
        # In a step where she says "add" herself, it may stand over anything
        **({"add_only": [line.name for line in facts.lines if line.add_inferred]}
           if not facts.add_said and ADD in facts.verb_names else {}),
        **({"your_last_sentence_failed_because": problem} if problem else {}),
    }
