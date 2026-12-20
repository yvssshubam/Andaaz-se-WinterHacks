"""Sensitive amounts, dish context, question order and the mirch fix (S08, D1, D6, D7)."""

import pytest
from andaaz import sensitive
from andaaz.checker import CheckSettings, check_part, check_recipe
from andaaz.findings import is_risky, sentence_is_risky
from andaaz.state import work_out
from andaaz.text import match_key
from andaaz.view import Priority, RecipeView, SavedAnswer
from checker_helpers import labelled_recipe, part_of, parts_from, raw_labels


def name(words):
    return frozenset(match_key(word) for word in words.split())


def found(parts, **settings):
    view = RecipeView(parts, CheckSettings(**settings))
    return sensitive.find(view, work_out(view).timeline)


def flagged(*sentences):
    return [line.ingredient for line in found(labelled_recipe(*sentences)).lines]


def asked(parts, **settings):
    report = check_recipe(parts, settings=CheckSettings(**settings))
    return [(q.segment_id, q.blocking) for q in report.questions if q.rule == "sensitive_amount"]


# The fixed list

@pytest.mark.parametrize("words, reason", [
    ("बेकिंग सोडा", "chemistry"), ("मीठा सोडा", "chemistry"), ("खाने का सोडा", "chemistry"),
    ("बेकिंग पाउडर", "chemistry"), ("यीस्ट", "chemistry"), ("ख़मीर", "chemistry"),
    ("ईनो", "chemistry"), ("baking soda", "chemistry"), ("baking powder", "chemistry"),
    ("yeast", "chemistry"), ("eno", "chemistry"), ("fruit salt", "chemistry"),
    ("हींग", "tiny_amount"), ("केसर", "tiny_amount"), ("केसर के धागे", "tiny_amount"),
    ("नींबू सत", "tiny_amount"), ("टाटरी", "tiny_amount"), ("citric acid", "tiny_amount"),
    ("hing", "tiny_amount"),
])
def test_always_sensitive_in_every_dish(words, reason):
    assert sensitive.why_sensitive(name(words)) == reason


@pytest.mark.parametrize("words", [
    "सोडा वाटर", "soda water", "नींबू", "नींबू का रस", "शिमला मिर्च", "काली मिर्च", "नमक", "हरी मिर्च",
    "चीनी", "सौंफ",
])
def test_not_sensitive_without_a_reason(words):
    assert sensitive.why_sensitive(name(words)) is None


# Dish context: the approved table

@pytest.mark.parametrize("dish, sentences, expected", [
    ("hot chocolate", ["पतीले में दूध डालो", "चॉकलेट डालो", "चीनी डालो", "एक चुटकी नमक डालो"], ["नमक"]),
    ("kheer", ["कुकर में चावल डालो", "दूध डालो", "चीनी डालो", "इलायची डालो", "एक चुटकी नमक डालो"],
     ["नमक"]),
    ("sabzi", ["कढ़ाई में प्याज डालो", "चीनी डालो", "एक चम्मच नमक डालो"], []),
    ("imli chutney", ["कढ़ाई में गुड़ डालो", "जीरा डालो", "मिर्च डालो", "एक चम्मच नमक डालो"], []),
    ("chaas", ["आज हम छाछ बनाएंगे", "जार में दही डालो", "जीरा डालो", "एक चुटकी काला नमक डालो"],
     ["काला नमक"]),
    ("dhokla", ["बर्तन में चीनी डालो", "राई डालो", "एक चम्मच नमक डालो", "एक चम्मच ईनो डालो"], ["ईनो"]),
    ("dal", ["कुकर में दाल डालो", "एक चुटकी हींग डालो", "एक चम्मच नमक डालो"], ["हींग"]),
    ("for 2", ["2 लोगों के लिए", "कढ़ाई में प्याज डालो", "एक चम्मच लाल मिर्च डालो"], ["लाल मिर्च"]),
    ("for 4", ["4 लोगों के लिए", "कढ़ाई में प्याज डालो", "एक चम्मच लाल मिर्च डालो"], []),
    ("look-alikes", ["2 लोगों के लिए", "कढ़ाई में शिमला मिर्च डालो", "एक चम्मच काली मिर्च डालो",
                     "सोडा वाटर डालो"], []),
])
def test_dish_context_table(dish, sentences, expected):
    parts = labelled_recipe(*sentences)
    assert [line.ingredient for line in found(parts).lines] == expected
    assert len(asked(parts)) == len(expected)
    assert all(blocking for _, blocking in asked(parts))


def test_two_cups_is_a_small_dish():
    assert flagged("दो कप के लिए", "कढ़ाई में प्याज डालो", "एक चम्मच लाल मिर्च डालो") == ["लाल मिर्च"]


def test_sweet_spices_keep_a_dish_sweet():
    sweet = ["पतीले में दूध डालो", "चीनी डालो"]
    for spice in ("इलायची", "दालचीनी", "सौंफ", "अदरक", "काली मिर्च", "चाय मसाला", "दूध मसाला"):
        assert flagged(*sweet, f"{spice} डालो", "एक चुटकी नमक डालो") == ["नमक"], spice
    for savoury in ("गरम मसाला", "हल्दी", "लहसुन", "कढ़ी पत्ता"):
        assert flagged(*sweet, f"{savoury} डालो", "एक चुटकी नमक डालो") == [], savoury


def test_a_tadka_makes_a_dish_savoury():
    assert flagged("बर्तन में चीनी डालो", "तड़का लगाओ", "एक चम्मच नमक डालो") == []


def test_a_drink_beside_the_dish_is_not_the_dish():
    assert flagged("आज हम चाय के साथ पकोड़े बनाएंगे", "कढ़ाई में प्याज डालो", "नमक डालो") == []
    for names_it in ("आज हम चाय बनाएंगे", "आज की रेसिपी है मसाला चाय", "आज की रेसिपी मसाला चाय है"):
        assert flagged(names_it, "पतीले में अदरक डालो", "एक चुटकी नमक डालो") == ["नमक"]
    assert flagged("आज की रेसिपी चाय के साथ पकोड़े है", "कढ़ाई में प्याज डालो", "नमक डालो") == []


def test_the_sugar_may_be_in_another_part():
    first = part_of(("namak ek chutki daalo", {
        "type": "ingredient_amount", "vessel_event": "add",
        "items": [{"ingredient_words": [1], "amount_words": [2, 3], "prep_words": []}]}))
    second = part_of(("cheeni daalo", {
        "type": "step", "vessel_event": "add",
        "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}]}), part_number=2)
    assert asked([first]) == []
    assert asked([first, second]) == [("P1S1", True)]


def test_a_sweet_word_in_a_line_nobody_understood_still_counts():
    parts = labelled_recipe("पतीले में दूध डालो", "शायद चीनी भी", "एक चुटकी नमक डालो")
    assert "P1S2" not in RecipeView(parts).trusted
    assert [line.ingredient for line in found(parts).lines] == ["नमक"]


def test_hing_in_a_line_nobody_understood_is_still_flagged():
    lines = found(labelled_recipe("कुकर में दाल डालो", "शायद हींग भी")).lines
    assert [(line.segment_id, line.why_not) for line in lines] == [("P1S2", "not_understood")]


# One question per ingredient

HING = ["कुकर में दाल डालो", "एक चुटकी हींग डालो"]


def test_the_question_offers_her_pinch_and_never_a_number_of_its_own():
    (question,) = [q for q in check_recipe(labelled_recipe(*HING)).questions
                   if q.rule == "sensitive_amount"]
    assert question.suggested_words is None
    assert question.choices == ("chhoti chutki (a few grains)", "poori chutki")
    assert "एक चुटकी हींग" in question.message


def test_an_unsure_word_joins_the_same_question():
    parts = [part_of(("ek chutki hing daalo", {
        "type": "ingredient_amount", "vessel_event": "add",
        "items": [{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}]}),
        confidence=0.2)]
    (question,) = check_recipe(parts).questions
    assert question.rule == "sensitive_amount"
    assert question.message == \
        "एक बात फिर से पूछनी है। 'ek chutki hing': क्या आपने इतना ही कहा था?"
    assert question.hinglish == \
        "Ek baat phir se poochhni hai. 'ek chutki hing': kya aapne itna hi kaha tha?"
    assert question.positions == (1, 2)


def test_a_second_add_and_a_recap_do_not_ask_again():
    parts = labelled_recipe(*HING, "एक चुटकी हींग डालो", "तो हमने डाला", "हींग")
    assert asked(parts) == [("P1S2", True)]


def test_a_corrected_amount_is_asked_about_at_the_correction():
    parts = labelled_recipe("कुकर में दाल डालो", "दो चम्मच हींग डालो", "सॉरी एक चुटकी")
    assert asked(parts) == [("P1S3", True)]


def test_a_misheard_sensitive_amount_has_one_question():
    parts = labelled_recipe("कुकर में दाल डालो", "35 चम्मच हींग डालो")
    (question,) = [q for q in check_recipe(parts).questions if q.segment_id == "P1S2"]
    assert (question.rule, question.blocking, question.priority) == (
        "misheard_amount", True, Priority.SAFETY)


def test_an_unclear_soda_amount_blocks():
    """Soda is sensitive but was not on the S07 risky list."""
    parts = labelled_recipe("कढ़ाई में चावल डालो", "साढ़े चम्मच बेकिंग सोडा डालो")
    (question,) = [q for q in check_recipe(parts).questions if q.segment_id == "P1S2"]
    assert (question.rule, question.blocking) == ("unclear_amount", True)
    assert [q.blocking for q in check_part(parts[0]).questions if q.segment_id == "P1S2"] == [True]


def test_real_units_are_flagged_but_not_asked():
    """D6: "5 gram baking soda" leaves nothing to ask."""
    parts = labelled_recipe("बर्तन में आटा डालो", "5 ग्राम बेकिंग सोडा डालो")
    assert asked(parts) == []
    assert [line.why_not for line in found(parts).lines] == ["real_amount"]
    assert "sensitive_line" in {note.rule for note in check_recipe(parts).notes}


def test_her_answer_settles_it():
    assert asked(labelled_recipe(*HING), sensitive_answers={"हींग": "poori chutki"}) == []


# D7: saved answers

SAVED = SavedAnswer("हींग", "other", "एक चुटकी", "poori chutki")


def test_a_saved_answer_saves_the_question_and_shows_as_a_note():
    parts = labelled_recipe(*HING)
    assert asked(parts, saved_sensitive=(SAVED,)) == []
    notes = check_recipe(parts, settings=CheckSettings(saved_sensitive=(SAVED,))).notes
    assert any("poori chutki" in note.message for note in notes if note.rule == "sensitive_line")


@pytest.mark.parametrize("saved", [
    SavedAnswer("हींग", "sweet", "एक चुटकी", "poori chutki"),  # another kind of dish
    SavedAnswer("हींग", "other", "दो चम्मच", "haan"),  # another amount
    SavedAnswer("केसर", "other", "एक चुटकी", "poori chutki"),  # another ingredient
])
def test_a_saved_answer_about_something_else_does_not_count(saved):
    assert asked(labelled_recipe(*HING), saved_sensitive=(saved,)) == [("P1S2", True)]


# The mirch fix

@pytest.mark.parametrize("words, risky", [
    ("हरी मिर्च", True), ("लाल मिर्च पाउडर", True), ("mirch", True), ("नमक", True), ("हींग", True),
    ("शिमला मिर्च", False), ("काली मिर्च", False), ("shimla mirch", False), ("kaali mirch", False),
])
def test_shimla_and_kali_mirch_are_not_chilli(words, risky):
    assert is_risky(name(words)) is risky


def test_a_chilli_next_to_a_pepper_is_still_a_chilli():
    assert sentence_is_risky([match_key(w) for w in ["काली", "मिर्च", "और", "लाल", "मिर्च"]])
    assert not sentence_is_risky([match_key(w) for w in ["काली", "मिर्च", "और", "शिमला", "मिर्च"]])


# Question order for S11: nothing is dropped here

def test_the_pulao_keeps_all_nine_questions_in_order():
    report = check_recipe(parts_from("labels_part01", raw_labels("labels_part01")))
    assert len(report.questions) == 9  # over the limit of 6, which S11 applies
    assert sorted(report.questions, key=id) == sorted(report.questions_by_priority, key=id)
    ordered = [(q.rule, q.segment_id, q.priority) for q in report.questions_by_priority]
    assert {row[1] for row in ordered if row[2] == Priority.SAFETY} == {"P1S11", "P1S15"}
    assert [row[2] for row in ordered] == sorted(row[2] for row in ordered) == \
        [1, 1, 2, 3, 4, 4, 4, 5, 5]


def test_every_question_has_a_priority_and_notes_have_none():
    for recipe in ("labels_part01", "labels_two_parts"):
        report = check_recipe(parts_from(recipe, raw_labels(recipe)))
        assert all(question.priority for question in report.questions)
        assert all(note.priority is None for note in report.notes)
        blocking = [q.blocking for q in report.questions_by_priority]
        assert blocking == sorted(blocking, reverse=True)


def test_optional_questions_come_last():
    report = check_recipe(labelled_recipe("कुकर में चावल डालो", "ऐसा हो जाना चाहिए", "प्याज काट लो"))
    assert [(q.rule, q.priority) for q in report.questions_by_priority][-1] == (
        "aise_needs_an_answer", Priority.OPTIONAL)


# The user's condition: corrections stay blocking, whatever they correct

@pytest.mark.parametrize("ingredient, priority", [("चावल", Priority.MAIN_AMOUNT), ("नमक", Priority.SAFETY)])
def test_a_correction_question_always_blocks_and_only_its_order_depends_on_risk(ingredient, priority):
    for correction in ("सॉरी दो तीन पाँच चम्मच", "सॉरी 35 चम्मच"):
        parts = labelled_recipe("कुकर में घी डालो", f"दो चम्मच {ingredient} डालो", correction)
        questions = [q for q in check_recipe(parts).questions if q.segment_id == "P1S3"]
        assert questions
        assert all(q.blocking and q.priority == priority for q in questions)


def test_an_unsure_correction_of_rice_still_blocks():
    item = {"prep_words": []}
    parts = [part_of(
        ("chawal do katori daalo", {"type": "ingredient_amount", "vessel_event": "add",
                                    "items": [{**item, "ingredient_words": [1], "amount_words": [2, 3]}]}),
        ("sorry teen katori", {"type": "correction", "linked_segment": "S1",
                               "items": [{**item, "ingredient_words": [], "amount_words": [2, 3]}]}),
        confidence=0.2)]
    (question,) = [q for q in check_recipe(parts).questions if q.rule != "fill_not_said"]
    assert (question.rule, question.blocking) == ("low_confidence_amount", True)


def test_the_unsure_question_names_her_amount_and_her_ingredient():
    parts = [part_of(("एक चुटकी हींग डालो", {
        "type": "ingredient_amount", "vessel_event": "add",
        "items": [{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}]}),
        confidence=0.2)]
    (question,) = check_recipe(parts).questions
    assert question.message == \
        "एक बात फिर से पूछनी है। 'एक चुटकी हींग': क्या आपने इतना ही कहा था?"
    assert [b.hindi for b in question.buttons] == ["हाँ, यही कहा था", "नहीं, कुछ और कहा था"]
    assert question.blocking


def test_with_no_ingredient_the_unsure_question_never_names_one():
    from andaaz.checker.sensitive import _question
    from andaaz.sensitive import SensitiveLine
    parts = [part_of(("एक चुटकी हींग डालो", {
        "type": "ingredient_amount", "vessel_event": "add",
        "items": [{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}]}),
        confidence=0.2)]
    view = RecipeView(parts)
    nameless = SensitiveLine("P1S1", 0, "  ", frozenset(), "tiny_amount", ask=True)
    question = _question(view, nameless)
    assert question.rule == "low_confidence_amount" and question.blocking
    assert "हींग" not in question.message and "एक चुटकी" in question.message
