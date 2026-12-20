"""S13: the picture model client and chooser. No network: every reply is fake."""

import base64
import json

import pytest
from andaaz import model_client, vision
from andaaz.frames import Shot
from andaaz.model_client import BadAnswer
from jsonschema import Draft202012Validator
from model_fakes import client_with, reply


def shots(count):
    return [Shot(float(n), f"frames/r/part-01/t{n:07d}.jpg", 100.0, 200.0) for n in range(count)]


def test_the_default_picture_model_is_the_one_groq_lists_for_images_and_it_is_off_by_default(monkeypatch):
    assert model_client.DEFAULT_VISION_MODEL == "qwen/qwen3.8-27b"
    assert model_client.MOST_IMAGES_PER_REQUEST == 3
    monkeypatch.delenv("VISION", raising=False)
    assert vision.setting() == "off"
    monkeypatch.setenv("VISION", "model")
    assert vision.setting() == "model"
    monkeypatch.setenv("VISION", "maybe")
    with pytest.raises(ValueError):
        vision.setting()


def test_the_pictures_go_numbered_as_base64_with_json_mode_and_a_token_limit():
    client = client_with(reply({"picture": 2, "reason": "oil at the edge, no steam"}))
    choose = vision.chooser(client, lambda key: b"JPEG" + key.encode())
    choice = choose("tel chhod de", shots(3))
    assert (choice.position, choice.reason) == (1, "oil at the edge, no steam")
    (request,) = client.fake_send.requests
    assert request["response_format"] == {"type": "json_object"}
    assert request["max_completion_tokens"] == vision.CHOOSE_TOKENS
    content = request["messages"][1]["content"]
    pictures = [part for part in content if part["type"] == "image_url"]
    assert len(pictures) == 3
    assert base64.b64decode(pictures[0]["image_url"]["url"].split(",", 1)[1]).startswith(b"JPEG")
    assert [part["text"] for part in content if part["type"] == "text"][1:] == [
        "Picture 1:", "Picture 2:", "Picture 3:"]


def test_zero_means_none_is_clear_and_a_number_that_was_not_shown_is_refused():
    client = client_with(reply({"picture": 0, "reason": "all steamy"}), reply({"picture": 4, "reason": "x"}))
    choose = vision.chooser(client, lambda key: b"x")
    assert choose("cue", shots(3)).position is None
    with pytest.raises(BadAnswer):
        choose("cue", shots(3))


def test_more_than_three_pictures_never_go_in_one_request_and_a_bad_shape_is_refused():
    client = client_with(reply({"picture": 1}))
    with pytest.raises(ValueError):
        client.look("t", "p", "q", [b"x"] * 4, model_client.read_schema("frame_choice"), 100, client.deadline(5))
    with pytest.raises(BadAnswer):
        client.look("t", "p", "q", [b"x"], model_client.read_schema("frame_choice"), 100, client.deadline(5))


def test_look_gives_a_short_description_without_judging_doneness():
    client = client_with(reply({"pan_visible": True, "blocked_by": "steam", "sees": "masala in a kadhai " * 30}))
    seen = vision.look(client, b"x")
    assert seen["blocked_by"] == "steam" and len(seen["sees"]) <= vision.MAX_REASON_CHARS


def test_the_schemas_are_valid_json_schema_and_the_prompt_never_lets_it_judge_doneness():
    for name in ("frame_choice", "frame_look"):
        Draft202012Validator.check_schema(model_client.read_schema(name))
    prompt = model_client.read_prompt("frames")
    assert "never say whether the food is done" in prompt.lower()
    assert json.dumps(prompt).count("\u2014") == 0
