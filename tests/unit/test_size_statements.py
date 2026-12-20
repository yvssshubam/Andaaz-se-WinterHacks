"""Her size lines are labelled size_statement, and never lose or add anything."""

import pytest
from andaaz.checker import CheckSettings, LabelledPart, check_recipe
from andaaz.contracts import SegmentType
from andaaz.grams import GramRange, GramsEngine, NoGrams, Why
from andaaz.labeller_rules import label_segments
from andaaz.lines import build_lines
from andaaz.rules.size_words import says_not_sure
from andaaz.sizes import read_statement, said_sizes
from andaaz.state import work_out
from andaaz.view import RecipeView
from checker_helpers import labelled_recipe, part_of, segment

COOK_RICE = "कुकर में दो कटोरी चावल डालो"


def types(*sentences):
    (part,) = labelled_recipe(*sentences)
    return {label.segment_id: label.type for label in part.labels}


def rules(*sentences):
    return [(issue.rule, issue.segment_id) for issue in check_recipe(labelled_recipe(*sentences)).issues]


def rice_grams(*sentences):
    parts = labelled_recipe(*sentences)
    view = RecipeView(parts)
    engine = GramsEngine(view, work_out(view), check_recipe(parts).questions)
    line = next(line for line in build_lines(parts) if line.ingredient == "चावल" and line.amount)
    return engine.for_line(line)


@pytest.mark.parametrize("sentence", [
    "एक कटोरी मतलब 200 ग्राम", "ek katori matlab 200 gram", "एक कटोरी चावल मतलब 200 ग्राम",
    "एक कटोरी यानी 150 एमएल", "मेरी एक कटोरी मतलब 200 ग्राम होती है", "एक कटोरी मतलब दो सौ ग्राम",
    "एक बड़ी कटोरी मतलब 200 ग्राम", "एक कटोरी मतलब 200 ग्राम चावल", "एक कप मतलब 200 एमएल",
])
def test_her_size_is_labelled_and_understood(sentence):
    parts = labelled_recipe(sentence)
    (label,) = parts[0].labels  # no longer on the "We didn't understand" list
    assert label.type is SegmentType.SIZE_STATEMENT
    assert label.items == () and label.vessel is None
    assert check_recipe(parts, build_lines(parts)).failures == ()
    assert len(said_sizes(RecipeView(parts))) == 1


@pytest.mark.parametrize("sentence", [
    "एक कटोरी चावल डालो मतलब 200 ग्राम",  # this adds rice
    "एक कटोरी चावल मतलब 200 ग्राम डालो",
    "और एक कटोरी चावल मतलब 200 ग्राम",  # may carry on the add before it
    "एक कटोरी मतलब लगभग 200 ग्राम", "एक कटोरी मतलब 200 ग्राम समझ लो", "एक कटोरी मतलब शायद 200 ग्राम",
    "दूसरी एक कटोरी मतलब 200 ग्राम", "35 कटोरी मतलब 200 ग्राम", "एक कटोरी मतलब 200 ग्राम नहीं",
    "एक कटोरी मतलब 200 ग्राम या 250 ग्राम", "एक चुटकी मतलब 1 ग्राम", "सॉरी एक कटोरी मतलब 200 ग्राम",
])
def test_anything_less_plain_still_goes_to_her(sentence):
    unplaced = label_segments([segment(sentence)])["unplaced"]
    assert [row["segment_id"] for row in unplaced] == ["S1"]


def test_a_size_statement_puts_nothing_in_the_recipe():
    parts = labelled_recipe("कुकर गरम करो", "एक कटोरी चावल मतलब 200 ग्राम", COOK_RICE)
    state = work_out(RecipeView(parts))
    assert [p.segment_id for p in state.timeline.placements if p.counted] == ["P1S3"]
    assert state.kitchen.pan_of("P1S2") is None
    (line,) = [line for line in build_lines(parts) if line.segment_id == "P1S2"]
    assert (line.ingredient, line.amount) == (None, None)
    assert line.her_words == "एक कटोरी चावल मतलब 200 ग्राम"


def test_inside_a_list_the_list_goes_on():
    found = types("सामग्री", "एक कटोरी मतलब 200 ग्राम", "दो कटोरी चावल")
    assert found["S2"] is SegmentType.SIZE_STATEMENT
    assert found["S3"] is SegmentType.INGREDIENT_AMOUNT


def test_words_that_are_not_a_food_do_not_become_one():
    for sentence in ("मेरी एक कटोरी मतलब 200 ग्राम", "एक कटोरी स्टील वाली मतलब 200 ग्राम",
                     "एक कटोरी मतलब 200 ग्राम चावल और आटा"):
        assert ("size_needs_a_food", "P1S1") in rules(sentence, COOK_RICE), sentence


def test_a_food_she_named_elsewhere_counts_even_without_a_table_weight():
    parts = labelled_recipe("एक कटोरी गुड़ मतलब 250 ग्राम", "कुकर में दो कटोरी गुड़ डालो")
    (said,) = said_sizes(RecipeView(parts))
    assert not said.needs_food


def test_a_food_that_goes_in_nowhere_is_asked_about():
    """She may have meant that she added it: nothing is dropped quietly."""
    (question,) = check_recipe(labelled_recipe("एक कटोरी चावल मतलब 200 ग्राम")).questions
    assert (question.rule, question.blocking) == ("size_food_never_added", False)
    assert ("size_food_never_added", "P1S1") not in rules("एक कटोरी चावल मतलब 200 ग्राम", COOK_RICE)


# Corrections of a size: blocking, and no grams meanwhile

def test_a_settled_size_gives_grams():
    assert rice_grams("एक कटोरी चावल मतलब 200 ग्राम", COOK_RICE).shown == (140, 1040)


@pytest.mark.parametrize("correction", ["सॉरी 250 ग्राम", "सॉरी चावल 250 ग्राम", "सॉरी वो तो ज़्यादा था"])
def test_a_corrected_size_is_not_used(correction):
    sentences = ("एक कटोरी चावल मतलब 200 ग्राम", correction, COOK_RICE)
    assert isinstance(rice_grams(*sentences), NoGrams)


def test_the_correction_of_a_size_blocks():
    report = check_recipe(labelled_recipe("एक कटोरी चावल मतलब 200 ग्राम", "सॉरी 250 ग्राम", COOK_RICE))
    assert [(q.rule, q.segment_id, q.blocking) for q in report.questions] == [
        ("correction_target", "P1S2", True), ("fill_not_said", "P1S3", False)]


def test_a_correction_after_a_size_may_also_mean_the_rice():
    sentences = (COOK_RICE, "एक कटोरी चावल मतलब 200 ग्राम", "सॉरी तीन कटोरी")
    assert rice_grams(*sentences) == NoGrams(Why.CORRECTION_OPEN)


def test_a_correction_of_something_else_leaves_the_size_alone():
    sentences = ("एक कटोरी चावल मतलब 200 ग्राम", COOK_RICE, "दो चम्मच नमक डालो", "सॉरी डेढ़ चम्मच")
    assert isinstance(rice_grams(*sentences), GramRange)


def test_an_unsure_word_in_a_size_is_only_a_note():
    (part,) = labelled_recipe("एक कटोरी मतलब 200 ग्राम")
    unsure = LabelledPart(1, (segment("एक कटोरी मतलब 200 ग्राम", confidence=0.2),), part.labels)
    assert "low_confidence_amount" in {n.rule for n in check_recipe([unsure]).notes}


def test_sugar_in_a_size_statement_still_makes_the_dish_sweet():
    parts = labelled_recipe("एक कटोरी चीनी मतलब 200 ग्राम", "पतीले में दूध डालो", "एक चुटकी नमक डालो")
    asked = {q.rule for q in check_recipe(parts, settings=CheckSettings()).questions}
    assert "sensitive_amount" in asked


# The approved word lists (2026-12-19)

IGNORED = ["मेरी", "मेरा", "मेरे", "हमारी", "हमारा", "हमारे", "meri", "mera", "mere", "hamari", "hamara", "hamare"]
NOT_SURE = ["समझ", "समझो", "समझिए", "मान", "मानो", "मानना", "लगभग", "करीब", "होगा", "होगी", "होंगे", "शायद", "तकरीबन", "तक़रीबन", "samajh", "samjho", "maan", "maano", "lagbhag", "kareeb", "karib", "hoga", "hogi", "shayad", "takreeban", "ish"]


@pytest.mark.parametrize("word", IGNORED)
def test_whose_katori_it_is_changes_nothing(word):
    assert read_statement([word, *["एक", "कटोरी", "मतलब", "200", "ग्राम"]])


@pytest.mark.parametrize("word", ["होता", "होती", "होते", "hota", "hoti", "hote"])
def test_habitually_changes_nothing(word):
    assert read_statement([*["एक", "कटोरी", "मतलब", "200", "ग्राम"], word, "है"])


@pytest.mark.parametrize("word", NOT_SURE)
def test_a_guess_is_never_her_size(word):
    for said in ([*["एक", "कटोरी", "मतलब", "200", "ग्राम"], word], [word, *["एक", "कटोरी", "मतलब", "200", "ml"]]):
        assert says_not_sure(said)
        assert read_statement(said) is None


@pytest.mark.parametrize("sentence", [
    "एक कटोरी मतलब 200 ग्राम के आसपास", "एक कटोरी मतलब 200 ग्राम से थोड़ा कम",
    "एक कटोरी मतलब 200 ग्राम से थोड़ा ज़्यादा", "एक कटोरी मतलब 200 ml नहीं होती",
    "ek katori matlab 200 ml nahi hoti",
])
def test_about_more_less_and_not_are_never_her_size(sentence):
    assert read_statement(sentence.split()) is None
    assert label_segments([segment(sentence)])["labels"] == []


@pytest.mark.parametrize("sentence", [
    "मान लो 200 ग्राम", "इसे 200 ग्राम समझ लो", "200 ग्राम होगी", "meri katori 200 ml ki hogi",
])
def test_a_guess_goes_to_her_and_names_no_ingredient(sentence):
    """ "Maan", "samajh" and "hogi" used to be labelled as ingredients."""
    assert says_not_sure(sentence.split())
    assert label_segments([segment(sentence)])["labels"] == []


def test_the_checker_refuses_maan_as_an_ingredient_from_any_labeller():
    part = part_of(("मान लो 200 ग्राम", {
        "type": "ingredient_amount",
        "items": [{"ingredient_words": [1], "amount_words": [3, 4], "prep_words": []}]}))
    assert "ingredient_in_her_words" in {issue.rule for issue in check_recipe([part]).failures}


def test_a_negated_size_is_never_accepted():
    assert label_segments([segment("200 ml नहीं होती")])["labels"] == []


def test_only_whole_words_match_and_man_is_not_maan():
    assert not says_not_sure(["मानक", "कटोरी", "200", "ml"])
    assert not says_not_sure(["man", "katori", "200", "ml"])
    assert says_not_sure(["Maan,", "lo", "200", "ml"])


def test_grams_alone_pre_fill_water_and_give_no_grams():
    sentences = ("एक कटोरी मतलब 200 ग्राम", COOK_RICE)
    question, _ = check_recipe(labelled_recipe(*sentences)).questions  # and level or heaped
    assert (question.rule, question.suggested_words) == ("size_needs_a_food", "200 ml water?")
    assert rice_grams(*sentences) == NoGrams(Why.UTENSIL)


# The three shapes with no number before "katori" (approved 2026-12-19)

@pytest.mark.parametrize("sentence, measure", [
    ("मेरी कटोरी 200 ml की होती है", "ml"), ("मेरी कटोरी मतलब 200 ml होती है", "ml"),
    ("meri katori 200 ml ki hoti hai", "ml"), ("हमारी कटोरी यानी 200 ml", "ml"),
    ("मेरी कटोरी 200 ml की है", "ml"), ("कटोरी 200 ml की होती है", "ml"),
    ("200 ml की कटोरी", "ml"), ("200 ml की कटोरी है", "ml"), ("200 ml ki katori", "ml"),
    ("मेरी कटोरी में 200 ग्राम चावल आता है", "gram"), ("कटोरी में 200 ml पानी आता है", "ml"),
    ("meri katori mein 200 gram chawal aata hai", "gram"),
])
def test_the_three_shapes_are_her_size(sentence, measure):
    parts = labelled_recipe(sentence)
    assert types(sentence)["S1"] is SegmentType.SIZE_STATEMENT
    (said,) = said_sizes(RecipeView(parts))
    assert (said.unit, said.size.low, said.size.high, said.size.measure) == (
        "katori", 140, 260, measure)
    report = check_recipe(parts, build_lines(parts))
    assert report.failures == ()


def test_a_size_word_stays_with_the_utensil():
    (said,) = said_sizes(RecipeView(labelled_recipe("मेरी छोटी कटोरी 100 ml की होती है")))
    assert said.unit_size == "small"


def test_rice_in_her_katori_counts_for_rice_only():
    size = "मेरी कटोरी में 200 ग्राम चावल आता है"
    assert rice_grams(size, COOK_RICE).shown == (140, 1040)
    (said,) = said_sizes(RecipeView(labelled_recipe(size, COOK_RICE)))
    assert said.food == frozenset({"चावल"})
    assert check_recipe(labelled_recipe(size)).questions == ()  # plainly no add: nothing to ask


@pytest.mark.parametrize("sentence", [
    "मेरी कटोरी मतलब 200 ग्राम होती है", "मेरी कटोरी मतलब 200 ग्राम", "200 ग्राम की कटोरी",
    "मेरी कटोरी में 200 ग्राम आता है",
])
def test_grams_with_no_food_are_never_quietly_ml(sentence):
    question, _ = check_recipe(labelled_recipe(sentence, COOK_RICE)).questions  # and level or heaped
    assert (question.rule, question.suggested_words) == ("size_needs_a_food", "200 ml water?")
    (said,) = said_sizes(RecipeView(labelled_recipe(sentence)))
    assert (said.size.measure, said.food) == ("gram", None)
    assert rice_grams(sentence, COOK_RICE) == NoGrams(Why.UTENSIL)


@pytest.mark.parametrize("sentence", [
    "कटोरी मतलब 400 ग्राम", "कटोरी मतलब 400 ml", "katori matlab 400 gram",  # "do" may be lost
    "यह कटोरी मतलब 400 ग्राम", "कटोरी 400 ml", "कटोरी 400 ml की है",
    "मेरी कटोरी 200 ml", "मेरी कटोरी 200 ग्राम चावल",  # may be an amount
    "मेरी कटोरी में 200 ग्राम चावल है", "मेरी कटोरी में 200 ग्राम चावल डालो",  # in it now
    "मेरी कटोरी में 200 ग्राम चावल आएगा",
    "200 ml की कटोरी से दो कटोरी चावल डालो", "200 ml की कटोरी लो", "200 ml वाली कटोरी",
    "बाज़ार की कटोरी 200 ml की होती है", "दूसरी कटोरी 200 ml की होती है",
    "मेरी कटोरी 35 कटोरी की होती है", "मेरी कटोरी 200 ml की नहीं होती",
    "मेरी कटोरी 200 ml की होगी", "मेरी चुटकी 1 ग्राम की होती है", "मेरी कटोरी और गिलास 200 ml के होते हैं",
])
def test_the_guard_leaves_everything_else_to_her(sentence):
    assert read_statement(sentence.split()) is None
    assert SegmentType.SIZE_STATEMENT not in types(sentence).values()
    assert isinstance(rice_grams(sentence, COOK_RICE), NoGrams)


@pytest.mark.parametrize("sentence", [
    "मानक कटोरी 200 ml", "मानक कटोरी 200 ml की होती है", "मानक कटोरी मतलब 200 ml होती है",
    "हमारी मानक कटोरी 200 ml की होती है", "एक कटोरी मतलब मानक 200 ml", "standard katori 200 ml ki hoti hai",
])
def test_a_standard_katori_is_never_her_size(sentence):
    parts = labelled_recipe(sentence, COOK_RICE)
    assert said_sizes(RecipeView(parts)) == []
    assert "S1" not in {label.segment_id for label in parts[0].labels}  # her words, unconfirmed
    assert rice_grams(sentence, COOK_RICE) == NoGrams(Why.UTENSIL)


# The fourth shape: "ek katori 200 ml ki hoti hai" (approved 2026-12-19)

@pytest.mark.parametrize("sentence", [
    "एक कटोरी 200 ml की होती है", "ek katori 200 ml ki hoti hai", "1 कटोरी 200 ml की होती है",
    "मेरी एक कटोरी 200 ml की होती है", "एक कटोरी दो सौ एमएल की होती है",
])
def test_one_katori_is_so_many_ml(sentence):
    parts = labelled_recipe(sentence, COOK_RICE)
    (said,) = said_sizes(RecipeView(parts))
    assert (said.unit, said.size.low, said.size.high) == ("katori", 140, 260)
    assert check_recipe(parts).failures == ()
    assert isinstance(rice_grams(sentence, COOK_RICE), GramRange)


@pytest.mark.parametrize("sentence", [
    "दो कटोरी 400 ml की होती है", "2 कटोरी 400 ml की होती हैं", "डेढ़ कटोरी 300 ml की होती है",
    "आधी कटोरी 100 ml की होती है", "तीन कटोरी 600 ml की होती है",  # only "ek" or 1
    "एक कटोरी 200 ml की", "एक कटोरी 200 ml",  # no "hoti hai"
    "एक कटोरी 200 ml की नहीं होती है", "एक कटोरी लगभग 200 ml की होती है",
    "एक कटोरी 200 ml की होगी", "मानक कटोरी 200 ml की होती है", "एक मानक कटोरी 200 ml की होती है",
    "बाज़ार की एक कटोरी 200 ml की होती है", "दूसरी एक कटोरी 200 ml की होती है",
    "एक कटोरी 200 से 250 ml की होती है", "एक चुटकी 2 ग्राम की होती है",
    "एक कटोरी 200 ml की डालो",
])
def test_anything_else_goes_to_her(sentence):
    assert read_statement(sentence.split()) is None
    assert SegmentType.SIZE_STATEMENT not in types(sentence).values()
    assert isinstance(rice_grams(sentence, COOK_RICE), NoGrams)


def test_the_fourth_shape_in_grams_alone_is_still_a_question():
    sentence = "एक कटोरी 200 ग्राम की होती है"
    question, _ = check_recipe(labelled_recipe(sentence, COOK_RICE)).questions
    assert (question.rule, question.suggested_words) == ("size_needs_a_food", "200 ml water?")
    assert rice_grams(sentence, COOK_RICE) == NoGrams(Why.UTENSIL)


@pytest.mark.parametrize("sentence", [
    "दो कटोरी चावल में उबाल आता है", "चावल में 5 मिनट में उबाल आता है", "खुशबू आती है",
    "पानी ऊपर आता है", "दो सीटी आते ही बंद करो",
])
def test_aata_means_holds_only_in_a_size_line(sentence):
    assert read_statement(sentence.split()) is None
    assert SegmentType.SIZE_STATEMENT not in types(sentence).values()
    (said,) = said_sizes(RecipeView(labelled_recipe("मेरी कटोरी में 200 ग्राम चावल आता है")))
    assert said.size.measure == "gram"
