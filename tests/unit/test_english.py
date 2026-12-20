"""The English tables and the code-made English of a step (S12d gate 1)."""

from fractions import Fraction

import pytest
from andaaz.contracts import AmountReading, Fill, PackSize, ReadingStatus, UnitKind
from andaaz.draft import build_draft
from andaaz.english import (
    NAME_NOT_TRANSLATED,
    english_amount,
    english_ingredient,
    fallback_step,
    format_number,
    format_range,
    step_facts,
)
from andaaz.english_details import condition_in
from andaaz.rules import english_words as table
from andaaz.rules import number_words as numbers
from andaaz.rules import sensitive_words, spice_words
from andaaz.rules.weight_per_ml import FOODS
from andaaz.saved_parts import SavedRecipe
from checker_helpers import labelled_recipe


@pytest.mark.parametrize("value,text", [
    (Fraction(7, 4), "1 3/4"), (Fraction(1, 2), "1/2"), (Fraction(2), "2"), (Fraction(5, 2), "2 1/2"),
    (Fraction(1, 4), "1/4"), (Fraction(0), "0"),
])
def test_format_number(value, text):
    assert format_number(value) == text


def test_a_range_is_written_as_a_range():
    assert format_range(Fraction(2), Fraction(3)) == "2 to 3"
    assert format_range(Fraction(2), Fraction(2)) == "2"


def _amount(low, high=None, unit="katori", **more):
    return AmountReading(ReadingStatus.PARSED, (1,), Fraction(low), Fraction(high if high is not None else low),
                         unit, UnitKind.VESSEL, **more)


def test_amounts_keep_her_unit_and_never_become_grams():
    assert english_amount(_amount("7/4")).text == "1 3/4 katori"
    assert english_amount(_amount(2, unit="spoon")).text == "2 spoons"
    assert english_amount(_amount(1, unit="spoon")).text == "1 spoon"
    assert english_amount(_amount("1/2", unit="glass")).text == "1/2 glass"
    assert english_amount(_amount("1/2", 1, unit="glass")).text == "1/2 to 1 glasses"
    assert english_amount(_amount(1, 2, unit="glass")).text == "1 to 2 glasses"
    assert english_amount(_amount(1, unit="spoon", fill=Fill.HEAPED)).text == "1 heaped spoon"


def test_an_unclear_amount_has_no_number():
    unclear = AmountReading(ReadingStatus.UNPARSED, (1,), reason="misheard")
    assert english_amount(unclear) is None
    assert english_amount(None) is None


def test_every_food_of_the_weight_table_has_an_english_name():
    missing = [" ".join(sorted(name)) for food in FOODS for name in food.names
               if table.english_for(" ".join(name)) is None]
    assert missing == []


def test_every_spice_and_sensitive_word_has_an_english_name():
    entries = [*spice_words.SPICES_AND_SALT, *sensitive_words.ALWAYS["chemistry"],
               *sensitive_words.ALWAYS["tiny_amount"], *sensitive_words.SALT]
    missing = [" ".join(sorted(entry)) for entry in entries if table.english_for(" ".join(entry)) is None]
    assert missing == []


def test_every_unit_she_can_say_has_an_english_form():
    assert set(numbers.UNIT_KINDS) <= set(table.UNITS)


def test_no_glue_word_is_a_food_a_verb_a_unit_or_a_number():
    foods = {word for name in table.INGREDIENTS for word in name.split()}
    units = {form for forms in table.UNITS.values() for form in forms}
    verbs = {form for forms, _ in table.VERBS.values() for form in forms}
    facts = foods | units | verbs | set(table.NUMBER_WORDS_ENGLISH) | table.ENGLISH_NEGATIONS \
        | table.ENGLISH_CONDITIONS | {"little", "some", "more", "slowly", "may", "or"}
    assert table.GLUE_WORDS & facts == set()


def test_a_word_that_is_a_noun_is_not_a_verb():
    assert table.verb_names("dalchini") == set()
    assert table.verb_names("pista") == set()
    assert table.verb_names("daalo") == {"add"}


def test_her_dictionary_is_read_first():
    assert english_ingredient("kasuri", {"kasuri": "dried fenugreek leaves"}) == ("dried fenugreek leaves", True)
    assert english_ingredient("kasuri", {"kasuri": "kasuri methi"}) == ("dried fenugreek leaves", True)
    assert english_ingredient("jeera", {"jeera": "caraway"}) == ("caraway", True)


def test_a_name_not_in_the_table_is_her_word():
    assert english_ingredient("shatavari") == ("shatavari", False)
    assert table.english_for("xyz") is None
    assert NAME_NOT_TRANSLATED == "Name not translated"


@pytest.mark.parametrize("name", ["nimbu ka achaar", "tamatar ketchup", "pyaaz ka paratha", ""])
def test_a_name_that_only_contains_a_food_is_not_that_food(name):
    assert table.english_for(name) is None


def test_a_name_never_says_more_than_she_did():
    assert table.english_for("lal mirch") == "red chilli"  # not powder
    assert table.english_for("dhaniya") == "coriander"  # not fresh, not powder


def test_a_typed_meaning_in_her_script_is_not_called_english():
    assert english_ingredient("kasuri", {"kasuri": "कसूरी पत्ते"}) == ("kasuri", False)


def test_a_packet_with_its_weight_stays_in_her_words():
    packet = AmountReading(ReadingStatus.PARSED, (1,), Fraction(2), Fraction(2), "packet", UnitKind.PACKET,
                           pack_size=PackSize(Fraction(200), "gram"))
    assert english_amount(packet) is None


def _facts(*sentences):
    draft = build_draft(SavedRecipe(parts=labelled_recipe(*sentences)))
    return step_facts(draft.view, draft.lines, draft.plan.steps[0])


def test_a_misheard_amount_shows_her_words_and_no_number():
    facts = _facts("12 chammach jeera daalo")
    assert facts.amounts == () and facts.quotes == ("12 chammach",)
    assert fallback_step(facts).startswith('cumin (she said: "12 chammach").')


def test_counted_things_are_several():
    assert fallback_step(_facts("do kate tamatar daalo")).startswith("2 chopped tomatoes. ")


def test_a_condition_said_before_a_pause_stays_with_the_step():
    facts = _facts("agar dal bahut gaadhi lage", "to aadha glass paani daalo")
    assert facts.only_if == ("agar dal bahut gaadhi lage",)
    assert 'Only if she said: "agar dal bahut gaadhi lage".' in fallback_step(facts)


@pytest.mark.parametrize("hers,english", [
    ("अगर दाल ज़्यादा गाढ़ी लगे", "if the dal looks too thick"),
    ("agar raita bahut gaadha lage", "if the raita looks too thick"),
    ("थोड़ा कम लगता है", "if it seems a little low"),
    ("अगर दही ज्यादा खट्टा हो", "if the yogurt is too sour"),
    ("agar chane kachche hain", "if the chickpeas are raw"),
    # A word the tables cannot place: never half a condition
    ("agar dal gaadhi na ho", None), ("agar dal bahut zyada hi gaadhi lage", None),
    ("agar kal ki dal bachi ho", None), ("agar lage", None), ("agar dal thodi zyada gaadhi lage", None),
])
def test_a_condition_is_translated_whole_or_not_at_all(hers, english):
    assert condition_in(hers.split()) == english


def test_a_condition_the_tables_cannot_say_keeps_the_step_in_her_words():
    facts = _facts("agar mehmaan aa rahe ho", "to aadha glass paani daalo")
    assert facts.condition is None and facts.only_her_words == "condition_not_in_table"
    assert not facts.can_be_reworded and "agar mehmaan aa rahe ho" in fallback_step(facts)


def test_a_condition_on_one_of_two_ingredients_is_never_spread_to_both():
    facts = _facts("namak daalo", "agar dal bahut gaadhi lage", "to aadha glass paani daalo")
    assert facts.only_her_words == "condition_not_in_table" or "water" not in facts.ingredients


def test_a_qualifier_the_table_cannot_place_keeps_the_step_in_her_words():
    assert _facts("tez pyaaz bhoon lo").only_her_words == "qualifier"
    assert _facts("thoda thoda paani daalo").only_her_words == "qualifier"


def test_the_fallback_says_the_condition_in_english_beside_her_words():
    text = fallback_step(_facts("agar dal bahut gaadhi lage", "to aadha glass paani daalo"))
    assert text.startswith("If the dal looks too thick: 1/2 glass water.")


def test_names_that_say_how_big():
    assert english_ingredient("नींबू जितनी इमली") == ("lemon-sized tamarind", True)
    assert english_ingredient("chhote aloo") == ("small potato", True)
    assert english_ingredient("कश्मीरी लाल मिर्च पाउडर") == ("Kashmiri red chilli powder", True)
    assert english_ingredient("nimbu jitni shatavari") == ("nimbu jitni shatavari", False)


def test_the_fallback_has_english_ingredients_and_her_sentence():
    draft = build_draft(SavedRecipe(parts=labelled_recipe("paune do katori chawal daalo",
                                                          "shatavari ek chutki daalo")))
    facts = step_facts(draft.view, draft.lines, draft.plan.steps[0])
    text = fallback_step(facts)
    assert text.startswith('1 3/4 katori rice; 1 pinch "shatavari" (Name not translated). ')
    assert 'She said: "paune do katori chawal daalo / shatavari ek chutki daalo"' in text


def test_the_fallback_of_a_step_with_no_ingredient_is_her_sentence():
    draft = build_draft(SavedRecipe(parts=labelled_recipe("jab tak pyaaz sunehra na ho bhoon lo")))
    facts = step_facts(draft.view, draft.lines, draft.plan.steps[0])
    assert fallback_step(facts) == 'She said: "jab tak pyaaz sunehra na ho bhoon lo"'


def test_the_same_facts_give_the_same_hash_and_new_facts_a_new_one():
    def facts_of(*sentences):
        draft = build_draft(SavedRecipe(parts=labelled_recipe(*sentences)))
        return step_facts(draft.view, draft.lines, draft.plan.steps[0])
    first = facts_of("paune do katori chawal daalo")
    assert first.facts_hash == facts_of("paune do katori chawal daalo").facts_hash
    assert first.facts_hash != facts_of("do katori chawal daalo").facts_hash
