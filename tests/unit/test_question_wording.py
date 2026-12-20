"""Every question has Hindi and Hinglish wording, and none shows an internal name (issue 23)."""

import ast
import re
from pathlib import Path

import pytest
from andaaz import amount_answers, contracts, fill_habit, sensitive, texture
from andaaz.checker import check_recipe
from andaaz.checker.report import _from_finding, recipe_state_issues
from andaaz.checker.view import Level
from andaaz.contracts import to_plain
from andaaz.findings import question as ask
from andaaz.lines import build_lines
from andaaz.rules.fill_factors import SHAPE_OF_UNIT
from andaaz.rules.number_words import UNITS
from andaaz.rules.question_words import (
    BUTTONS,
    RIGHT_HERE,
    UTENSILS,
    WORDING,
    in_this_utensil,
    this_utensil,
    wording,
)
from andaaz.state import work_out
from andaaz.vessels import Assignment, Pan, _Tracker
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe, part_of, parts_from, raw_labels

BACKEND = Path(__file__).parents[2] / "backend" / "andaaz"
# Types passed on by name in the source, not as plain text
NAMED = {"FILL_NOT_SAID": "fill_not_said", "SAME_FILL": "same_fill_as_her_size",
         "TITLE_NOT_CLEAR": "title_not_clear", "SERVINGS_NOT_CLEAR": "servings_not_clear",
         "WHICH_UTENSIL": "which_utensil"}
LATIN = re.compile(r"[A-Za-z]")
INTERNAL = re.compile(r"P\d+S\d+|\b\w+_\w+\b|\bPan [A-Z]\b|\{|\}")


def asked_in_the_source():
    """Every question type the code can ask, read from the source itself."""
    kinds = set()
    for path in BACKEND.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in {"issue", "Issue"} and \
                    "Level.QUESTION" in ast.get_source_segment(source, node) or name == "question":
                kinds.add(type_of(node.args[0]))
            elif name in {"_ask_where", "_at_her_step_or_ask"}:
                kinds.add(type_of(node.args[1]))
    return kinds - {None}


def type_of(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in NAMED:
        return NAMED[node.id]
    # _ask_where passes "kind" on, and its callers are read above
    assert isinstance(node, ast.Name) and node.id == "kind", ast.dump(node)
    return None


def test_every_question_type_has_wording_and_no_wording_is_left_over():
    assert asked_in_the_source() == {key.split("/")[0] for key in WORDING}


def test_a_question_type_without_wording_cannot_be_asked():
    with pytest.raises(KeyError, match="no approved wording"):
        wording("brand_new_question")


@pytest.mark.parametrize("key", WORDING)
def test_the_hindi_is_hindi_and_the_hinglish_is_latin(key):
    hindi, hinglish = WORDING[key]
    fields = re.compile(r"\{\w+\}")
    assert hindi and hinglish
    assert not LATIN.search(fields.sub("", hindi))
    assert not re.search(r"[\u0900-\u097F]", fields.sub("", hinglish))
    assert sorted(fields.findall(hindi)) == sorted(fields.findall(hinglish))


def test_every_fixed_choice_has_a_button():
    choices = {*texture.AISE_CHOICES, *fill_habit.CHOICES, sensitive.YES, sensitive.CHANGE_IT,
               *amount_answers.DID_YOU_SAY_THIS, "haan", "nahi", "yes", "no", "chhoti chutki (a few grains)", "poori chutki"}
    assert choices == set(BUTTONS)
    for hindi, hinglish in BUTTONS.values():
        assert hindi and not LATIN.search(hindi)
        assert hinglish and not re.search(r"[\u0900-\u097F]", hinglish)


def test_the_approved_buttons():
    assert [BUTTONS[c][0] for c in texture.AISE_CHOICES] == [
        "नरम", "कुरकुरा", "गाढ़ा", "पतला", "मुलायम (बिना गाँठ)", "छोड़ें"]
    assert [BUTTONS[c][0] for c in fill_habit.CHOICES] == ["किनारे तक बराबर", "ऊपर तक ढेर लगाकर"]


def test_soft_and_smooth_are_two_buttons():
    assert BUTTONS["soft"] == ("नरम", "Naram")
    assert BUTTONS["smooth"] == ("मुलायम (बिना गाँठ)", "Mulayam (bina gaanth)")
    assert "स्मूद" not in str([*BUTTONS.values(), *WORDING.values()])


def test_her_spoken_mulayam_is_still_soft():
    from andaaz.rules.labeller_words import TEXTURE_FAMILIES
    from andaaz.text import match_key
    from andaaz.texture import families_of
    assert families_of([match_key("मुलायम")]) == {"soft"}
    assert not any(match_key("मुलायम").startswith(s) for s in TEXTURE_FAMILIES["smooth"])
    (part,) = labelled_recipe("मुलायम लगना चाहिए")
    assert part.labels[0].texture_family.value == "soft"


BLAME = re.compile(r"ग़?गलत|गलती|ग़लत|भूल|galat|galti|bhool|mistake|wrong", re.IGNORECASE)


def test_no_wording_says_she_made_a_mistake():
    for pair in [*WORDING.values(), *BUTTONS.values()]:
        assert not any(BLAME.search(text) for text in pair), pair


# Her utensils, with the grammar of each

@pytest.mark.parametrize("said, this, inside", [
    ("गिलास", "आपका यह गिलास?", "आपके इसी गिलास में"),
    ("कटोरी", "आपकी यह कटोरी?", "आपकी इसी कटोरी में"),
    ("कप", "आपका यह कप?", "आपके इसी कप में"),
    ("चम्मच", "आपका यह चम्मच?", "आपके इसी चम्मच में"),
    ("कटोरियां", "आपकी यह कटोरी?", "आपकी इसी कटोरी में"),  # "do katoriyan", one of them
    ("कटोरा", "आपका यह कटोरा?", "आपके इसी कटोरे में"),
    ("चमचे", "आपका यह चमचा?", "आपके इसी चमचे में"),
    ("कलछी", "आपकी यह कलछी?", "आपकी इसी कलछी में"),
])
def test_her_utensil_has_the_right_grammar(said, this, inside):
    assert (this_utensil(said)[0], in_this_utensil(said)[0]) == (this, inside)


def test_the_utensils_in_hinglish():
    assert (this_utensil("glass")[1], in_this_utensil("glass")[1]) == (
        "Aapka yeh gilaas?", "Aapke isi gilaas mein")
    assert (this_utensil("katori")[1], in_this_utensil("katori")[1]) == (
        "Aapki yeh katori?", "Aapki isi katori mein")


def test_every_utensil_word_has_its_grammar():
    assert set(UTENSILS) == {key for key, unit in UNITS.items() if unit in SHAPE_OF_UNIT}


# The questions themselves, from sentences that raise them

def shown_words(question):
    """All she can see of one question. A pre-fill that matches a button shows its words."""
    buttons = {button.value: button for button in question.buttons}
    texts = [question.message, question.hinglish]
    texts += [text for button in question.buttons for text in (button.hindi, button.hinglish)]
    if question.suggested_words and question.suggested_words not in buttons:
        texts.append(question.suggested_words)
    return texts


def questions_of(*sentences):
    parts = labelled_recipe(*sentences)
    report = check_recipe(parts, build_lines(parts))
    return [*report.questions, *filter(None, [report.recipe_info.title_question])]


ASKS = {
    "misheard_amount": ("कुकर गरम करो", "35 कटोरी पानी डालो"),
    "unclear_amount": ("कुकर गरम करो", "साढ़े चम्मच हल्दी डालो"),
    "labeller_unsure": ("कुकर में दाल डालो", "फुलझड़ी होने तक पकाओ"),
    "correction_target": ("कुकर गरम करो", "सॉरी डेढ़ चम्मच"),
    "sensitive_amount": ("कुकर में दाल डालो", "एक चुटकी हींग डालो"),
    "aise_needs_an_answer": ("ऐसा हो जाना चाहिए",),
    "move_needs_answer": ("कुकर में घी डालो", "प्याज डालो", "अरे जीरा तो पहले डालना था"),
    "when_added": ("कुकर में घी डालो", "हाँ जीरा पहले डाला था"),
    "recap_only": ("कुकर में घी डालो", "तो हमने डाला", "घी", "मटर"),
    "prep_never_added": ("कुकर में घी डालो", "टमाटर काट लो"),
    "promise_kept": ("कुकर में घी डालो", "बाद में ऊपर से धनिया डालेंगे"),
    "done_not_shown": ("कुकर में प्याज डालो", "सुनहरा होने तक भुनो"),
    "fill_not_said": ("कुकर गरम करो", "दो कटोरी चावल डालो"),
    "same_fill_as_her_size": ("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो"),
    "size_needs_a_food": ("एक कटोरी मतलब 200 ग्राम",),
    "size_food_never_added": ("एक कटोरी चावल मतलब 200 ग्राम",),
    "servings_not_clear": ("34 लोगों के लिए",),
    "title_not_clear": ("आज हम पुलाव या तहरी बनाएंगे",),
}


@pytest.mark.parametrize("kind", ASKS)
def test_a_real_question_is_plain_hindi_with_no_internal_name(kind):
    questions = questions_of(*ASKS[kind])
    assert kind in {q.rule for q in questions}
    for question in questions:
        for text in shown_words(question):
            assert text and not INTERNAL.search(text), text
            assert question.rule not in text
        assert not LATIN.search(question.message), question.message
        assert all(not LATIN.search(button.hindi) for button in question.buttons)
        assert [button.value for button in question.buttons] == list(question.choices)
        assert question.log_detail  # the reason is kept, in its own field


class Pans:
    def __init__(self, answers):
        self.answers = answers

    def which_pan(self, segment_id, candidates):
        return self.answers.get(segment_id)


def test_pans_are_shown_in_her_words_with_what_is_in_them():
    parts = parts_from("labels_dal_tadka", raw_labels("labels_dal_tadka"))
    view = RecipeView(parts)
    state = work_out(view, video=Pans({"P1S5": "C"}), position=Pans({"P1S5": "C"}))
    (question,) = [i for i in recipe_state_issues(view, state)
                   if i.level is Level.QUESTION and i.rule == "which_pan"]
    assert set(question.choices) == {"B", "C"}
    for text in shown_words(question):
        assert not re.fullmatch(r"[A-Z]", text) and not INTERNAL.search(text), text


def test_an_unnamed_pan_left_over_has_no_letter():
    parts = labelled_recipe("काजू डालो", "कुकर में दाल डालो", "कुकर में नमक डालो", "कुकर में पानी डालो")
    (question,) = [q for q in check_recipe(parts).questions if q.rule == "pan_left_over"]
    assert question.message == \
        'आपने "काजू डालो" कहा। उस बर्तन में जो था (काजू), उसका क्या किया?'
    assert question.hinglish == \
        'Aapne "काजू डालो" kaha. Us bartan mein jo tha (काजू), uska kya kiya?'


def which_pan(video, *sentences_and_labels):
    """The one which_pan question, from hand labels and a fixed video answer."""
    view = RecipeView([part_of(*sentences_and_labels)])
    state = work_out(view, video=Pans(video))
    (question,) = [i for i in recipe_state_issues(view, state)
                   if i.rule in {"which_pan", "transfer_source"}]
    return question


def add(sentence, ingredient, **label):
    return (sentence, {"type": "step", "time_tag": "now", "vessel_event": "add", "items": [
        {"ingredient_words": [ingredient], "amount_words": [], "prep_words": []}], **label})


COOKER = add("कुकर में दाल डालो", 3, vessel_words=[1, 2], vessel="B")


def test_a_pan_she_never_named_is_shown_by_her_own_sentence():
    question = which_pan({"P1S3": "A"}, add("काजू डालो", 1), COOKER, add("नमक डालो", 1))
    assert question.message == "नमक: इसे किस बर्तन में डाला था?"
    assert {b.value: (b.hindi, b.hinglish) for b in question.buttons} == {
        "A": ('"काजू डालो" (काजू)',) * 2, "B": ("कुकर (दाल)",) * 2}


def test_contents_that_are_only_assumed_are_not_shown():
    """The video cannot see S3, so the garlic is in the cooker by the thread alone."""
    question = which_pan({"P1S4": "A"}, add("काजू डालो", 1), COOKER, add("लहसुन डालो", 1),
                         add("नमक डालो", 1))
    view = RecipeView([part_of(add("काजू डालो", 1), COOKER, add("लहसुन डालो", 1))])
    kitchen = work_out(view).kitchen
    assert (kitchen.assignments["P1S3"].assumed, kitchen.contents("B")) == (True, ["दाल", "लहसुन"])
    shown = {b.value: b.hindi for b in question.buttons}
    assert shown == {"A": '"काजू डालो" (काजू)', "B": "कुकर (दाल)"}  # no लहसुन


def test_pans_that_read_the_same_have_no_buttons_so_she_types():
    """Two unnamed pans with one sentence each, word for word: buttons could not tell them
    apart, and "first pan" is not hers."""
    parts = labelled_recipe("काजू डालो", "काजू डालो")
    tracker = _Tracker(RecipeView(parts), None, None, None)
    for letter, full_id in (("A", "P1S1"), ("B", "P1S2")):
        tracker.pans[letter] = Pan(letter, None, None)
        tracker.state.assignments[full_id] = Assignment(full_id, letter, ("only_pan",))
    assert tracker._pan_buttons(("A", "B")) == ()
    tracker.state.assignments["P1S2"] = Assignment("P1S2", "B", ("thread",), assumed=True)
    assert tracker._pan_buttons(("B",)) == ()  # no sentence that is surely about it
    tracker.pans["B"].her_words = "तवा"
    assert [b.hindi for b in tracker._pan_buttons(("A", "B"))] == ['"काजू डालो"', "तवा"]


def test_an_unnamed_garnish_pan_is_shown_by_her_own_sentence():
    view = RecipeView([part_of(
        add("काजू भून लो गार्निश के लिए", 1, action_words=[2, 3]), COOKER,
        add("काजू दाल में डाल दो", 1, vessel_event="transfer", vessel="B", vessel_words=[2, 3]),
        add("दाल को दस मिनट पकाओ", 1, vessel_event="none", action_words=[5]))])
    (question,) = [i for i in recipe_state_issues(view, work_out(view)) if i.rule == "role_mismatch"]
    assert question.message == \
        '"काजू भून लो गार्निश के लिए": यह गार्निश के लिए है, या पकाते समय डालना है?'


ORDER_WORDS = re.compile(r"पहला|पहले बर्तन|दूसरा|दूसरे|तीसर|pehla|pehle bartan|doosr|teesr")


def test_no_wording_names_or_numbers_a_pan_for_her():
    for pair in [*WORDING.values(), *BUTTONS.values()]:
        assert not any(ORDER_WORDS.search(text) for text in pair), pair


def test_right_here_is_only_for_is_this_step_placed_right():
    view = RecipeView(labelled_recipe("कुकर में घी डालो", "प्याज डालो", "जीरा डालो"))
    for kind, words in WORDING.items():
        assert ("यहीं ठीक है" in words[0]) == (kind == "move_needs_answer/after_step")
    for kind in ("move_needs_answer", "forgot_where", "when_added", "recap_only", "prep_never_added"):
        issue = _from_finding(view, ask(kind, "P1S3", "why", ingredient="जीरा",
                                        choices=("P1S1", "P1S3")))
        first, last = issue.buttons
        assert (first.hindi, last.value) == ("कुकर में घी डालो", "P1S3")
        shown = (last.hindi, last.hinglish)
        assert shown == (RIGHT_HERE if kind == "move_needs_answer" else ("जीरा डालो",) * 2)


def test_the_approved_text_of_the_pulao_questions():
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    asked = {q.rule: (q.message, q.hinglish) for q in check_recipe(parts).questions}
    assert asked["move_needs_answer"] == (
        'जीरा: इसे "घी गरम होने दो" के बाद डालना था, या यहीं ठीक है?',
        'जीरा: ise "घी गरम होने दो" ke baad daalna tha, ya yahin theek hai?')
    assert asked["misheard_amount"][0] == \
        'ठीक से सुनाई नहीं दिया। क्या आपने "साढ़े तीन कटोरी" कहा था?'
    assert asked["recap_only"] == ("मटर: इसे कब डाला था?", "मटर: ise kab daala tha?")


def test_forgetting_without_a_place_uses_the_approved_wording():
    assert wording("forgot_where", thing="जीरा") == (
        "जीरा: इसे कब डालना था?", "जीरा: ise kab daalna tha?")


def test_a_masculine_utensil_keeps_the_grammar():
    (question,) = [q for q in questions_of("एक गिलास चावल मतलब 200 ग्राम", "कुकर में दो गिलास चावल डालो")
                   if q.rule == "same_fill_as_her_size"]
    assert question.message == \
        '"दो गिलास": आपके इसी गिलास में, उतना ही भरकर जितने में 200 ग्राम आता है?'
    assert question.hinglish == \
        '"दो गिलास": Aapke isi gilaas mein, utna hi bharkar jitne mein 200 gram aata hai?'


def test_a_misheard_pinch_is_asked_with_the_likely_word():
    (question,) = [q for q in questions_of("कुकर गरम करो", "एक छुट्टी हल्दी डालो")
                   if q.rule == "misheard_amount"]
    assert '"एक चुटकी"' in question.message


def test_both_languages_and_the_log_detail_are_stored():
    (question,) = [q for q in questions_of("कुकर गरम करो", "35 कटोरी पानी डालो")
                   if q.rule == "misheard_amount"]
    stored = to_plain(question)
    assert stored["message"] and stored["hinglish"]
    assert "likely_misheard_half" in stored["log_detail"]
    assert stored["buttons"][0] == {"value": "haan, yahi kaha tha", "hindi": "हाँ, यही कहा था",
                                    "hinglish": "Haan, yahi kaha tha"}
    assert stored["answer_to"] == "P1S2/1"
    fields = {field.name for field in contracts.dataclasses.fields(contracts.Question)}
    assert {"text", "hinglish", "buttons", "log_detail", "answer_to"} <= fields
