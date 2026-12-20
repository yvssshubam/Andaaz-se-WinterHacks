"""The translate step with HAND-WRITTEN model answers (none is real output; nothing here says how good
a model is). Rules alone, a good answer, a bad one, a retry, a model that is down, stale facts."""

import json

import pytest
from andaaz import translate
from andaaz.checker.translation import check_sentence
from andaaz.cook_memory import CookMemory
from andaaz.draft import build_draft
from andaaz.english import step_facts
from andaaz.rules import english_words as table
from andaaz.saved_parts import SavedRecipe
from checker_helpers import labelled_recipe
from model_fakes import client_with, refusal, reply

SENTENCES = ["paune do katori chawal daalo", "shatavari ek chutki daalo",
             "jab tak pyaaz sunehra na ho bhoon lo"]


def a_draft(*sentences):
    return build_draft(SavedRecipe(parts=labelled_recipe(*(sentences or SENTENCES))))


def answer(steps=(), guesses=()):
    return {"steps": [{"step": number, "sentence": text} for number, text in steps],
            "guesses": [{"her_word": word, "table_name": name} for word, name in guesses]}


ONION = "Fry the onion until golden."
GOOD = {1: 'Add 1 3/4 katori rice and 1 pinch "shatavari".', 2: ONION}


def test_without_a_model_every_step_has_the_fallback():
    draft, result = translate.translate_draft(a_draft(), None)
    assert result.status == "rules" and result.requests == 0
    assert set(draft.english) == {step.step_number for step in draft.plan.steps}
    first = draft.english[1]
    assert first["by"] == "rules" and first["tried"] is False
    assert first["text"].startswith('1 3/4 katori rice; 1 pinch "shatavari" (Name not translated). She said:')
    assert first["names_not_translated"] == ["shatavari"]


def test_a_sentence_that_passes_is_shown_and_saved_with_its_facts_hash():
    draft = a_draft()
    client = client_with(reply(answer(GOOD.items())))
    out, result = translate.translate_draft(draft, client)
    assert out.english[1]["by"] == "model" and out.english[1]["text"] == GOOD[1]
    facts = step_facts(draft.view, draft.lines, draft.plan.steps[0])
    assert out.english[1]["hash"] == facts.facts_hash
    assert result.status == "ok" and result.requests == 1


def test_the_request_carries_the_facts_and_not_a_key():
    client = client_with(reply(answer(GOOD.items())))
    translate.translate_draft(a_draft(), client)
    request = client.fake_send.requests[0]
    asked = json.loads(request["messages"][1]["content"])
    assert asked["steps"][0]["ingredients"][0] == {
        "name": "rice", "amount": "1 3/4 katori", "comes": []}
    assert asked["steps"][0]["keep_in_quotes"] == ["shatavari"]
    assert asked["unknown_names"] == ["shatavari"]
    assert "gsk_" not in json.dumps(request)
    assert request["max_completion_tokens"] == translate.MAX_OUTPUT_TOKENS


def test_the_request_offers_one_name_for_each_thing():
    """Given every name of the gas, the real model used them all: "gas flame heat stove"."""
    draft = a_draft("गैस बंद कर दो", "मध्यम आंच पर पाँच मिनट पकाओ", "कुकर में चावल डालो", "दो सीटी आने दो")
    client = client_with(reply(answer()))
    translate.translate_draft(draft, client)
    text = client.fake_send.requests[0]["messages"][1]["content"]
    assert "medium heat" in text and "pressure cooker" in text and "wait for 2 whistles" in text
    assert "flame" not in text and "stove" not in text


def test_the_request_says_more_in_its_place_and_verbs_as_instructions():
    """The real model wrote "Took 1 katori" and "add 1 pinch salt more" when these were loose words."""
    draft = a_draft("दो कटोरी दही लीजिए", "एक चुटकी नमक और डालो")
    asked = [translate._for_the_model(step_facts(draft.view, draft.lines, step), None) for step in draft.plan.steps]
    amounts = [row["amount"] for step in asked for row in step["ingredients"]]
    assert "1 pinch more" in amounts and all("more" not in step["may_say"] for step in asked)
    assert all(table.VERB_TO_SAY[name] == forms.split()[0] for name, (forms, _) in table._VERBS.items())
    assert table.VERB_TO_SAY["take"] == "take"


def test_a_choice_is_given_in_one_piece():
    draft = a_draft("चावल डालो", "छोटी कड़ाही या तड़का पान गरम करो")
    facts = step_facts(draft.view, draft.lines, draft.plan.steps[-1])
    assert translate._for_the_model(facts, None)["must_say"] == ["small kadhai or tadka pan"]


def test_a_condition_is_given_as_the_start_of_the_sentence():
    draft = a_draft("चावल डालो", "अगर दाल ज़्यादा गाढ़ी लगे", "तो आधा गिलास गरम पानी और डालो")
    facts = [step_facts(draft.view, draft.lines, step) for step in draft.plan.steps]
    asked = [translate._for_the_model(step, None) for step in facts]
    assert any(row.get("starts_with") == "If the dal looks too thick," for row in asked)


def test_a_sentence_that_adds_something_is_asked_again_with_the_reason_then_shown():
    bad = {1: 'Add 1 3/4 katori rice, salt and 1 pinch "shatavari".', 2: ONION}
    client = client_with(reply(answer(bad.items())), reply(answer(GOOD.items())))
    out, result = translate.translate_draft(a_draft(), client)
    assert out.english[1]["by"] == "model" and result.requests == 2
    second = json.loads(client.fake_send.requests[1]["messages"][1]["content"])
    assert second["steps"][0]["your_last_sentence_failed_because"] == "other_ingredient: salt"
    assert [row["step"] for row in second["steps"]] == [1]


def test_after_one_retry_the_fallback_stands_and_is_not_asked_again():
    bad = answer({1: "Add salt.", 2: ONION}.items())
    client = client_with(reply(bad), reply(bad))
    draft = a_draft()
    out, result = translate.translate_draft(draft, client)
    assert result.requests == 2 and result.status == "partly"
    assert out.english[1]["by"] == "rules" and out.english[1]["tried"] is True
    later = client_with(reply(bad))
    again, result = translate.translate_draft(draft, later, saved=out.english.values())
    assert later.fake_send.requests == [] and result.status == "nothing_to_ask"
    assert again.english[1]["text"] == out.english[1]["text"]


def test_a_model_that_is_down_never_fails_the_recipe():
    client = client_with(refusal(403, "forbidden"))
    out, result = translate.translate_draft(a_draft(), client)
    assert result.status == "unavailable"
    assert all(row["by"] == "rules" and row["tried"] is False for row in out.english.values())


def test_a_limit_reached_gives_the_fallback_and_tries_again_next_time():
    client = client_with(refusal(429, retry_after="500"))
    out, result = translate.translate_draft(a_draft(), client)
    assert result.status == "unavailable"
    assert not any(row["tried"] for row in out.english.values())


def test_an_answer_that_is_not_json_gives_the_fallback():
    client = client_with(reply("not json at all"), reply("still not json"))
    out, result = translate.translate_draft(a_draft(), client)
    assert out.english[1]["by"] == "rules" and out.english[1]["tried"] is True
    assert result.requests == 2


def test_a_saved_sentence_is_kept_only_while_the_facts_are_the_same():
    draft = a_draft()
    first, _ = translate.translate_draft(draft, client_with(reply(answer(GOOD.items()))))
    quiet = client_with(reply(answer()))
    same, _ = translate.translate_draft(draft, quiet, saved=first.english.values())
    assert same.english[1]["text"] == GOOD[1] and quiet.fake_send.requests == []
    changed = a_draft("do katori chawal daalo", *SENTENCES[1:])
    new_good = answer({1: 'Add 2 katori rice and 1 pinch "shatavari".', 2: ONION}.items())
    out, _ = translate.translate_draft(changed, client_with(reply(new_good)), saved=first.english.values())
    assert out.english[1]["text"] == 'Add 2 katori rice and 1 pinch "shatavari".'
    stale, _ = translate.translate_draft(changed, None, saved=first.english.values())
    assert stale.english[1]["by"] == "rules"  # the old sentence is never shown for new facts


def test_the_model_may_only_answer_for_the_steps_it_was_asked():
    extra = {**GOOD, 7: "Add salt."}
    out, _ = translate.translate_draft(a_draft(), client_with(reply(answer(extra.items()))))
    assert 7 not in out.english and out.english[1]["by"] == "model"


def test_two_sentences_for_one_step_are_not_trusted():
    twice = answer([(1, GOOD[1]), (1, GOOD[1]), (2, ONION)])
    client = client_with(reply(twice), reply(answer(GOOD.items())))
    out, result = translate.translate_draft(a_draft(), client)
    assert result.requests == 2 and out.english[1]["by"] == "model"


def test_a_pointer_at_the_table_is_a_guess_kept_apart_from_the_text():
    given = answer(GOOD.items(), [("shatavari", "turmeric"), ("other", "salt"), ("shatavari", "salt")])
    out, result = translate.translate_draft(a_draft(), client_with(reply(given)))
    assert result.guesses == {"shatavari": "turmeric"}
    assert out.english[1]["guesses"] == {"shatavari": "turmeric"}
    assert "turmeric" not in out.english[1]["text"]


def test_a_pointer_outside_the_table_or_none_is_dropped():
    given = answer(GOOD.items(), [("shatavari", "unicorn dust")])
    out, result = translate.translate_draft(a_draft(), client_with(reply(given)))
    assert result.guesses == {} and "guesses" not in out.english[1]
    nothing = answer(GOOD.items(), [("shatavari", "none")])
    assert translate.translate_draft(a_draft(), client_with(reply(nothing)))[1].guesses == {}


def test_a_saved_guess_is_not_asked_for_again():
    first, _ = translate.translate_draft(
        a_draft(), client_with(reply(answer(GOOD.items(), [("shatavari", "turmeric")]))))
    client = client_with(reply(answer()))
    out, result = translate.translate_draft(a_draft(), client, saved=first.english.values())
    assert client.fake_send.requests == [] and result.guesses == {"shatavari": "turmeric"}
    assert out.english[1]["guesses"] == {"shatavari": "turmeric"}


def test_her_dictionary_name_is_used_and_needs_no_quote():
    memory = CookMemory(aliases={"shatavari": "asparagus root"})
    draft = build_draft(SavedRecipe(parts=labelled_recipe("shatavari ek chutki daalo")), memory=memory)
    out, _ = translate.translate_draft(draft, None)
    assert out.english[1]["text"].startswith("1 pinch asparagus root.")
    assert out.english[1]["names_not_translated"] == []


def test_a_step_with_nothing_to_build_a_sentence_from_is_not_asked():
    draft = a_draft("फिर तीन चार हरी मिर्च", "itna namak daalo")  # no verb, and an amount only her hand shows
    client = client_with(reply(answer()))
    out, _ = translate.translate_draft(draft, client)
    assert client.fake_send.requests == []
    assert all(row["by"] == "rules" for row in out.english.values())


def test_many_steps_go_in_batches_and_the_request_count_is_capped():
    draft = a_draft(*["paune do katori chawal daalo", "pyaaz bhoon lo"] * 60)
    steps = {step.step_number for step in draft.plan.steps}
    def answers(request):
        asked = json.loads(request["messages"][1]["content"])["steps"]
        return reply(answer([(row["step"], "Add rice.") for row in asked]))
    client = client_with(answers)
    out, result = translate.translate_draft(draft, client)
    assert result.requests <= translate.MOST_REQUESTS
    assert len(steps) > translate.STEPS_PER_REQUEST * translate.MOST_REQUESTS
    assert set(out.english) == steps and result.status == "partly"
    # The steps there was no request for are asked about next time
    assert any(not row["tried"] for row in out.english.values())


def test_a_retry_is_as_small_as_a_first_request():
    """All the failed steps in one request would be cut off at the token limit."""
    client = client_with(reply(answer()))
    translate.translate_draft(a_draft(*["paune do katori chawal daalo", "pyaaz bhoon lo"] * 12), client)
    sizes = [len(json.loads(request["messages"][1]["content"])["steps"]) for request in client.fake_send.requests]
    assert max(sizes) <= translate.STEPS_PER_REQUEST and len(sizes) <= translate.MOST_REQUESTS


def test_every_sentence_shown_from_a_model_passed_the_checker():
    draft = a_draft()
    mixed = answer({1: GOOD[1]}.items())
    out, _ = translate.translate_draft(draft, client_with(reply(mixed)))
    for step in draft.plan.steps:
        row = out.english[step.step_number]
        if row["by"] == "model":
            facts = step_facts(draft.view, draft.lines, step)
            assert check_sentence(row["text"], facts) == []


def test_the_setting_is_rules_or_model():
    assert translate.setting_from(None) == "rules"
    assert translate.setting_from(" Model ") == "model"
    with pytest.raises(ValueError):
        translate.setting_from("bedrock")


def test_a_step_that_got_another_number_keeps_its_sentence():
    """Moving one item renumbers the steps after it, and nothing in them changed."""
    first, _ = translate.translate_draft(a_draft(), client_with(reply(answer(GOOD.items()))))
    alone, _ = translate.translate_draft(a_draft(SENTENCES[2]), None, first.english.values())
    assert alone.english[1]["text"] == ONION and alone.english[1]["by"] == "model"


def test_logs_hold_no_words_of_hers(caplog):
    caplog.set_level("INFO")
    bad = answer({1: "Add salt.", 2: ONION}.items())
    translate.translate_draft(a_draft(), client_with(reply(bad)))
    translate.translate_draft(a_draft(), client_with(refusal(403, "forbidden")))
    assert "shatavari" not in caplog.text and "gsk_" not in caplog.text
