"""S10 step 2: the finish run starts exactly once, whichever came last. No AWS: moto."""

import json
from datetime import timedelta

import pytest
from andaaz import partstate, store
from andaaz.finishing import FinishNotStarted, Outcome
from finish_helpers import (
    BUCKET,
    FINISH_ARN,
    NOW,
    PART_ARN,
    RECIPE,
    TOKEN,
    FakeStepFunctions,
    make_api,
    make_bucket,
    make_table,
    meta_of,
    part_of_table,
    put_recipe,
    starter,
)
from functions.transcribe.app import Transcriber
from moto import mock_aws


@pytest.fixture
def env(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        yield make_table(), make_bucket(), FakeStepFunctions()


def call(api, method, path, token=TOKEN):
    answer = api.handle({"requestContext": {"http": {"method": method}}, "rawPath": path,
                         "headers": {"x-edit-token": token}, "body": None})
    return answer["statusCode"], json.loads(answer["body"])


def tap_finish(env, now=NOW):
    return call(make_api(*env, now), "POST", f"/recipes/{RECIPE}/finish")


def last_part_done(env, number, status="checked"):
    """What the part run does: its own status first, then the question."""
    table, _, stepfunctions = env
    partstate.set_part(table, RECIPE, number, status)
    return starter(table, stepfunctions).try_start(RECIPE)


# ---- the race, both ways round ----

def test_finish_tapped_first_then_the_last_part_is_done(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked", "transcribing"])
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "recording"})
    assert stepfunctions.started == []
    assert last_part_done(env, 2) is Outcome.STARTED
    assert meta_of(table)["status"] == "processing" and len(stepfunctions.started) == 1


def test_the_last_part_is_done_first_then_finish_is_tapped(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked", "transcribing"])
    assert last_part_done(env, 2) is Outcome.NOT_ASKED
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "processing"})
    (run,) = stepfunctions.started
    assert run["arn"] == FINISH_ARN and run["name"] == f"{RECIPE}-1"
    assert json.loads(run["input"]) == {
        "recipe_id": RECIPE, "pk": store.recipe_pk(RECIPE), "attempt": 1, "parts": [1, 2], "missing_parts": []}


def test_when_both_look_at_the_same_moment_only_one_starts(env):
    """Both have read "recording" and every part checked; then both try to move the status."""
    table, _, stepfunctions = env
    put_recipe(table, ["checked"], finish_requested=True)
    first, second = starter(table, stepfunctions), starter(table, stepfunctions)
    claim, outcomes = second._claim, []

    def other_one_wins_first(*args):
        outcomes.append(first.try_start(RECIPE))
        return claim(*args)

    second._claim = other_one_wins_first
    outcomes.append(second.try_start(RECIPE))
    assert outcomes == [Outcome.STARTED, Outcome.LOST] and len(stepfunctions.started) == 1


def test_tapping_again_while_it_is_made_starts_nothing(env):
    put_recipe(env[0], ["checked"])
    tap_finish(env)
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "processing"})
    assert len(env[2].started) == 1


@pytest.mark.parametrize("status", ["review", "published"])
def test_a_recipe_that_is_made_is_not_made_again(env, status):
    put_recipe(env[0], ["checked"], status=status, finish_requested=True)
    assert starter(env[0], env[2]).try_start(RECIPE) is Outcome.ALREADY
    assert tap_finish(env) == (200, {"finish_requested": True, "status": status})
    assert env[2].started == []


def test_a_part_added_between_reading_and_starting_stops_the_start(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked"], finish_requested=True)
    run = starter(table, stepfunctions)
    claim = run._claim

    def she_goes_on_recording_first(*args):
        table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.META_SK},
                          UpdateExpression="SET part_count = part_count + :one, finish_requested = :no",
                          ExpressionAttributeValues={":one": 1, ":no": False})
        return claim(*args)

    run._claim = she_goes_on_recording_first
    assert run.try_start(RECIPE) is Outcome.LOST
    assert meta_of(table)["status"] == "recording" and stepfunctions.started == []


def test_a_part_discarded_between_reading_and_starting_stops_the_start(env):
    """Her tap still counts, so only the number of parts shows that the recipe changed."""
    table, _, stepfunctions = env
    put_recipe(table, ["checked", "checked"], finish_requested=True)
    run = starter(table, stepfunctions)
    claim = run._claim

    def the_last_part_goes_first(*args):
        table.update_item(Key={"pk": store.recipe_pk(RECIPE), "sk": store.META_SK},
                          UpdateExpression="SET part_count = :one", ExpressionAttributeValues={":one": 1})
        return claim(*args)

    run._claim = the_last_part_goes_first
    assert run.try_start(RECIPE) is Outcome.LOST and stepfunctions.started == []


# ---- what it waits for ----

@pytest.mark.parametrize("parts", [
    pytest.param(["checked", "transcribing"], id="still_being_read"),
    pytest.param(["checked", "failed"], id="failed_and_not_left_out"),
    pytest.param(["checked", "retrying"], id="being_tried_again"),
    pytest.param(["checked", {"status": "uploading", "upload_complete": False}], id="not_sent"),
    pytest.param([{"status": "failed", "left_out": True}], id="nothing_left_to_use"),
    pytest.param([{"status": "checked", "piece_of_whole": True, "offset_seconds": 0, "audio_seconds": 540,
                   "whole_seconds": 1080}], id="half_of_a_cut_upload_is_missing"),
])
def test_it_waits_while_anything_is_open(env, parts):
    put_recipe(env[0], parts, finish_requested=True)
    assert starter(env[0], env[2]).try_start(RECIPE) is Outcome.WAITING
    assert meta_of(env[0])["status"] == "recording" and env[2].started == []


def test_a_start_that_fails_puts_the_status_back_and_a_later_try_works(env):
    table, _, stepfunctions = env
    stepfunctions.failing = 1
    put_recipe(table, ["checked"], finish_requested=True)
    with pytest.raises(FinishNotStarted):
        starter(table, stepfunctions).try_start(RECIPE)
    assert meta_of(table)["status"] == "recording" and meta_of(table)["finish_requested"] is True
    assert starter(table, stepfunctions).try_start(RECIPE) is Outcome.STARTED


def test_when_the_start_fails_her_tap_is_still_a_yes(env):
    put_recipe(env[0], ["checked"])
    env[2].failing = 1
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "recording"})
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "processing"})


def test_a_run_that_was_started_though_the_answer_got_lost_counts_as_started(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked"], finish_requested=True)
    stepfunctions.started.append({"arn": FINISH_ARN, "name": f"{RECIPE}-1", "input": ""})
    assert starter(table, stepfunctions).try_start(RECIPE) is Outcome.STARTED
    assert meta_of(table)["status"] == "processing"


# ---- after a run that failed, or stopped without a word ----

def test_a_failed_run_is_only_tried_again_when_she_asks(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked"], status="finish_failed", finish_requested=True, finish_attempt=1)
    assert starter(table, stepfunctions).try_start(RECIPE) is Outcome.ALREADY
    assert tap_finish(env) == (200, {"finish_requested": True, "status": "processing"})
    assert stepfunctions.started[0]["name"] == f"{RECIPE}-2" and meta_of(table)["finish_attempt"] == 2


@pytest.mark.parametrize("minutes, shown", [(59, "processing"), (61, "finish_failed")])
def test_a_run_with_no_end_after_an_hour_counts_as_failed(env, minutes, shown):
    started = (NOW - timedelta(minutes=minutes)).isoformat()
    put_recipe(env[0], ["checked"], status="processing", finish_requested=True, finish_attempt=1,
               finish_started_at=started)
    assert call(make_api(*env), "GET", f"/recipes/{RECIPE}")[1]["status"] == shown
    tap_finish(env)
    assert len(env[2].started) == (1 if shown == "finish_failed" else 0)


def test_a_part_with_no_progress_for_an_hour_counts_as_failed(env):
    old = (NOW - timedelta(minutes=61)).isoformat()
    put_recipe(env[0], ["checked", {"status": "transcribing", "progress_at": old}])
    parts = call(make_api(*env), "GET", f"/recipes/{RECIPE}")[1]["parts"]
    assert [part["status"] for part in parts] == ["checked", "failed"]
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/leave-out")[0] == 200
    assert part_of_table(env[0], 2)["status"] == "failed"  # it does not come back to life


# ---- going on without a part ----

def test_leaving_out_the_failed_part_starts_the_recipe_and_is_written_down(env):
    put_recipe(env[0], ["checked", "failed"], finish_requested=True)
    status, answer = call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/leave-out")
    assert (status, answer["status"]) == (200, "processing")
    run = json.loads(env[2].started[0]["input"])
    assert (run["parts"], run["missing_parts"]) == ([1], [2])
    assert call(make_api(*env), "GET", f"/recipes/{RECIPE}")[1]["missing_parts"] == [2]


def test_leaving_out_before_finish_only_notes_it(env):
    put_recipe(env[0], ["checked", "failed"])
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/leave-out")[1]["status"] == "recording"
    assert env[2].started == [] and part_of_table(env[0], 2)["left_out"] is True


@pytest.mark.parametrize("parts, number, error", [
    (["checked", "transcribing"], 2, "part_has_not_failed"),
    (["checked", "checked"], 2, "part_has_not_failed"),
    (["failed"], 1, "nothing_would_be_left"),
    (["failed", "failed"], 1, "nothing_would_be_left"),
])
def test_only_a_failed_part_can_be_left_out_and_never_the_last_one(env, parts, number, error):
    put_recipe(env[0], parts)
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/{number}/leave-out") == (409, {"error": error})


@pytest.mark.parametrize("action", ["retry", "leave-out"])
def test_the_new_routes_need_the_token_and_a_real_part(env, action):
    put_recipe(env[0], ["checked", "failed"])
    api = make_api(*env)
    assert call(api, "POST", f"/recipes/{RECIPE}/parts/2/{action}", token="wrong")[0] in {403, 404}
    assert call(api, "POST", f"/recipes/{RECIPE}/parts/3/{action}")[0] == 404
    assert env[2].started == []


# ---- trying a failed part again ----

READY = {"status": "failed", "audio_key": "audio/x/part-02.flac", "audio_seconds": 300, "failure": "X"}


def test_a_retry_starts_from_the_saved_audio(env):
    put_recipe(env[0], ["checked", READY], finish_requested=True)
    status, answer = call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")
    assert (status, answer) == (200, {"part_number": 2, "status": "retrying", "retries_left": 1})
    (run,) = env[2].started
    sent = json.loads(run["input"])
    assert run["arn"] == PART_ARN and sent["retry"] is True
    (piece,) = sent["audio"]["pieces"]
    assert piece["audio"] == {"audio_key": "audio/x/part-02.flac", "audio_seconds": 300.0}
    assert piece["part"]["part_number"] == 2 and "transcribe_key" not in piece["part"]
    assert "failure" not in part_of_table(env[0], 2)
    assert last_part_done(env, 2) is Outcome.STARTED


def test_a_part_whose_transcript_is_saved_never_pays_for_transcribe_again(env):
    put_recipe(env[0], ["checked", {**READY, "transcribe_key": "stages/x/part-02.transcribe.json"}])
    call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")
    (piece,) = json.loads(env[2].started[0]["input"])["audio"]["pieces"]

    class NoTranscribe:
        def __getattr__(self, name):
            raise AssertionError("Transcribe was called")

    transcriber = Transcriber(env[0], NoTranscribe(), BUCKET, None)
    state = transcriber.start({**piece, "execution_id": "run-2"})
    assert state["status"] == "COMPLETED" and state["output_key"] == "stages/x/part-02.transcribe.json"
    assert transcriber.poll({**piece, "transcribe": state}) == state


def test_a_part_without_saved_audio_starts_from_her_recording(env):
    put_recipe(env[0], ["checked", "failed"])
    call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")
    assert json.loads(env[2].started[0]["input"]) == {"object": {"key": store.raw_part_key(RECIPE, 2)}}


def test_a_part_is_tried_again_twice_at_most(env):
    put_recipe(env[0], ["checked", READY])
    for left in (1, 0):
        assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")[1]["retries_left"] == left
        partstate.set_part(env[0], RECIPE, 2, "failed")
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry") == (409, {"error": "no_retries_left"})
    assert len({run["name"] for run in env[2].started}) == 2


def test_two_taps_at_once_start_one_run(env):
    put_recipe(env[0], ["checked", READY])
    call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry") == (
        409, {"error": "part_has_not_failed"})
    assert len(env[2].started) == 1


def test_a_recording_over_the_limit_is_not_tried_again(env):
    put_recipe(env[0], ["checked", {**READY, "failure_code": "over_60_minutes"}])
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry") == (409, {"error": "no_retries_left"})


def test_a_retry_that_could_not_start_leaves_the_part_failed_with_its_tries(env):
    put_recipe(env[0], ["checked", READY])
    env[2].failing = 1
    assert call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry") == (503, {"error": "try_again"})
    part = part_of_table(env[0], 2)
    assert part["status"] == "failed" and int(part["retries"]) == 0


def test_trying_again_takes_back_that_it_was_left_out(env):
    put_recipe(env[0], ["checked", {**READY, "left_out": True}])
    call(make_api(*env), "POST", f"/recipes/{RECIPE}/parts/2/retry")
    assert "left_out" not in part_of_table(env[0], 2)


# ---- the other routes that can be the last thing it waited for ----

def test_discarding_the_part_it_waited_for_starts_the_recipe(env):
    put_recipe(env[0], ["checked", "failed"], finish_requested=True)
    assert call(make_api(*env), "DELETE", f"/recipes/{RECIPE}/parts/last") == (200, {"part_count": 1})
    assert json.loads(env[2].started[0]["input"])["parts"] == [1]


def test_discarding_the_only_part_starts_nothing(env):
    put_recipe(env[0], ["checked"], finish_requested=True)
    assert call(make_api(*env), "DELETE", f"/recipes/{RECIPE}/parts/last") == (200, {"part_count": 0})
    assert env[2].started == []


def test_a_part_is_never_deleted_under_a_run_that_just_started(env):
    table, _, stepfunctions = env
    put_recipe(table, ["checked", "checked"], finish_requested=True)
    api = make_api(*env)
    load = api._parts

    def finish_wins_here(recipe_id):
        parts = load(recipe_id)
        starter(table, stepfunctions).try_start(recipe_id)
        return parts

    api._parts = finish_wins_here
    assert call(api, "DELETE", f"/recipes/{RECIPE}/parts/last") == (409, {"error": "recipe_not_recording"})
    assert part_of_table(table, 2)["status"] == "checked" and len(stepfunctions.started) == 1
