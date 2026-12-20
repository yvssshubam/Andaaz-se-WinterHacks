"""The rule-based labeller (S05): on the real fixture, per pattern, per refusal, per bug.

NATIVE CHECK NEEDED: the Hindi and Hinglish sentences in this file were written by
Claude, not by a native speaker. They test the patterns, not the language.
"""

import json
from pathlib import Path

import pytest
from andaaz.checker import LabelledPart, check_part, label_and_check
from andaaz.contracts import Label, from_plain
from andaaz.labeller_rules import label_segments
from checker_helpers import clean_segments, raw_labels, segment
from jsonschema import Draft202012Validator

SCHEMA = json.loads(
    (Path(__file__).parents[2] / "backend" / "schemas" / "labels.schema.json").read_text("utf-8")
)
PULAO = clean_segments("labels_part01")[1]


def answer_for(*sentences):
    return label_segments([segment(text, number) for number, text in enumerate(sentences, 1)])


def labels_for(*sentences):
    """{segment number: label}, or the reason it was left unplaced."""
    answer = answer_for(*sentences)
    found = {int(label["segment_id"][1:]): label for label in answer["labels"]}
    found.update({int(item["segment_id"][1:]): item["reason"] for item in answer["unplaced"]})
    return found


def last_label(*sentences):
    return labels_for(*sentences)[len(sentences)]


def has(label, **expected):
    assert isinstance(label, dict), f"unplaced: {label}"
    for name, value in expected.items():
        assert label[name] == value, (name, label[name], value)


def checked(segments, answer):
    labels = tuple(from_plain(Label, label) for label in answer["labels"])
    return check_part(LabelledPart(segments[0].part_number, tuple(segments), labels))


# The real Transcribe fixture


def test_the_answer_has_the_stub_shape_and_fits_the_schema():
    answer = label_segments(PULAO)
    assert answer["labeller"] == "rules" and answer["labeller_status"] == "rules"
    errors = list(Draft202012Validator(SCHEMA).iter_errors({"labels": answer["labels"]}))
    assert errors == []
    assert label_segments(PULAO, "the retry text") == answer  # rules answer the same twice


def test_every_pulao_segment_is_placed_and_nothing_fails_the_checker():
    answer = label_segments(PULAO)
    assert len(answer["labels"]) == len(PULAO) == 26 and answer["unplaced"] == []
    report = checked(PULAO, answer)
    assert report.failures == ()  # nothing invented, nothing dropped
    assert {(i.rule, i.segment_id) for i in report.questions} == {
        ("misheard_amount", "P1S13"), ("low_confidence_amount", "P1S15"),
    }


def test_label_and_check_holds_nothing_back_on_the_pulao():
    checked_part = label_and_check(PULAO, lambda error_text: label_segments(PULAO, error_text))
    assert checked_part.retried is False and checked_part.not_understood == ()
    assert len(checked_part.part.labels) == 26


def test_agreement_with_the_hand_labels():
    """Pan letters are left out on purpose (S07 decides which pan "isme" is). The one
    other difference: a correction has no time of its own, so its tag is none."""
    hand = raw_labels("labels_part01")
    mine = {f"P1{label['segment_id']}": label for label in label_segments(PULAO)["labels"]}
    differences = {
        full_id: sorted(name for name in hand[full_id]
                        if name != "vessel" and hand[full_id][name] != mine[full_id][name])
        for full_id in hand
    }
    differences = {full_id: names for full_id, names in differences.items() if names}
    assert differences == {"P1S15": ["time_tag"]}
    letters_left_out = [f for f in hand if hand[f]["vessel"] and not mine[f]["vessel"]]
    assert len(letters_left_out) == 13 and mine["P1S4"]["vessel"] == "A"  # "कुकर में" names it


# One test per pattern


@pytest.mark.parametrize("sentences, expected", [
    (["कुकर में 2 चम्मच घी डालो"], {
        "type": "ingredient_amount", "time_tag": "now", "vessel_event": "add", "vessel": "A",
        "vessel_words": [1], "action_words": [6], "items": [{"ingredient_words": [5], "amount_words": [3, 4], "prep_words": []}],
    }),
    (["ab jeera daalo"], {"type": "step", "time_tag": "now", "time_tag_words": [1], "vessel_event": "add",
                              "items": [{"ingredient_words": [2], "amount_words": [], "prep_words": []}]}),
    (["जीरा और हल्दी डालो"], {"items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []},
                                       {"ingredient_words": [3], "amount_words": [], "prep_words": []}]}),
    (["2 कटोरी चावल 1 चम्मच नमक डालो"], {"items": [
        {"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []},
        {"ingredient_words": [6], "amount_words": [4, 5], "prep_words": []},
    ]}),
    (["नमक 1 चम्मच चावल 2 कटोरी डालो"], {"items": [
        {"ingredient_words": [1], "amount_words": [2, 3], "prep_words": []},
        {"ingredient_words": [4], "amount_words": [5, 6], "prep_words": []},
    ]}),
    (["अदरक लहसुन का पेस्ट डालो"], {"items": [{"ingredient_words": [1, 2, 3, 4],
                                               "amount_words": [], "prep_words": []}]}),
    (["प्याज काट के डालो"], {"vessel_event": "add", "action_words": [2, 3, 4]}),
    (["एक कटोरी दही लो"], {"type": "ingredient_amount", "time_tag": "now", "vessel_event": "none",
                              "items": [{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}]}),
    (["नमक स्वाद अनुसार डालो"], {"type": "ingredient_amount", "cue_sense": "taste",
                                    "cue_words": [2, 3], "vessel_event": "add"}),
    (["तब तक टमाटर काट लेते हैं"], {"type": "meanwhile_prep", "time_tag": "meanwhile_prep",
                                       "time_tag_words": [1, 2], "vessel_event": "prep",
                                       "action_words": [4, 5]}),
    (["चावल रातभर भिगोए थे"], {"type": "step", "time_tag": "before_recording",
                                   "time_tag_words": [2, 4], "vessel_event": "prep", "action_words": [3]}),
    (["अब थोड़ी देर पकाओ"], {"type": "step", "time_tag": "now", "time_tag_words": [1],
                                 "action_words": [4]}),
    (["घी गरम होने दो"], {"type": "step", "time_tag": "now", "action_words": [2, 3, 4]}),
    (["हाँ अब हो गया"], {"type": "step", "time_tag": "now", "action_words": [3, 4]}),
    (["अब गैस बंद करो"], {"type": "step", "time_tag": "now", "action_words": [3, 4]}),
    (["बाद में ऊपर से धनिया डालेंगे"], {"time_tag": "later", "time_tag_words": [1, 2],
                                          "vessel_event": "none"}),
    (["अभी जीरा डालेंगे"], {"time_tag": "now", "time_tag_words": [1], "vessel_event": "add"}),
    (["अरे जीरा तो पहले डालना था"], {"time_tag": "forgot_says_where",
                                        "time_tag_words": [4, 5, 6], "vessel_event": "add"}),
    (["सॉरी मैं जीरा डालना भूल गई"], {"time_tag": "forgot_not_where", "time_tag_words": [5, 6],
                                          "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}]}),
    (["हाँ जीरा पहले डाला था"], {"time_tag": "earlier", "time_tag_words": [3, 5]}),
    (["जीरा डाल दिया"], {"time_tag": "now", "vessel_event": "add", "action_words": [2, 3]}),
    (["4 लोगों के लिए"], {"type": "recipe_info"}),
    (["आज हम मटर पुलाव बनाएंगे"], {"type": "recipe_info"}),
    (["aaj hum dal makhani banayenge"], {"type": "recipe_info"}),
    (["आटा मुलायम लगना चाहिए"], {"type": "texture_target", "cue_words": [2, 3, 4],
                                     "texture_family": "soft"}),
    # No known texture word: the subject cannot be told apart, so the whole run is kept
    (["पुलाव खिला खिला होना चाहिए"], {"type": "texture_target", "cue_words": [1, 2, 3, 4, 5],
                                       "texture_family": "unsure"}),
    (["पकोड़े जैसा घोल"], {"type": "texture_target", "cue_words": [1, 2],
                              "texture_family": "thick_or_thin"}),
    (["ऐसा हो जाना चाहिए"], {"type": "texture_target", "cue_words": [1, 2, 3, 4],
                                "texture_family": "unsure"}),
    (["छोटी कढ़ाई में घी गरम करो", "दूसरी कढ़ाई में तेल डालो"], {"vessel": "B",
                                                              "vessel_words": [1, 2]}),
], ids=lambda value: value[-1] if isinstance(value, list) else "")
def test_patterns(sentences, expected):
    has(last_label(*sentences), **expected)


@pytest.mark.parametrize("sentences, expected", [
    (["अब इसमें प्याज डालो", "और सुनहरा होने तक भुनो"], {
        "cue_sense": "look", "cue_words": [2, 3, 4], "action_words": [5], "linked_segment": "S1"}),
    (["जीरा डालो", "जब तक तेल ना छोड़े भुनो"], {
        "cue_sense": "look", "cue_words": [1, 2, 3, 4, 5], "linked_segment": "S1"}),
    (["मसाला डालो", "कच्ची खुशबू जाने तक भुनो"], {"cue_sense": "smell", "linked_segment": "S1"}),
    (["जीरा डालो", "जब जीरा चटकने लगे"], {"cue_sense": "sound", "linked_segment": "S1"}),
    (["अब पकाओ", "तीन सीटी आने दो"], {"cue_sense": "sound", "cue_words": [1, 2],
                                        "action_words": [3, 4], "linked_segment": "S1"}),
    (["ab jeera daalo", "sunehra hone tak bhuno"], {"cue_sense": "look", "linked_segment": "S1"}),
], ids=lambda value: value[-1] if isinstance(value, list) else "")
def test_cues(sentences, expected):
    has(last_label(*sentences), type="done_when_cue", unsure=False, **expected)


def test_a_cue_word_not_in_the_tables_is_a_look_cue_marked_as_a_guess():
    # "कत्थई" (dark brown) is not in the tables: the pattern still makes it a cue
    has(last_label("प्याज डालो", "प्याज कत्थई होने तक भूनो"), type="done_when_cue",
        cue_sense="look", unsure=True, flags=["cue_sense_guessed"], cue_words=[1, 2, 3, 4])


def test_recap_and_the_list_after_it():
    labels = labels_for("घी डालो", "प्याज डालो", "तो हमने डाला", "घी", "प्याज और जीरा")
    has(labels[3], type="step", time_tag="recap", time_tag_words=[1, 2, 3])
    has(labels[4], type="ingredient_amount", time_tag="recap",
        items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}])
    has(labels[5], items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []},
                          {"ingredient_words": [3], "amount_words": [], "prep_words": []}])


def test_a_recap_name_of_two_words_must_have_been_said_before():
    has(last_label("हरी मिर्च डालो", "तो हमने डाला", "हरी मिर्च"),
        items=[{"ingredient_words": [1, 2], "amount_words": [], "prep_words": []}])
    assert last_label("तो हमने डाला", "चावल मटर") == "recap_name_not_said_before"


def test_corrections_link_to_the_amount_they_replace():
    labels = labels_for("नमक दो चम्मच", "नहीं नहीं एक चम्मच")
    has(labels[2], type="correction", linked_segment="S1",
        items=[{"ingredient_words": [], "amount_words": [3, 4], "prep_words": []}])
    named = last_label("घी दो चम्मच", "नमक एक चम्मच", "सॉरी नमक आधा चम्मच")
    has(named, linked_segment="S2", items=[{"ingredient_words": [2], "amount_words": [3, 4], "prep_words": []}])
    # Naming an ingredient said in no earlier line of this part: the join pass may find it
    has(last_label("घी दो चम्मच", "सॉरी नमक आधा चम्मच"), linked_segment=None)


def test_a_verb_dropped_while_cooking_is_an_add_marked_as_inferred():
    has(last_label("घी गरम होने दो", "नमक दो चम्मच"), time_tag="now", vessel_event="add",
        action_words=[], flags=["verb_elided"])
    has(last_label("चावल डालो", "और पानी"), type="step", vessel_event="add",
        flags=["verb_elided"])


def test_before_any_cooking_an_amount_without_a_verb_claims_nothing():
    has(last_label("नमक दो चम्मच"), time_tag="none", vessel_event="none", flags=[])


def test_an_ingredient_list_stays_a_list():
    labels = labels_for("आज हमें चाहिए", "दो कटोरी चावल", "मटर", "घी गरम करो", "नमक दो चम्मच")
    has(labels[1], type="not_about_recipe")
    has(labels[2], type="ingredient_amount", time_tag="none", vessel_event="none", flags=[])
    has(labels[3], items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}], vessel_event="none")
    has(labels[5], vessel_event="add", flags=["verb_elided"])  # the list ended at "garam karo"
    has(last_label("घी गरम करो", "अब दो चम्मच घी चाहिए"), vessel_event="none", flags=[])


# Informal speech (the garlic bread run, 2026-12-20): she talks to herself in the "tu" form


def test_a_bare_stem_is_a_command():
    has(last_label("घी गरम करो", "प्याज डाल"), type="step", time_tag="now", vessel_event="add",
        action_words=[2])
    has(last_label("घी गरम करो", "प्याज डाल दो"), vessel_event="add")  # the formal form, unchanged


def test_a_stem_ending_in_aa_is_a_command_only_with_it_after_it():
    has(last_label("पका इसको"), type="step", time_tag="now", action_words=[1])
    assert last_label("चावल पका") == "unclear_verb"  # "the rice got cooked", or "cook the rice"?
    assert last_label("अंडा फैला") == "unclear_verb"


def test_a_got_cooked_stem_or_a_noun_like_stem_is_never_a_bare_command():
    assert last_label("चावल पक") == "unclear_verb"
    assert last_label("तल में लग गया") == "unclear_verb"  # "the bottom", not "fry"


def test_a_bare_stem_before_a_verb_is_a_noun():
    has(last_label("उबाल आने तक पकाओ"), type="done_when_cue", cue_words=[1, 2, 3], action_words=[4])


def test_latin_bare_stems_stay_unclear():
    assert last_label("dal makhani banayenge") == "unclear_verb"


def test_the_same_verb_said_again_is_one_action():
    has(last_label("आलू मसल मसल मसल"), type="step", vessel_event="prep", action_words=[2, 3, 4],
        items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}])


def test_maar_after_an_action_word_is_its_helper():
    has(last_label("अभी फोल्ड मार"), type="step", time_tag="now", vessel_event="none",
        action_words=[2, 3], items=[])


def test_taking_the_food_out_is_a_step_that_adds_nothing():
    has(last_label("हाँ अभी निकाल इसको"), type="step", time_tag="now", vessel_event="none",
        action_words=[3], items=[])
    assert last_label("अब जीरा निकाल दो") == "remove_names_something"


def test_an_ordinal_is_never_an_ingredient():
    has(last_label("घी गरम करो", "पहला प्याज डाल"),
        items=[{"ingredient_words": [2], "amount_words": [], "prep_words": []}])


def test_several_actions_in_one_breath_stay_unplaced_for_the_model():
    assert last_label("डाल एक कच्चा अंडा मसल मसल") == "several_actions"


# Unsure means unplaced: these get no label, never a guess


@pytest.mark.parametrize("sentences, reason", [
    (["जब जीरा चटकने लगे तब प्याज डालो"], "jab_and_tab_in_one_line"),
    (["तेल में जीरा डालो"], "names_a_place_not_a_pan"),
    (["तड़का दाल में डाल दो"], "names_a_place_not_a_pan"),
    (["इतना नमक डालो"], "amount_by_gesture"),
    (["नमक नहीं डालना"], "negation"),
    (["शायद दो चम्मच घी"], "hedge"),
    (["ऐसे चलाते रहो"], "aise_needs_her_video"),
    (["जीरा डालेंगे"], "future_tense_without_a_time_word"),
    (["एक कटोरी में दही लो"], "amount_reading_container"),
    (["फिर 2 चम्मच डालो"], "amount_without_ingredient"),
    (["अब ढक के 5 मिनट पकाओ"], "several_actions"),
    (["प्याज कटा टमाटर डालो"], "several_actions"),  # a participle after a name is a second verb
    (["dal makhani banayenge"], "unclear_verb"),
    (["अब जीरा निकाल दो"], "remove_names_something"),  # take one thing out, or the dish?
    (["अब जीरा देख लो"], "action_not_in_the_tables"),
    (["जीरा डाले"], "unclear_tense_without_a_time_word"),
    (["घी"], "ingredient_without_amount_or_action"),
    (["जब तक ये पकता है"], "jab_tak_without_na"),
    (["जीरा भी था स्किप हो गया"], "done_with_other_words"),
    (["लाल होने तक खुशबू आने तक भुनो"], "two_cues_in_one_line"),
    (["लाल खुशबूदार होने तक भुनो"], "cue_sense_mixed"),
], ids=lambda value: value[-1] if isinstance(value, list) else value)
def test_unsure_lines_are_left_unplaced(sentences, reason):
    assert last_label(*sentences) == reason


def test_unplaced_lines_go_to_we_didnt_understand():
    segments = [segment("जीरा डालो", 1), segment("इतना नमक डालो", 2)]
    checked_part = label_and_check(segments, lambda error_text: label_segments(segments))
    assert [entry.segment_id for entry in checked_part.not_understood] == ["P1S2"]
    assert checked_part.not_understood[0].her_words == "इतना नमक डालो"


# The bugs found in S05, one test each (bug 7: see two_cues_in_one_line above)


def test_bug_1_a_promise_adds_nothing_yet():
    has(last_label("बाद में धनिया डालेंगे"), time_tag="later", vessel_event="none")


def test_bug_2_raatbhar_is_not_part_of_the_ingredient():
    has(last_label("चावल रातभर भिगोए थे"), items=[{"ingredient_words": [1], "amount_words": [], "prep_words": []}])


def test_bug_3_aane_do_is_the_action_of_a_whistle_cue():
    has(last_label("तीन सीटी आने दो"), action_words=[3, 4])


def test_bug_4_abhi_is_not_part_of_the_ingredient():
    for sentence in ("अभी जीरा डालेंगे", "abhi jeera daalenge", "अब जीरा डालो"):
        has(last_label(sentence), items=[{"ingredient_words": [2], "amount_words": [], "prep_words": []}])


def test_bug_5_latin_future_tense_is_read():
    has(last_label("aaj hum matar pulao banayenge"), type="recipe_info")


def test_bug_6_a_cue_naming_an_ingredient_links_only_to_a_step_with_it():
    has(last_label("तेल गरम करो", "जब जीरा चटकने लगे"), linked_segment=None)
    has(last_label("जीरा डालो", "जब जीरा चटकने लगे"), linked_segment="S1")


# Nothing invented, over every sentence above

EVERY_SENTENCE_SET = [
    ["कुकर में 2 चम्मच घी डालो", "घी गरम होने दो", "अब इसमें प्याज डालो", "और सुनहरा होने तक भुनो"],
    ["2 कटोरी चावल 1 चम्मच नमक डालो", "सॉरी नमक आधा चम्मच", "दो तीन हरी मिर्च डालो"],
    ["आज हमें चाहिए", "दो कटोरी चावल", "मटर", "घी गरम करो", "नमक दो चम्मच", "और 35 कटोरी पानी"],
    ["तेल में जीरा डालो", "इतना नमक डालो", "शायद दो चम्मच घी", "फिर 2 चम्मच डालो", "जीरा डाले"],
    ["दाल पकाओ", "दाल गलने तक पकाओ", "तीन सीटी आने दो", "तो हमने डाला", "दाल", "नमक स्वाद अनुसार"],
]


@pytest.mark.parametrize("sentences", EVERY_SENTENCE_SET, ids=lambda s: s[0])
def test_the_checker_finds_nothing_invented(sentences):
    segments = [segment(text, number) for number, text in enumerate(sentences, 1)]
    answer = label_segments(segments)
    unplaced = {f"P1{item['segment_id']}" for item in answer["unplaced"]}
    failures = checked(segments, answer).failures
    # The only failures allowed are the missing labels of the unplaced lines
    assert {(i.rule, i.segment_id) for i in failures} == {("one_label_each", u) for u in unplaced}
