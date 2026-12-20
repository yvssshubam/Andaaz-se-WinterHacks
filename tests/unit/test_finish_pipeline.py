"""S10 steps 3 and 5: the join and build functions in order, against mocked AWS. The table is made
to refuse writes part of the way, as a real one with 5 write units does."""

import json
import logging
from fractions import Fraction

import boto3
import pytest
from andaaz import saved_parts, stages, store
from andaaz.checker import read_answer
from andaaz.contracts import Label, from_plain, to_plain
from andaaz.draft import DraftFailedItsCheck, build_draft
from andaaz.finishing import Outcome
from andaaz.labeller_rules import label_segments
from andaaz.recipe_items import RecipeSaver, SaveNotFinished, StaleRun, items_of
from andaaz.saved_parts import PartTimes, SavedRecipe
from andaaz.second_opinion import FixedAnswers
from andaaz.view import LabelledPart
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from checker_helpers import full_label, labelled_recipe, parts_from, raw_labels, segment
from finish_helpers import (
    BUCKET,
    RECIPE,
    FakeStepFunctions,
    make_bucket,
    make_table,
    meta_of,
    put_recipe,
    starter,
)
from functions.build.app import Building
from functions.join.app import Joining
from model_fakes import Clock
from moto import mock_aws

ONE = ("नमस्ते दोस्तों", "आज हम मटर पुलाव बनाएंगे", "कढ़ाई में दो चम्मच तेल डालो", "अब इसमें प्याज डालो")
TWO = ("सुनहरा होने तक", "एक चम्मच नमक डालो", "थोड़ी देर पकाओ")


@pytest.fixture
def env(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        yield make_table(), make_bucket()


def save_part(s3, number, sentences, **checked):
    """What the check step leaves in stages/ for one part."""
    segments = [segment(sentence, n, number) for n, sentence in enumerate(sentences, start=1)]
    answer = label_segments(segments)
    labels, _ = read_answer(answer, number)
    keys = {name: store.stage_key(RECIPE, number, name) for name in ("segments", "checked")}
    stages.write_json(s3, BUCKET, keys["segments"], {"segments": [to_plain(row) for row in segments]})
    stages.write_json(s3, BUCKET, keys["checked"], {
        "labels_version": saved_parts.LABELS_VERSION, "labels": to_plain(labels), "ask_about": [],
        "not_understood": [{"segment_id": f"P{number}{row['segment_id']}"} for row in answer["unplaced"]],
        **checked})
    return {"status": "checked", "segments_key": keys["segments"], "checked_key": keys["checked"],
            "audio_seconds": 120}


def start(env, *parts, **meta):
    """Finish is tapped, and the run's input comes back as Step Functions would pass it on."""
    table, s3 = env
    rows = [part if isinstance(part, dict) else save_part(s3, number, part)
            for number, part in enumerate(parts, start=1)]
    put_recipe(table, rows, finish_requested=True, **meta)
    stepfunctions = FakeStepFunctions()
    assert starter(table, stepfunctions).try_start(RECIPE) is Outcome.STARTED
    return json.loads(stepfunctions.started[0]["input"])


def run(env, event, make_saver=None, **join_options):
    joined = Joining(*env, BUCKET, **join_options).run(event)
    return Building(*env, BUCKET, make_saver).run({**event, "joined_key": joined["joined_key"]})


def rows(table, prefix):
    return table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE))
                       & Key("sk").begins_with(prefix))["Items"]


def everything(table):
    return {item["sk"]: item for item in
            table.query(KeyConditionExpression=Key("pk").eq(store.recipe_pk(RECIPE)))["Items"]}


# ---- the whole run ----

def test_two_parts_become_one_recipe_with_the_cue_joined_once(env):
    table, s3 = env
    result = run(env, start(env, ONE, TWO))
    meta = meta_of(table)
    assert meta["title"] == "मटर पुलाव" and meta["servings"] is None  # two fields, never mixed
    assert meta["status"] == "processing"  # the state machine moves it to review, after this
    steps = rows(table, "STEP#")
    assert steps[0]["sentences"] == [ONE[2], ONE[3]]
    assert steps[0]["cue_segments"] == ["P2S1"]
    assert sum("P2S1" in step["cue_segments"] for step in steps) == 1
    assert result["phase_count"] == len(rows(table, "PHASE#")) == 2
    draft = stages.read_json(s3, BUCKET, meta["draft_key"])
    assert meta["draft_key"] == f"drafts/{RECIPE}/draft.json" and draft["title"] == "मटर पुलाव"
    assert len(draft["lines"]) == len(rows(table, "LINE#")) == 7


def test_lines_know_their_phase_and_keep_her_words(env):
    run(env, start(env, ONE, TWO))
    oil = next(line for line in rows(env[0], "LINE#") if line["ingredient"] == "तेल")
    assert (oil["her_words"], oil["amount_text"], int(oil["phase"])) == (ONE[2], "दो चम्मच", 1)


def test_every_question_is_saved_in_the_order_it_is_asked(env):
    run(env, start(env, ("कढ़ाई में एक चुटकी हींग डालो", "35 कटोरी पानी डालो")))
    questions = rows(env[0], "QUESTION#")
    assert questions and [int(q["question_number"]) for q in questions] == list(range(1, len(questions) + 1))
    assert [int(q["priority"]) for q in questions] == sorted(int(q["priority"]) for q in questions)
    assert questions[-1]["kind"] == "title_not_clear" and questions[-1]["segment_id"] is None
    assert all(q["clip_end"] is not None for q in questions if q["segment_id"])
    meta = meta_of(env[0])
    assert meta["title"] == "" and int(meta["question_count"]) == len(questions)


def test_a_part_she_went_on_without_is_named_and_nothing_crosses_the_gap(env):
    table, s3 = env
    event = start(env, ONE, {"status": "failed", "left_out": True}, save_part(s3, 3, TWO))
    assert (event["parts"], event["missing_parts"]) == ([1, 3], [2])
    run(env, event)
    draft = stages.read_json(s3, BUCKET, store.draft_key(RECIPE))
    assert draft["missing_parts"] == [2]
    assert draft["waiting"] == [{"segment_id": "P3S1", "why": "cue_without_step"}]
    assert "cue_has_a_step" in {q["kind"] for q in rows(table, "QUESTION#")}


def test_a_part_saved_before_the_rules_changed_is_labelled_again_without_transcribe(env):
    table, s3 = env
    old = save_part(s3, 1, ("कढ़ाई में 12 चम्मच जीरा डालो",))
    wrong = full_label("S1", {"type": "not_about_recipe"})
    stages.write_json(s3, BUCKET, old["checked_key"], {"labels": [wrong], "not_understood": []})
    run(env, start(env, old))
    joined = stages.read_json(s3, BUCKET, store.recipe_stage_key(RECIPE, "joined"))
    assert joined["relabelled"] == [1]
    assert "misheard_amount" in {q["kind"] for q in rows(table, "QUESTION#")}


def test_a_forgotten_item_moves_only_after_the_second_opinion_said_yes(env):
    table, s3 = env
    said = ("कढ़ाई में तेल डालो", "अब इसमें प्याज डालो", "अरे जीरा तो पहले डालना था")
    event = start(env, said)
    run(env, event, opinion=FixedAnswers(default="yes"))
    opinions = stages.read_json(s3, BUCKET, store.recipe_stage_key(RECIPE, "joined"))["opinions"]
    moved = [step["moved_here"] for step in rows(table, "STEP#") if step["moved_here"]]
    assert opinions == {"P1S3": "yes"} and moved == [["P1S3"]]
    run(env, event, opinion=FixedAnswers(default="no"))
    assert [step for step in rows(table, "STEP#") if step["moved_here"]] == []
    assert any(q["segment_id"] == "P1S3" for q in rows(table, "QUESTION#"))


def test_a_run_that_is_not_the_current_one_changes_nothing(env):
    table, _ = env
    event = start(env, ONE)
    before = everything(table)
    for stale in ({**event, "attempt": 7}, {**event, "attempt": 0}):
        with pytest.raises(StaleRun):
            Joining(*env, BUCKET).run(stale)
        with pytest.raises(StaleRun):
            Building(*env, BUCKET).run({**stale, "joined_key": "x"})
    assert everything(table) == before


def test_her_words_are_never_logged(env, caplog):
    caplog.set_level(logging.DEBUG, logger="root")
    run(env, start(env, ONE, TWO))
    text = " ".join(record.getMessage() for record in caplog.records if record.name == "root")
    assert "joined:" in text and "draft saved:" in text
    assert not any(word in text for sentence in (*ONE, *TWO) for word in sentence.split())


# ---- servings: her words against her tap ----

PEOPLE = (*ONE, "4 लोगों के लिए")


@pytest.mark.parametrize("said, tapped, saved", [
    (PEOPLE, None, "4"), (PEOPLE, 4, "4"), (ONE, 3, "3"), (ONE, None, None), (PEOPLE, 3, None),
])
def test_servings_are_hers_or_empty(env, said, tapped, saved):
    table, _ = env
    run(env, start(env, said, **({"servings_answer": tapped} if tapped else {})))
    servings = meta_of(table)["servings"]
    assert (servings["low"] if servings else None) == saved
    asked = [q for q in rows(table, "QUESTION#") if q["kind"] == "servings_not_clear"]
    assert len(asked) == (1 if said is PEOPLE and tapped == 3 else 0)
    if asked:
        assert asked[0]["choices"] == ["4", "3"] and asked[0]["prefilled"] is None


# ---- saving, with a table that cannot keep up ----

def too_fast(operation):
    return ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": ""}}, operation)


class BusyTable:
    """The mocked table, whose writes are refused, or only partly taken, when the plan says so."""

    def __init__(self, table, plan):
        self._table, self.name, self.plan, self.calls = table, table.name, iter(plan), []
        self.meta = self
        self.client = self

    def __getattr__(self, name):
        return getattr(self._table, name)

    def batch_write_item(self, RequestItems):
        requests = RequestItems[self.name]
        what = next(self.plan, "ok")
        self.calls.append((what, len(requests)))
        if what == "refused":
            raise too_fast("BatchWriteItem")
        taken = requests[:len(requests) // 2] if what == "half" else requests
        self._table.meta.client.batch_write_item(RequestItems={self.name: taken})
        return {"UnprocessedItems": {self.name: requests[len(taken):]} if len(taken) < len(requests) else {}}


def saver_for(busy, clock, seconds=240):
    return lambda: RecipeSaver(busy, seconds, sleep=clock.sleep, clock=clock)


def clean_result(env):
    """What an undisturbed run leaves behind, and the event to run it again."""
    event = start(env, ONE, TWO)
    run(env, event)
    wanted = everything(env[0])
    for sk in wanted:
        if sk.split("#")[0] in {"LINE", "STEP", "PHASE", "VESSEL", "QUESTION", "TIP", "PLAN"}:
            env[0].delete_item(Key={"pk": store.recipe_pk(RECIPE), "sk": sk})
    return event, wanted


def test_throttling_part_of_the_way_loses_nothing_and_writes_nothing_twice(env):
    event, wanted = clean_result(env)
    busy, clock = BusyTable(env[0], ["ok", "refused", "refused", "half", "half", "refused"]), Clock()
    counts = run(env, event, saver_for(busy, clock))
    assert everything(env[0]) == wanted
    assert [what for what, _ in busy.calls][:6] == ["ok", "refused", "refused", "half", "half", "refused"]
    assert counts["written"] == sum(1 for sk in wanted if sk.split("#")[0] in {
        "LINE", "STEP", "PHASE", "VESSEL", "QUESTION", "TIP", "PLAN"}) > 10
    assert clock.slept[:2] == [0.5, 1.0]  # waits longer each time it is refused
    assert max(size for _, size in busy.calls) <= 10


def test_when_one_run_is_too_short_the_next_goes_on_where_it_stopped(env):
    event, wanted = clean_result(env)
    clock = Clock()
    busy = BusyTable(env[0], ["ok", *["refused"] * 500])
    with pytest.raises(SaveNotFinished):
        run(env, event, saver_for(busy, clock, seconds=30))
    half_way = everything(env[0])
    assert 0 < sum(sk.startswith("LINE#") for sk in half_way) <= 10
    assert half_way["META"]["status"] == "processing" and clock.now < 30
    counts = run(env, event, saver_for(BusyTable(env[0], []), Clock()))
    assert everything(env[0]) == wanted
    assert counts["unchanged"] == 10  # the batch that was taken before the table got busy


def test_throttled_reads_and_the_last_write_are_waited_for_too(env):
    event, wanted = clean_result(env)
    clock, refusals = Clock(), {"query": 2, "update_item": 2}

    class SlowTable(BusyTable):
        def _maybe(self, name, kwargs):
            if refusals[name]:
                refusals[name] -= 1
                raise too_fast(name)
            return getattr(self._table, name)(**kwargs)

        def query(self, **kwargs):
            return self._maybe("query", kwargs)

        def update_item(self, **kwargs):
            return self._maybe("update_item", kwargs)

    run(env, event, saver_for(SlowTable(env[0], []), clock))
    assert everything(env[0]) == wanted and len(clock.slept) == 4


def test_any_other_error_is_not_waited_for(env):
    event, _ = clean_result(env)
    clock = Clock()

    class Forbidden(BusyTable):
        def batch_write_item(self, RequestItems):
            raise ClientError({"Error": {"Code": "AccessDeniedException", "Message": ""}}, "BatchWriteItem")

    with pytest.raises(ClientError):
        run(env, event, saver_for(Forbidden(env[0], []), clock))
    assert clock.slept == []


def test_running_it_again_writes_nothing(env):
    event = start(env, ONE, TWO)
    first = run(env, event)
    before = everything(env[0])
    again = run(env, event)
    assert first["written"] > 0 and (again["written"], again["removed"]) == (0, 0)
    assert everything(env[0]) == before


def test_items_left_over_from_an_earlier_try_are_removed(env):
    table, _ = env
    event = start(env, ONE)
    for sk in ("LINE#1777", "STEP#099", "PHASE#09", "VESSEL#Q", "QUESTION#099"):
        table.put_item(Item={"pk": store.recipe_pk(RECIPE), "sk": sk})
    run(env, event)
    assert not {"LINE#1777", "STEP#099", "PHASE#09", "VESSEL#Q", "QUESTION#099"} & set(everything(table))
    assert "PART#01" in everything(table)


def test_a_run_that_was_overtaken_does_not_write_the_title(env):
    table, s3 = env
    event = start(env, ONE)
    joined = Joining(*env, BUCKET).run(event)

    class Overtaken(RecipeSaver):
        def _write(self, requests):
            table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": "META"},
                              UpdateExpression="SET finish_attempt = :two", ExpressionAttributeValues={":two": 2})

    with pytest.raises(StaleRun):
        Building(table, s3, BUCKET, lambda: Overtaken(table, 10)).run({**event, **joined})
    assert "title" not in meta_of(table)


# ---- nothing unchecked gets through ----

def test_a_label_that_fails_the_whole_check_goes_back_to_not_understood():
    labels = raw_labels("labels_dal_tadka")
    labels["P1S6"]["linked_segment"] = "S99"
    draft = build_draft(SavedRecipe(parts=parts_from("labels_dal_tadka", labels)))
    assert [row["segment_id"] for row in draft.not_understood] == ["P1S6"]
    assert [q.segment_id for q in draft.questions if q.kind == "labeller_unsure"] == ["P1S6"]


def test_a_recipe_with_no_words_is_not_saved_as_an_empty_one():
    with pytest.raises(DraftFailedItsCheck):
        build_draft(SavedRecipe(parts=[LabelledPart(1, (), ())]))


def test_an_error_names_the_rule_and_the_line_but_not_her_words(monkeypatch):
    from andaaz import draft
    from andaaz.checker.view import Issue, Level

    monkeypatch.setattr(draft, "check_phases", lambda *_: [
        Issue("step_is_hers", Level.FAILED, "प्याज डालो", "P1S1")])
    with pytest.raises(DraftFailedItsCheck) as error:
        build_draft(SavedRecipe(parts=labelled_recipe("कढ़ाई में प्याज डालो")))
    assert str(error.value) == "P1S1 [step_is_hers]"


# ---- grams ----

def test_grams_are_saved_only_where_her_own_words_give_the_size():
    draft = build_draft(SavedRecipe(parts=labelled_recipe(
        "एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो", "दो कटोरी दाल डालो")))
    by_name = {line.ingredient: line.line_number for line in draft.lines if line.ingredient}
    assert list(draft.grams) == [by_name["चावल"]]
    (saved,) = [row["grams"] for row in items_of(draft, RECIPE).values() if "grams" in row]
    assert Fraction(saved["low"]) < 400 < Fraction(saved["high"])


# ---- times "in her recording" ----

PIECES = [PartTimes(1, 0, 540, True), PartTimes(2, 540, 540, True)]
APART = [PartTimes(1, 0, 540), PartTimes(2, 0, 540)]


def across(times, edited=False, missing=()):
    """Onions at 40 s of part 1, next add in part 2 at 20 s."""
    segments = {1: [segment(s, n, 1) for n, s in enumerate(
        ("नमस्ते दोस्तों", "नमस्ते", "नमस्ते", "कढ़ाई में प्याज डालो"), start=1)],
        2: [segment(s, n, 2) for n, s in enumerate(("सुनहरा होने तक", "टमाटर डालो"), start=1)]}
    parts = []
    for number, rows_ in segments.items():
        labels = [from_plain(Label, label) for label in label_segments(rows_)["labels"]]
        if number == 2:
            labels = [from_plain(Label, {**to_plain(label), "linked_segment": "P1S4"})
                      if label.type == "done_when_cue" else label for label in labels]
        parts.append(LabelledPart(number, tuple(rows_), tuple(labels)))
    return build_draft(SavedRecipe(parts=parts, times=times, missing_parts=list(missing)), edited=edited).durations


def test_pieces_of_one_upload_share_a_clock():
    assert across(PIECES) == {"P2S1": 520.0}  # 540 + 20 - 40


@pytest.mark.parametrize("options", [
    pytest.param({"times": APART}, id="recorded_one_after_the_other"),
    pytest.param({"times": [PartTimes(1, 0, 540), PartTimes(2, 540, 540)]}, id="not_pieces_of_one_upload"),
    pytest.param({"times": PIECES, "edited": True}, id="edited_recording"),
    pytest.param({"times": []}, id="nothing_known_about_the_parts"),
    pytest.param({"times": PIECES, "missing": (1,)}, id="something_is_missing"),
])
def test_otherwise_there_is_no_time_at_all(options):
    assert across(**options) == {}


def test_an_edited_recording_has_no_times_inside_a_part_either():
    recipe = SavedRecipe(parts=labelled_recipe("कढ़ाई में प्याज डालो", "सुनहरा होने तक", "टमाटर डालो"))
    assert build_draft(recipe).durations == {"P1S2": 20.0}
    assert build_draft(recipe, edited=True).durations == {}


def test_the_region_is_never_anything_but_sydney(env):
    assert boto3.session.Session().region_name == "ap-southeast-2"


def test_what_the_join_model_did_reaches_the_recipe_record(env):
    import dataclasses

    from andaaz.join import join

    event = start(env, ONE, TWO)
    run(env, event, join_parts=lambda parts, held: dataclasses.replace(join(parts, held), model_status="unavailable"))
    assert meta_of(env[0])["join_model_status"] == "unavailable"
