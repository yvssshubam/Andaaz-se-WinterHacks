"""Grams (S08): the approved examples, and every reason a line has none."""

from fractions import Fraction

import pytest
from andaaz.card import fits_the_card
from andaaz.checker import CheckSettings, check_recipe
from andaaz.contracts import Fill, SizeState, UtensilSize
from andaaz.grams import GramRange, GramsEngine, NoGrams, Why
from andaaz.lines import build_lines
from andaaz.rules.fill_factors import HALF, HEAPED, LEVEL, fill_range
from andaaz.rules.weight_per_ml import BANDS, FOODS, food_named
from andaaz.sizes import UtensilLink, said_sizes, size_text
from andaaz.state import work_out
from andaaz.text import match_key
from andaaz.view import RecipeView, SavedAnswer
from checker_helpers import correct_lines, labelled_recipe, parts_from, raw_labels


def about(low, high, source="ar_capture"):
    return UtensilSize(SizeState.APPROXIMATE, Fraction(low), Fraction(high), "ml", source)


# The design doc's example katori, and a test spoon. Neither is used by the app.
KATORI = UtensilLink("katori", about(170, 190), confirmed=True)
SPOON = UtensilLink("spoon", about("4.5", "5.5"), confirmed=True)


def engine(parts, **settings):
    chosen = CheckSettings(**settings)
    view = RecipeView(parts, chosen)
    report = check_recipe(parts, settings=chosen)
    return GramsEngine(view, work_out(view), report.questions)


def grams(parts, segment_id, link=None, **settings):
    lines = [line for line in build_lines(parts)
             if line.segment_id == segment_id and line.amount is not None]
    return engine(parts, **settings).for_line(lines[0], link)


def cooked(sentence, link, **settings):
    """Grams for one add into a named cooker."""
    return grams(labelled_recipe("कुकर गरम करो", sentence), "P1S2", link, **settings)


def why(result):
    assert isinstance(result, NoGrams), result
    return result.reason


# The approved weight and fill examples

@pytest.mark.parametrize("sentence, link, shown", [
    ("पौने दो कटोरी चावल डालो", KATORI, (220, 600)),
    ("पौने दो कटोरी भर के चावल डालो", KATORI, (260, 600)),
    ("पौने दो समतल कटोरी चावल डालो", KATORI, (220, 300)),
    ("दो कटोरी आटा डालो", KATORI, (140, 450)),
    ("दो समतल कटोरी आटा डालो", KATORI, (140, 230)),
    ("साढ़े तीन कटोरी पानी डालो", KATORI, (580, 680)),
    ("डेढ़ चम्मच नमक डालो", SPOON, (5, 25)),
    ("डेढ़ समतल चम्मच नमक डालो", SPOON, (5, 15)),
    ("दो चम्मच तेल डालो", SPOON, (5, 15)),
    ("दो चम्मच घी डालो", SPOON, (5, 25)),
    ("एक कटोरी आधी भरी दूध डालो", KATORI, (60, 130)),
])
def test_the_approved_examples(sentence, link, shown):
    result = cooked(sentence, link)
    assert isinstance(result, GramRange), result
    assert result.shown == shown
    assert result.text == f"about {shown[0]} to {shown[1]} g"


def test_heaping_does_not_change_a_liquid():
    assert cooked("दो कटोरी भर के पानी डालो", KATORI) == cooked("दो कटोरी पानी डालो", KATORI)


def test_a_range_she_said_widens_the_grams():
    one, both = cooked("दो कटोरी पानी डालो", KATORI), cooked("दो तीन कटोरी पानी डालो", KATORI)
    assert (both.low, both.high) == (one.low, one.high * Fraction(3, 2))


# Never grams

@pytest.mark.parametrize("sentence, link, reason", [
    ("एक चुटकी हींग डालो", SPOON, Why.PINCH_OR_HANDFUL),
    ("एक चुटकी हल्दी डालो", SPOON, Why.PINCH_OR_HANDFUL),
    ("एक मुट्ठी धनिया डालो", KATORI, Why.PINCH_OR_HANDFUL),
    ("दो प्याज डालो", KATORI, Why.COUNTED),
    ("200 ग्राम चावल डालो", KATORI, Why.REAL_UNITS),
    ("35 कटोरी पानी डालो", KATORI, Why.AMOUNT_UNCLEAR),
    ("125 कटोरी चावल डालो", KATORI, Why.AMOUNT_UNCLEAR),
    ("दो चम्मच पिसी चीनी डालो", SPOON, Why.PREPARED),
    ("एक कटोरी कटे टमाटर डालो", KATORI, Why.PREPARED),
    ("दो कटोरी उबले चावल डालो", KATORI, Why.PREPARED),
    ("दो कटोरी गुड़ डालो", KATORI, Why.FOOD_UNKNOWN),
    ("दो चम्मच गरम मसाला डालो", SPOON, Why.FOOD_UNKNOWN),
])
def test_lines_that_never_get_grams(sentence, link, reason):
    assert why(cooked(sentence, link)) is reason


@pytest.mark.parametrize("link, reason", [
    (None, Why.UTENSIL),
    (UtensilLink("katori", about(170, 190), confirmed=False), Why.UTENSIL),  # an assumed link
    (SPOON, Why.UTENSIL),  # another utensil
    (UtensilLink("katori", UtensilSize(), confirmed=True), Why.SIZE_UNKNOWN),
    (UtensilLink("katori", UtensilSize(SizeState.SHAPE_KNOWN_WIDTH_UNKNOWN,
                                       shape=Fraction("0.24")), confirmed=True), Why.SIZE_UNKNOWN),
])
def test_no_grams_without_a_confirmed_utensil_of_known_size(link, reason):
    assert why(cooked("दो कटोरी चावल डालो", link)) is reason


@pytest.mark.parametrize("source", ["typical", "average_katori", "icmr", ""])
def test_a_typical_size_is_refused(source):
    with pytest.raises(ValueError, match="a size cannot come from"):
        UtensilLink("katori", about(100, 180, source), confirmed=True)


def test_a_cup_gets_grams_only_from_her_own_cup():
    """D8: a standard cup is a typical value."""
    assert why(cooked("एक कप चावल डालो", None)) is Why.UTENSIL
    cup = UtensilLink("cup", about(190, 210), confirmed=True)
    assert isinstance(cooked("एक कप चावल डालो", cup), GramRange)


def test_prepared_ingredients_get_grams_once_she_confirms():
    parts = labelled_recipe("कुकर गरम करो", "दो चम्मच पिसी चीनी डालो")
    assert why(grams(parts, "P1S2", SPOON)) is Why.PREPARED
    confirmed = grams(parts, "P1S2", SPOON, plain_weight_confirmed=frozenset({"P1S2"}))
    assert isinstance(confirmed, GramRange)


def test_a_correction_keeps_the_prep_word_of_the_line_it_corrects():
    parts = labelled_recipe("कुकर गरम करो", "दो चम्मच पिसी चीनी डालो", "सॉरी तीन चम्मच")
    assert why(grams(parts, "P1S3", SPOON)) is Why.PREPARED


def test_rice_soaked_earlier_is_not_dry_rice_but_washed_rice_is():
    soaked = labelled_recipe("चावल रातभर भिगोए थे", "कुकर में दो कटोरी चावल डालो")
    assert why(grams(soaked, "P1S2", KATORI)) is Why.PREPARED
    washed = labelled_recipe("चावल धो लो", "कुकर में दो कटोरी चावल डालो")
    assert isinstance(grams(washed, "P1S2", KATORI), GramRange)


# Pans: only Kitchen.confirmed_pan

def test_an_assumed_pan_never_gets_grams():
    parts = labelled_recipe("कढ़ाई गरम करो", "कुकर गरम करो", "दो कटोरी चावल डालो")
    kitchen = work_out(RecipeView(parts)).kitchen
    assert kitchen.pan_of("P1S3") and kitchen.confirmed_pan("P1S3") is None
    assert why(grams(parts, "P1S3", KATORI)) is Why.NO_CONFIRMED_PAN


@pytest.mark.parametrize("sentences", [
    ("सामग्री", "दो कटोरी चावल"),  # an intro list
    ("कुकर गरम करो", "दो कटोरी आटा लो"),  # taken, not added
    ("कुकर गरम करो", "बाद में दो कटोरी पानी डालेंगे"),  # a promise
])
def test_a_line_that_puts_nothing_in_a_pan_gets_no_grams(sentences):
    """D3: soaking, dough and lists are in no pan."""
    assert why(grams(labelled_recipe(*sentences), "P1S2", KATORI)) is Why.NOT_PUT_IN


# Corrections, recaps and open questions

def test_only_the_corrected_amount_gets_grams():
    parts = labelled_recipe("कुकर में दाल डालो", "दो चम्मच नमक डालो", "सॉरी डेढ़ चम्मच")
    assert why(grams(parts, "P1S2", SPOON)) is Why.REPLACED
    assert grams(parts, "P1S3", SPOON).shown == (5, 25)


def test_a_chain_of_corrections_uses_the_last_one():
    parts = labelled_recipe("कुकर में दाल डालो", "दो चम्मच नमक डालो", "सॉरी डेढ़ चम्मच",
                            "सॉरी एक चम्मच")
    assert [why(grams(parts, s, SPOON)) for s in ("P1S2", "P1S3")] == [Why.REPLACED] * 2
    assert isinstance(grams(parts, "P1S4", SPOON), GramRange)


def test_a_correction_nobody_understood_makes_the_amount_doubtful():
    parts = labelled_recipe("कुकर में दाल डालो", "दो चम्मच नमक डालो", "सॉरी शायद ज़्यादा हो गया")
    assert "P1S3" not in RecipeView(parts).trusted
    assert why(grams(parts, "P1S2", SPOON)) is Why.CORRECTION_OPEN


def test_the_pulao_gets_grams_only_for_the_ghee():
    """Her real recording: hing is a pinch, 35 katori misheard, rice soaked, salt corrected
    with an unsure word, chillies counted."""
    parts = parts_from("labels_part01", raw_labels("labels_part01"))
    worked = engine(parts)
    links = {"katori": KATORI, "spoon": SPOON}
    results = {line.segment_id: worked.for_line(line, links.get(line.amount.unit))
               for line in correct_lines(parts) if line.amount}
    assert isinstance(results.pop("P1S4"), GramRange)
    assert {segment_id: why(result) for segment_id, result in results.items()} == {
        "P1S11": Why.PINCH_OR_HANDFUL, "P1S12": Why.PREPARED, "P1S13": Why.AMOUNT_UNCLEAR,
        "P1S14": Why.REPLACED, "P1S15": Why.QUESTION_OPEN, "P1S16": Why.COUNTED,
    }


# Sensitive lines

SWEET = ("बर्तन में दूध डालो", "चीनी डालो", "एक चम्मच नमक डालो")


def test_a_sensitive_line_gets_grams_only_after_her_answer():
    parts = labelled_recipe(*SWEET)
    assert why(grams(parts, "P1S3", SPOON)) is Why.QUESTION_OPEN  # also when she skips it
    answered = grams(parts, "P1S3", SPOON, sensitive_answers={"नमक": "haan, itna hi"})
    assert isinstance(answered, GramRange)


@pytest.mark.parametrize("answer", ["skip", "nahi, badlo", ""])
def test_a_skip_or_a_no_confirms_nothing(answer):
    parts = labelled_recipe(*SWEET)
    settings = CheckSettings(sensitive_answers={"नमक": answer})
    (question,) = [q for q in check_recipe(parts, settings=settings).questions
                   if q.rule != "fill_not_said"]
    assert (question.rule, question.blocking) == ("sensitive_amount", True)
    result = grams(parts, "P1S3", SPOON, sensitive_answers={"नमक": answer})
    assert why(result) is Why.QUESTION_OPEN


def test_a_saved_answer_saves_the_question_but_never_allows_grams():
    saved = SavedAnswer("नमक", "sweet", "एक चम्मच", "haan, itna hi")
    parts = labelled_recipe(*SWEET)
    report = check_recipe(parts, settings=CheckSettings(saved_sensitive=(saved,)))
    assert {q.rule for q in report.questions} <= {"fill_not_said"}
    assert why(grams(parts, "P1S3", SPOON, saved_sensitive=(saved,))) is Why.SENSITIVE


def test_a_confirmed_pinch_still_has_no_grams():
    parts = labelled_recipe("कुकर में दाल डालो", "एक चुटकी हींग डालो")
    result = grams(parts, "P1S2", SPOON, sensitive_answers={"हींग": "poori chutki"})
    assert why(result) is Why.PINCH_OR_HANDFUL


# Her own words for a size (D4, D5)

def test_her_size_is_saved_and_holds_for_that_food_only():
    parts = labelled_recipe("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो",
                            "दो कटोरी दाल डालो")
    (said,) = said_sizes(RecipeView(parts))
    assert said.size.state is SizeState.SAID_BY_COOK
    assert size_text(said.size) == "about 140 to 260 gram, said by her"
    assert grams(parts, "P1S2").shown == (140, 1040)
    assert why(grams(parts, "P1S3")) is Why.UTENSIL
    assert "size_said" in {note.rule for note in check_recipe(parts).notes}


def test_a_size_with_no_food_is_saved_and_asked_about():
    parts = labelled_recipe("एक कटोरी मतलब 200 ग्राम", "कुकर में दो कटोरी चावल डालो")
    (said,) = said_sizes(RecipeView(parts))
    assert said.needs_food
    asked = [(q.rule, q.blocking) for q in check_recipe(parts).questions]
    assert asked == [("size_needs_a_food", False), ("fill_not_said", False)]
    assert why(grams(parts, "P1S2")) is Why.UTENSIL


def test_her_size_in_ml_works_for_every_food():
    parts = labelled_recipe("एक कटोरी मतलब 150 एमएल", "कुकर में दो कटोरी चावल डालो",
                            "दो कटोरी पानी डालो")
    assert isinstance(grams(parts, "P1S2"), GramRange)
    assert grams(parts, "P1S3").shown == (200, 400)


def test_her_size_is_for_one_katori():
    other = labelled_recipe("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो छोटी कटोरी चावल डालो")
    assert why(grams(other, "P1S2")) is Why.UTENSIL


def test_her_size_does_not_cover_another_fill():
    parts = labelled_recipe("एक कटोरी चावल मतलब 200 ग्राम", "कुकर में दो कटोरी भर के चावल डालो")
    assert why(grams(parts, "P1S2")) is Why.OTHER_FILL


@pytest.mark.parametrize("sentence", [
    "लगभग एक कटोरी चावल मतलब 200 ग्राम", "एक कटोरी मतलब थोड़ा", "दो चम्मच मतलब एक कटोरी",
    "एक कटोरी चावल मतलब 200 ग्राम नहीं",
])
def test_unsure_statements_are_not_saved_as_a_size(sentence):
    assert said_sizes(RecipeView(labelled_recipe(sentence))) == []


# The tables

@pytest.mark.parametrize("food", FOODS, ids=lambda food: food.key)
def test_every_weight_is_a_range_with_its_source(food):
    assert 0 < food.low < food.high
    assert food.source and BANDS[food.kind] > 0


def test_the_fill_factors_are_ranges():
    """Level is the utensil's own volume: the reference, not an estimate."""
    assert LEVEL == (1, 1)
    for low, high in (HALF, *HEAPED.values()):
        assert low < high
    for unit, heaped, unknown in (("katori", ("1.2", "2"), ("1", "2")),
                                  ("katora", ("1.2", "2"), ("1", "2")),
                                  ("glass", ("1", "1.2"), ("1", "1.2")),
                                  ("spoon", ("1.5", "2"), ("1", "2"))):
        assert fill_range(unit, Fill.HEAPED, liquid=False) == tuple(map(Fraction, heaped))
        assert fill_range(unit, Fill.UNKNOWN, liquid=False) == tuple(map(Fraction, unknown))
    assert fill_range("spoon", Fill.UNKNOWN, liquid=False) == (1, 2)
    assert fill_range("katori", Fill.UNKNOWN, liquid=True) == LEVEL


@pytest.mark.parametrize("words, key", [
    ("चावल", "rice"), ("चावल का आटा", "rice_flour"), ("आटा", "wheat_flour"),
    ("सरसों का तेल", "oil"), ("नींबू का रस", "lemon_juice"), ("नींबू", None), ("बासमती चावल", None),
    ("लाल मिर्च", None), ("काली मिर्च", None), ("मोटा नमक", None), ("शक्कर", None),
    ("गरम मसाला", None), ("धनिया पाउडर", None), ("प्याज", None),
])
def test_foods_match_by_their_exact_name(words, key):
    food = food_named(frozenset(match_key(word) for word in words.split()))
    assert (food.key if food else None) == key


def test_the_shown_grams_are_never_one_number():
    """Rounding goes outward, so even a very narrow range keeps two ends."""
    for sevenths in range(1, 4000):
        low, high = GramRange(Fraction(sevenths, 7), Fraction(sevenths + 1, 7), "test").shown
        assert low < high


STATED_200_ML = UtensilLink("katori", UtensilSize.said(Fraction(200), "ml"), confirmed=True)


@pytest.mark.parametrize("sentence, number, fill, food, shown", [
    ("दो समतल कटोरी चावल डालो", 2, ("1", "1"), "चावल", (200, 470)),
    ("दो कटोरी चावल डालो", 2, ("1", "2"), "चावल", (200, 930)),
    ("पौने दो कटोरी चावल डालो", "1.75", ("1", "2"), "चावल", (180, 810)),
    ("डेढ़ कटोरी आटा डालो", "1.5", ("1", "2"), "आटा", (90, 460)),
    ("एक कटोरी पानी डालो", 1, ("1", "1"), "पानी", (130, 270)),
])
def test_ranges_multiply_the_worst_cases(sentence, number, fill, food, shown):
    """number x size (140 to 260 ml) x fill x weight per ml, for a katori she called 200 ml."""
    result = cooked(sentence, STATED_200_ML)
    weight = food_named(frozenset({match_key(food)}))
    assert result.low == Fraction(number) * 140 * Fraction(fill[0]) * weight.low
    assert result.high == Fraction(number) * 260 * Fraction(fill[1]) * weight.high
    assert result.shown == shown
    assert not fits_the_card(result)  # 30 percent on her size alone is too wide


def test_grams_she_gave_for_one_katori_take_in_both_fills():
    """200 gram is 140 to 260. Level then and now: no more. No fill word: either may be
    level or heaped."""
    rice = frozenset({match_key("चावल")})
    said = UtensilSize.said(Fraction(200), "gram")
    level = UtensilLink("katori", said, True, rice, Fill.LEVEL)
    unknown = UtensilLink("katori", said, True, rice)
    assert cooked("दो समतल कटोरी चावल डालो", level).shown == (280, 520)
    result = cooked("दो कटोरी चावल डालो", unknown)
    assert (result.low, result.high) == (280 / Fraction(2), 520 * 2)


@pytest.mark.parametrize("low, high, shown, text", [
    ("41", "49.5", (40, 50), "about 40 to 50 g"),  # 5 g below 50 g
    ("46", "51", (45, 60), "about 45 to 60 g"),
    ("50", "101", (50, 110), "about 50 to 110 g"),
    ("3", "6", (0, 10), "up to 10 g"),
])
def test_rounding_goes_outward(low, high, shown, text):
    result = GramRange(Fraction(low), Fraction(high), "test")
    assert (result.shown, result.text) == (shown, text)


def test_grams_cannot_be_exact():
    with pytest.raises(ValueError, match="approximate range"):
        GramRange(Fraction(100), Fraction(100), "test")
