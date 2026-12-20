"""Title and servings (issues 20 and 21): her words only, asked when unclear, never blocking."""

import pytest
from andaaz.checker import CheckSettings, check_part, check_recipe
from andaaz.contracts import SegmentType
from andaaz.grams import GramRange, GramsEngine
from andaaz.lines import build_lines
from andaaz.servings import factor_for
from andaaz.state import work_out
from andaaz.view import Priority, RecipeView
from checker_helpers import labelled_recipe, parts_from, raw_labels


def info(*sentences, **settings):
    return check_recipe(labelled_recipe(*sentences),
                        settings=CheckSettings(**settings)).recipe_info


def people(*sentences, **settings):
    found = info(*sentences, **settings).servings
    return (found.low, found.high) if found else None


def choices(question):
    return [button.text for button in question.buttons]


def label_type(sentence):
    (part,) = labelled_recipe(sentence)
    return part.labels[0].type if part.labels else None


# Servings

@pytest.mark.parametrize("word", [
    "लोगों", "लोग", "जनों", "जन", "आदमी", "आदमियों", "बंदा", "बंदे", "बंदों", "सदस्य", "सदस्यों", "मेंबर",
    "मेंबर्स", "मेंबरों", "मेहमान", "मेहमानों", "सर्विंग", "सर्विंग्स",
    "log", "logon", "aadmi", "aadmiyon", "banda", "bande", "bandon", "sadasya", "sadasyon",
    "member", "members", "mehmaan", "mehmaanon", "serving", "servings",
])
def test_every_people_word_gives_the_servings(word):
    ke_liye = "ke liye" if word.isascii() else "के लिए"
    for number in ("4", "चार", "chaar"):
        sentence = f"{number} {word} {ke_liye}"
        assert people(sentence) == (4, 4), sentence
        assert label_type(sentence) is SegmentType.RECIPE_INFO
        (part,) = labelled_recipe(sentence)
        assert part.labels[0].items == ()  # never an ingredient called "aadmi"


@pytest.mark.parametrize("sentence", [
    "ये रेसिपी चार लोगों के लिए है", "4 सर्विंग", "4 servings", "इससे 4 सर्विंग बनेंगी",
    "4 लोगों के लिए 2 कटोरी चावल लेंगे", "आज हम 4 लोगों के लिए मटर पुलाव बनाएंगे",
])
def test_other_clear_ways_to_say_it(sentence):
    assert people(sentence) == (4, 4)


def test_the_count_keeps_her_words_and_their_line():
    found = info("कुकर गरम करो", "चार लोगों के लिए").servings
    assert (found.her_words, found.segment_id) == ("चार लोगों", "P1S2")


def test_servings_never_touch_the_ingredient_amount():
    (part,) = labelled_recipe("4 लोगों के लिए 2 कटोरी चावल लेंगे")
    (line,) = [line for line in build_lines([part]) if line.amount]
    assert (line.ingredient, line.amount_text, line.amount.low) == ("चावल", "2 कटोरी", 2)


@pytest.mark.parametrize("sentence", [
    "एक सर्विंग बाउल में निकालो", "दो सर्विंग स्पून चावल डालो", "एक सर्विंग चावल डालो",
    "4 लोगों को परोसो", "कुछ लोगों के लिए",
])
def test_a_serving_bowl_or_serving_people_sets_nothing(sentence):
    found = info(sentence)
    assert found.servings is found.servings_question is None


def test_20_people_is_asked_and_never_refused():
    found = info("20 लोगों के लिए")
    assert found.servings is None
    assert choices(found.servings_question) == ["20"]
    assert found.servings_question.suggested_words == "20"
    assert people("20 लोगों के लिए", servings_answer="20") == (20, 20)


def test_19_people_is_simply_set():
    assert people("19 लोगों के लिए") == (19, 19)


@pytest.mark.parametrize("sentence", ["34 लोगों के लिए", "चौंतीस लोगों के लिए"])
def test_34_people_offers_both_readings(sentence):
    question = info(sentence).servings_question
    assert choices(question) == ["3-4", "34"]
    assert question.suggested_words is None  # neither reading is put first for her
    assert people(sentence) is None
    assert people(sentence, servings_answer="34") == (34, 34)
    assert people(sentence, servings_answer="3-4") == (3, 4)


@pytest.mark.parametrize("sentence, expected", [
    ("3-4 लोगों के लिए", "3-4"), ("3–4 लोगों के लिए", "3-4"), ("तीन चार लोगों के लिए", "3-4"),
    ("teen chaar logon ke liye", "3-4"), ("4 से 5 लोगों के लिए", "4-5"), ("4 या 5 मेहमानों के लिए", "4-5"),
])
def test_a_range_is_kept_and_pre_filled(sentence, expected):
    found = info(sentence)
    assert found.servings is None
    assert found.servings_question.suggested_words == expected
    assert sentence in found.servings_question.message


def test_a_range_she_confirms_stays_a_range_and_scales_only_relatively():
    answered = info("3-4 लोगों के लिए", servings_answer="3-4")
    assert answered.servings_question is None
    with pytest.raises(ValueError, match="only relatively"):
        factor_for(answered.servings, 8)


@pytest.mark.parametrize("sentence", [
    "लगभग 4 लोगों के लिए", "करीब 4 लोगों के लिए", "शायद चार लोगों के लिए", "4 लोगों के आसपास के लिए",
    "lagbhag 4 logon ke liye", "shayad 4 member ke liye",
])
def test_a_hedged_number_is_pre_filled_never_set(sentence):
    found = info(sentence)
    assert found.servings is None
    assert found.servings_question.suggested_words == "4"


@pytest.mark.parametrize("sentence", [
    "4 लोगों के लिए नहीं", "4 logon ke liye nahi", "यह 4 मेहमानों के लिए नहीं है",
])
def test_negation_never_gives_a_count(sentence):
    found = info(sentence)
    assert found.servings is found.servings_question is None


def test_two_different_numbers_are_asked_with_both_as_choices():
    question = info("4 लोगों के लिए", "6 लोगों के लिए").servings_question
    assert (choices(question), question.suggested_words) == (["4", "6"], None)
    assert people("4 लोगों के लिए", "चार जनों के लिए") == (4, 4)


def test_an_amount_for_one_person_may_be_a_rule_of_thumb():
    found = info("एक आदमी के लिए एक कटोरी चावल डालो")
    assert found.servings is None
    assert found.servings_question.suggested_words is None


@pytest.mark.parametrize("answer", ["0", "4-3", "चार", ""])
def test_a_bad_answer_is_never_saved(answer):
    if not answer:  # an empty box is no answer: the question stays
        assert info("3-4 लोगों के लिए", servings_answer=answer).servings_question
        return
    with pytest.raises(ValueError):
        info("3-4 लोगों के लिए", servings_answer=answer)


# Title

@pytest.mark.parametrize("sentence, title", [
    ("आज हम मटर पुलाव बनाएंगे", "मटर पुलाव"), ("aaj hum matar pulao banayenge", "matar pulao"),
    ("aaj main aapko matar pulao banana sikhaungi", "matar pulao"),
    ("आज मैं मटर पुलाव बनाऊंगी", "मटर पुलाव"), ("आज हम बनाएंगे मटर पुलाव", "मटर पुलाव"),
    ("नमस्ते दोस्तों आज हम मटर पुलाव बनाएंगे", "मटर पुलाव"),
    ("आज मैं आलू के पराठे बना रही हूं", "आलू के पराठे"),
    ("आज की रेसिपी है मटर पुलाव", "मटर पुलाव"), ("aaj ki recipe hai matar pulao", "matar pulao"),
    ("आज की रेसिपी मटर पुलाव है", "मटर पुलाव"), ("aaj ki recipe matar pulao hai", "matar pulao"),
    ("नमस्ते दोस्तों आज की हमारी रेसिपी आलू के पराठे है", "आलू के पराठे"),
    ("aaj ki recipe banana shake hai", "banana shake"),
    ("आज की रेसिपी 4 लोगों के लिए मटर पुलाव है", "मटर पुलाव"),
    ("आज हम नए आलू की सब्जी बनाएंगे", "नए आलू की सब्जी"),
    ("aaj hum naye aaloo ki sabzi banayenge", "naye aaloo ki sabzi"),
    ("आज की रेसिपी नए आलू की सब्जी है", "नए आलू की सब्जी"),
    ("आज हम नया पुलाव बनाएंगे", "नया पुलाव"),
    ("आज हम नई रेसिपी मटर पुलाव बनाएंगे", "मटर पुलाव"),  # the recipe is new, not the pulao
    ("आज हम मटर पुलाव की रेसिपी बनाएंगे", "मटर पुलाव"), ("आज हम भुना चिकन बनाएंगे", "भुना चिकन"),
    ("आज हम पाव भाजी बनाएंगे", "पाव भाजी"), ("aaj hum dal makhani banayenge", "dal makhani"),
    ("aaj hum banana shake banayenge", "banana shake"),
    ("आज हम 4 लोगों के लिए मटर पुलाव बनाएंगे", "मटर पुलाव"),
    ("आज हम लगभग 4 लोगों के लिए मटर पुलाव बनाएंगे", "मटर पुलाव"),
])
def test_a_clear_title_is_her_exact_words(sentence, title):
    found = info(sentence)
    assert (found.title, found.title_question) == (title, None)
    assert title in sentence
    assert label_type(sentence) is SegmentType.RECIPE_INFO


@pytest.mark.parametrize("sentence, expected", [
    ("आज हम मटर पुलाव और रायता बनाएंगे", ["मटर पुलाव", "रायता", "मटर पुलाव और रायता"]),
    ("aaj hum chole aur bhature banayenge", ["chole", "bhature", "chole aur bhature"]),
    ("आज हम मटर पुलाव या तहरी बनाएंगे", ["मटर पुलाव", "तहरी"]),
    ("aaj hum pulao ya tahri banayenge", ["pulao", "tahri"]),
    ("आज हम मटर पुलाव बनाएंगे और रायता भी", ["मटर पुलाव", "रायता"]),
    ("आज हम मटर पुलाव, रायता बनाएंगे", ["मटर पुलाव", "रायता", "मटर पुलाव, रायता"]),
    ("आज की रेसिपी है मटर पुलाव और रायता", ["मटर पुलाव", "रायता", "मटर पुलाव और रायता"]),
    ("आज की रेसिपी मटर पुलाव और रायता है", ["मटर पुलाव", "रायता", "मटर पुलाव और रायता"]),
    ("आज की रेसिपी मटर पुलाव या तहरी है", ["मटर पुलाव", "तहरी"]),
    ("aaj ki recipe matar pulao hai aur raita bhi", ["matar pulao", "raita"]),
])
def test_several_dishes_are_choices_and_none_is_picked(sentence, expected):
    found = info(sentence)
    assert found.title is None
    assert choices(found.title_question) == expected
    assert found.title_question.suggested_words is None


def test_two_title_lines_that_differ_are_asked_about():
    found = info("आज हम मटर पुलाव बनाएंगे", "आज हम रायता बनाएंगे")
    assert (found.title, choices(found.title_question)) == (None, ["मटर पुलाव", "रायता"])
    assert found.title_question.suggested_words is None
    assert info("आज हम मटर पुलाव बनाएंगे", "आज की रेसिपी है मटर पुलाव").title == "मटर पुलाव"


@pytest.mark.parametrize("sentence, guess, expected", [
    ("आज हम चाय के साथ पकोड़े बनाएंगे", "पकोड़े", ["पकोड़े", "चाय", "चाय के साथ पकोड़े"]),
    ("aaj hum chai ke saath pakode banayenge", "pakode", ["pakode", "chai", "chai ke saath pakode"]),
    ("आज हम कुकर में पुलाव बनाएंगे", "पुलाव", ["पुलाव"]),
    ("aaj hum kadhai mein paneer banayenge", "paneer", ["paneer"]),
    ("आज शायद हम पुलाव बनाएंगे", "पुलाव", ["पुलाव"]),
    ("मटर पुलाव बनाएंगे", "मटर पुलाव", ["मटर पुलाव"]),  # no "aaj"
    ("आज हम इसमें तड़का बनाएंगे", "तड़का", ["तड़का"]),  # made along the way
    ("आज की रेसिपी चाय के साथ पकोड़े है", "पकोड़े", ["पकोड़े", "चाय", "चाय के साथ पकोड़े"]),
    ("आज की रेसिपी कुकर में पुलाव है", "पुलाव", ["पुलाव"]),
    ("आज की रेसिपी शायद मटर पुलाव है", "मटर पुलाव", ["मटर पुलाव"]),
    ("आज की रेसिपी पाव भाजी है जो बहुत टेस्टी है", "पाव भाजी", ["पाव भाजी"]),
    # One word alone may be a describing word that is missing from the table
    ("आज की रेसिपी पोहा है", "पोहा", ["पोहा"]),
    ("aaj hum pehle pyaaz ka paste banayenge", "pyaaz ka paste", ["pyaaz ka paste"]),
])
def test_other_shapes_only_pre_fill(sentence, guess, expected):
    found = info(sentence)
    assert found.title is None
    assert found.title_question.suggested_words == guess
    assert choices(found.title_question) == expected


@pytest.mark.parametrize("sentence", [
    "आज हम मटर पुलाव नहीं बनाएंगे", "aaj hum pulao nahi banayenge", "आज हम कुछ अच्छा बनाएंगे",
    "आज हम लंच बनाएंगे", "आज की रेसिपी बहुत आसान है", "आज की रेसिपी सबको पसंद आएगी", "पेस्ट बना लो",
    "कुकर में चावल डालो", "4 लोगों के लिए", "आज हम सिर्फ 4 लोगों के लिए बनाएंगे",
    "आज की रेसिपी हेल्दी है", "आज की रेसिपी बड़ी लाजवाब है", "aaj ki recipe bahut easy hai",
    "आज की रेसिपी सबको पसंद आती है", "आज की रेसिपी में पनीर है", "आज की रेसिपी मटर पुलाव नहीं है",
    "आज की रेसिपी बहुत जल्दी बन जाती है", "आज की रेसिपी कौन सी है", "आज की रेसिपी 4 लोगों के लिए है",
    "मटर पुलाव है", "आज हम कुछ नया बनाएंगे", "aaj hum kuch naya banayenge", "आज हम नई रेसिपी बनाएंगे",
    "आज हम कौन सी रेसिपी बनाएंगे",
    "आज मैं सुबह से खाना बना रही हूं", "आज हम क्या बनाएंगे", "आज हम रोटी नहीं पुलाव बनाएंगे",
])
def test_nothing_is_made_up_when_she_names_no_dish(sentence):
    found = info(sentence)
    assert found.title is None
    question = found.title_question
    assert (question.suggested_words, question.choices, question.segment_id) == (None, (), None)
    assert question.message == "What should this recipe be called?"


def test_she_can_type_a_title():
    assert info("कुकर गरम करो", title_answer=" मेरा पुलाव ").title == "मेरा पुलाव"
    assert info("कुकर गरम करो", title_answer="  ").title is None


# Optional, separate, and never in the way

COOK = ("कुकर गरम करो", "दो कटोरी पानी डालो")


@pytest.mark.parametrize("extra", [
    (), ("आज हम मटर पुलाव या तहरी बनाएंगे",), ("34 लोगों के लिए",),
    ("आज हम मटर पुलाव और रायता बनाएंगे", "3-4 लोगों के लिए"),
])
def test_a_missing_or_unclear_title_or_count_never_blocks(extra):
    parts = labelled_recipe(*extra, *COOK)
    report = check_recipe(parts, build_lines(parts))
    assert report.failures == ()
    assert [q for q in report.questions if q.blocking] == []
    asked = [q for q in report.questions if q.rule in {"title_not_clear", "servings_not_clear"}]
    assert len(asked) == len(extra)  # a missing one is an empty field, not a question in the list
    assert {q.priority for q in asked} <= {int(Priority.OPTIONAL)}
    assert not report.recipe_info.title_question.blocking


def test_missing_servings_ask_nothing():
    found = info("आज हम मटर पुलाव बनाएंगे", *COOK)
    assert found.servings is found.servings_question is None


def test_title_and_servings_are_separate():
    both = info("आज हम 4 लोगों के लिए मटर पुलाव बनाएंगे")
    assert (both.title, both.servings.low) == ("मटर पुलाव", 4)
    title_only = info("आज हम 3-4 लोगों के लिए मटर पुलाव बनाएंगे")
    assert (title_only.title, title_only.servings) == ("मटर पुलाव", None)
    servings_only = info("आज हम 4 लोगों के लिए पुलाव या तहरी बनाएंगे")
    assert (servings_only.title, servings_only.servings.low) == (None, 4)


def test_one_part_alone_settles_nothing():
    """Two parts may disagree, so only the whole recipe has a title."""
    (part,) = labelled_recipe("आज हम मटर पुलाव बनाएंगे")
    assert check_part(part).recipe_info is None


def test_an_open_servings_question_does_not_stop_grams():
    parts = labelled_recipe("एक कटोरी मतलब 200 एमएल", "कुकर गरम करो",
                            "34 लोगों के लिए दो कटोरी पानी डालो")
    view = RecipeView(parts)
    report = check_recipe(parts)
    assert "servings_not_clear" in {q.rule for q in report.questions}
    engine = GramsEngine(view, work_out(view), report.questions)
    (water,) = [line for line in build_lines(parts) if line.ingredient == "पानी"]
    assert isinstance(engine.for_line(water), GramRange)


def test_the_pulao_has_its_title_and_servings():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    found = check_recipe(parts, build_lines(parts)).recipe_info
    assert (found.title, found.servings.low, found.servings.unit) == ("मटर पुलाव", 4, "people")
    assert found.title_question is found.servings_question is None
