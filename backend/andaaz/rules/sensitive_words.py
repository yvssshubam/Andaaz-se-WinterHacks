"""Fixed tables for sensitive amounts and dish context (S08, approved 2026-12-18).

Measuring doc, "Sensitive amounts". Code reads her words with these tables, never AI
judgement. They decide how careful to be, never how much. Each entry is a phrase: an
ingredient matches when its name has every word of the phrase.

NATIVE CHECK NEEDED: see PROJECT_CONTEXT.md, open issues.
"""

from andaaz.rules import labeller_words as words
from andaaz.rules.kitchen_words import CHILLI, TADKA_WORDS
from andaaz.text import match_key


def phrases(text: str) -> tuple[frozenset[str], ...]:
    """ "baking soda, eno" as sets of comparable words, one per phrase."""
    return tuple(frozenset(match_key(word) for word in phrase.split())
                 for phrase in text.split(","))


# Always sensitive. Fruit salt is eno, so this table is read before SALT.
ALWAYS = {
    "chemistry": phrases(
        "बेकिंग सोडा, मीठा सोडा, मीठे सोडे, खाने सोडा, सोडा, बेकिंग पाउडर, यीस्ट, ख़मीर, ईनो, "
        "फ्रूट सॉल्ट, baking soda, meetha soda, khane soda, soda, baking powder, yeast, khameer, "
        "khamir, eno, fruit salt"
    ),
    "tiny_amount": phrases(
        "हींग, हिंग, केसर, नींबू सत, निम्बू सत, टाटरी, साइट्रिक एसिड, सिट्रिक एसिड, hing, heeng, "
        "kesar, saffron, nimbu sat, neembu sat, tatri, citric acid"
    ),
}
# "Soda water", "club soda": a drink, not a raising agent
SODA = frozenset(map(match_key, ("सोडा", "soda")))
SODA_DRINKS = frozenset(map(match_key, ("वाटर", "वॉटर", "पानी", "क्लब", "water", "paani", "club")))

# Sensitive in a sweet dish or a drink
SALT = phrases("नमक, सेंधा, namak, salt, sendha")
# Sensitive in a small dish. Shimla and kali mirch are taken out by without_pepper().
CHILLI_PHRASES = tuple(frozenset({key}) for key in CHILLI)
SMALL_DISH_LIMIT = 2  # people or cups, in her words

# Dish context, from the ingredients she named
SWEET = phrases(
    "चीनी, शक्कर, मिश्री, बूरा, गुड़, शहद, चॉकलेट, कोको, कंडेंस्ड मिल्क, मिल्कमेड, "
    "cheeni, sugar, shakkar, mishri, boora, gud, gur, jaggery, shahad, honey, chocolate, cocoa, "
    "condensed milk, milkmaid"
)
SAVOURY = phrases(
    "प्याज, लहसुन, मसाला, मसाले, हल्दी, जीरा, राई, हींग, हिंग, कढ़ी पत्ता, करी पत्ता, "
    "pyaaz, pyaz, onion, lehsun, lahsun, garlic, masala, masale, haldi, turmeric, jeera, zeera, "
    "cumin, rai, hing, heeng, kadhi patta, kadi patta, curry patta, curry leaves"
) + CHILLI_PHRASES
TADKA = TADKA_WORDS  # "tadka lagao" is an action, so every labelled line is read for it
MASALA = frozenset(map(match_key, ("मसाला", "मसाले", "masala", "masale")))
# "Chai masala", "doodh masala": sweet spice mixes, not a savoury dish
SWEET_MASALA = frozenset(map(match_key, ("चाय", "दूध", "chai", "doodh")))

# Drinks, read only from the dish name in "aaj hum ... banayenge"
DRINKS = phrases(
    "चाय, कॉफी, कॉफ़ी, हॉट चॉकलेट, लस्सी, छाछ, शरबत, नींबू पानी, शेक, मिल्कशेक, ठंडाई, "
    "chai, tea, coffee, hot chocolate, lassi, chaas, chhaas, sharbat, nimbu paani, neembu paani, "
    "shake, milkshake, thandai"
)
DRINK_WORDS = frozenset(word for phrase in DRINKS if len(phrase) == 1 for word in phrase)
WITH = frozenset(map(match_key, ("के", "साथ", "ke", "saath")))  # "chai ke saath pakode"
TODAY, MAKE_STEMS = words.TODAY, words.MAKE_STEMS


def has_phrase(name: frozenset[str], table: tuple[frozenset[str], ...]) -> bool:
    return any(phrase <= name for phrase in table)
