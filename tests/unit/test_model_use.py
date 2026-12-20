"""What the page is told about the model: the setting (for the privacy notice) and what happened to
one recipe (off, on, rules only). No AWS except moto."""

import re

import pytest
from andaaz import saved_parts
from andaaz.checker import LabelledPart
from andaaz.model_use import MODEL_SETTINGS, in_use, setting_from
from finish_helpers import (
    RECIPE,
    TOKEN,
    FakeStepFunctions,
    make_api,
    make_bucket,
    make_table,
    put_recipe,
)
from moto import mock_aws

OFF_ENV = {"LABELLER": "rules", "JOINER": "rules", "SECOND_OPINION": "unsure", "AGENT": "rules",
           "TRANSLATOR": "rules", "VISION": "off"}


# ---- the setting, for the notice before a recipe exists ----

def test_with_everything_on_rules_the_model_is_off():
    assert setting_from(OFF_ENV) == "off"


@pytest.mark.parametrize("name, value", [("LABELLER", "rules_plus_model"), ("JOINER", "model"),
                                         ("SECOND_OPINION", "model"), ("AGENT", "model"),
                                         ("TRANSLATOR", "model"), ("VISION", "model")])
def test_any_one_setting_that_uses_a_model_makes_it_on(name, value):
    assert setting_from({**OFF_ENV, name: value}) == "on"
    assert setting_from({**OFF_ENV, name: f" {value.upper()} "}) == "on"


@pytest.mark.parametrize("missing", list(MODEL_SETTINGS))
def test_when_it_cannot_be_told_the_notice_is_shown(missing):
    env = {name: value for name, value in OFF_ENV.items() if name != missing}
    assert setting_from(env) == "on"
    assert setting_from({}) == "on"


def test_a_setting_nobody_knows_is_off_only_when_all_are_known_and_not_a_model():
    assert setting_from({**OFF_ENV, "LABELLER": "stub"}) == "off"


# ---- what happened to one recipe ----

@pytest.mark.parametrize("setting, labeller, join, expected", [
    ("off", ["rules", "rules"], "not_asked", "off"),
    ("off", [None, None], None, "off"),
    ("on", ["rules"], "not_asked", "on"),  # on, and nothing asked yet
    ("on", ["rules_plus_model"], "not_asked", "on"),
    ("on", ["rules_plus_model:model_partly"], "not_asked", "on"),  # partly: not "rules only"
    ("on", ["rules_plus_model:model_unavailable"], "not_asked", "rules_only"),
    ("on", ["rules_plus_model:model_unavailable", "rules_plus_model:model_unavailable"], "unavailable", "rules_only"),
    ("on", ["rules_plus_model:model_unavailable"], "ok", "on"),  # one step did get its answer
    ("on", ["rules"], "unavailable", "rules_only"),
    ("on", ["rules"], "ok", "on"),
    ("off", ["rules_plus_model"], "not_asked", "on"),  # her recipe's own record wins over a setting changed since
    ("off", ["rules_plus_model:model_unavailable"], None, "rules_only"),
])
def test_what_the_recipe_record_says(setting, labeller, join, expected):
    assert in_use(setting, labeller, join) == expected


@pytest.mark.parametrize("agent, expected", [
    ("ok", "on"), ("unavailable", "rules_only"), ("no_plan", "rules_only"), ("not_needed", "on"), (None, "on")])
def test_the_agent_counts_like_the_other_steps(agent, expected):
    assert in_use("on", ["rules"], "not_asked", agent) == expected


# ---- through the API ----

@pytest.fixture
def env(monkeypatch):
    for name, value in (("AWS_DEFAULT_REGION", "ap-southeast-2"), ("AWS_ACCESS_KEY_ID", "testing"),
                        ("AWS_SECRET_ACCESS_KEY", "testing")):
        monkeypatch.setenv(name, value)
    with mock_aws():
        yield make_table(), make_bucket(), FakeStepFunctions()


def state(env, **settings):
    api = make_api(*env)
    for name, value in settings.items():
        setattr(api.settings, name, value)
    answer = api.handle({"requestContext": {"http": {"method": "GET"}}, "rawPath": f"/recipes/{RECIPE}",
                         "headers": {"x-edit-token": TOKEN}, "body": None})
    assert answer["statusCode"] == 200
    import json
    return json.loads(answer["body"])


def test_the_state_says_what_the_model_did(env):
    table, _, _ = env
    put_recipe(table, [{"status": "checked", "labeller_status": "rules_plus_model:model_unavailable"}],
               join_model_status="unavailable")
    assert state(env)["model"] == "rules_only"
    put_recipe(table, [{"status": "checked", "labeller_status": "rules_plus_model"}], join_model_status="not_asked")
    assert state(env)["model"] == "on"


def test_with_no_record_the_state_follows_the_setting(env):
    table, _, _ = env
    put_recipe(table, ["uploading"])
    assert state(env, model_setting="off")["model"] == "off"
    assert state(env, model_setting="on")["model"] == "on"
    assert state(env)["model"] == "on"  # the default is the side that shows the notice


def test_every_part_says_whether_it_had_speech(env):
    table, _, _ = env
    put_recipe(table, [{"status": "checked", "no_speech": True}, {"status": "checked", "no_speech": False},
                       {"status": "checked"}])  # a part saved before this field existed
    assert [part["no_speech"] for part in state(env)["parts"]] == [True, False, False]


def test_the_notice_setting_is_given_before_any_recipe_exists(env):
    api = make_api(*env)
    api.settings.model_setting = "off"
    answer = api.handle({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/cooks/cook-12345678/kitchen-set",
                         "headers": {}, "body": None})
    import json
    assert json.loads(answer["body"])["model_setting"] == "off"


# ---- the records the state reads are really written ----

def test_the_join_status_is_saved_with_the_recipe_and_old_files_still_load():
    recipe = saved_parts.SavedRecipe(parts=[LabelledPart(1, (), ())], join_model_status="unavailable")
    saved = saved_parts.to_saved(recipe)
    assert saved_parts.from_saved(saved).join_model_status == "unavailable"
    del saved["join_model_status"]
    assert saved_parts.from_saved(saved).join_model_status == "not_asked"


def test_the_api_function_is_told_the_settings_and_nothing_more_comes_with_them():
    from pathlib import Path
    template = (Path(__file__).parents[2] / "template.yaml").read_text(encoding="utf-8")
    api = template.split("  ApiFunction:")[1].split("Policies:")[0]
    for name, parameter in (("LABELLER", "Labeller"), ("JOINER", "Joiner"), ("SECOND_OPINION", "SecondOpinion"),
                            ("AGENT", "Agent"), ("TRANSLATOR", "Translator")):
        assert f"{name}: !Ref {parameter}" in api
    own = re.split(r"\n  \w+:\n    Type:", template.split("  ApiFunction:")[1])[0]
    assert "ssm:" not in own and "groq" not in own.lower()
