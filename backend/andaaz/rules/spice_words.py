"""Spices and salt, for one rule: a large number of spoons was probably misheard.

User, 2026-12-19 (live run 1): "सवा चम्मच जीरा" was written down as "12 चम्मच जीरा". More than
this many spoons of a spice or of salt is asked about. Never for oil or ghee. The limit only
raises a question: it fills nothing in, and no value is ever made from it.

An ingredient matches when its name has every word of an entry. NATIVE CHECK NEEDED.
"""

from andaaz.rules import labeller_words as words
from andaaz.text import match_key

MOST_SPOONS_OF_SPICE = 4


def _entries(text: str) -> tuple[frozenset[str], ...]:
    return tuple(frozenset(match_key(word) for word in entry.split())
                 for entry in text.split(","))


SPICES_AND_SALT = _entries(
    "नमक, सेंधा, जीरा, हल्दी, मिर्च, मिर्ची, हींग, हिंग, राई, सरसों, मसाला, मसाले, धनिया पाउडर, "
    "धनिया पावडर, साबुत धनिया, अजवाइन, मेथी दाना, सौंफ, कलौंजी, इलायची, लौंग, दालचीनी, जायफल, "
    "जावित्री, अमचूर, कसूरी मेथी, केसर, "
    "namak, salt, sendha, jeera, zeera, cumin, haldi, turmeric, mirch, mirchi, chilli, chili, hing, "
    "heeng, rai, sarson, masala, masale, dhaniya powder, sabut dhaniya, ajwain, methi dana, saunf, "
    "kalonji, elaichi, laung, dalchini, jaiphal, javitri, amchur, kasuri methi, kesar"
)
# "Sarson ka tel", "jeera rice", "namak ka paani", "shimla mirch": not a spice or salt
NOT_A_SPICE = words.OIL | frozenset(map(match_key, (
    "पानी", "paani", "water", "शिमला", "shimla", "चावल", "chawal", "राइस", "rice", "पेस्ट", "paste",
)))


def is_spice_or_salt(name: frozenset[str]) -> bool:
    return not name & NOT_A_SPICE and any(entry <= name for entry in SPICES_AND_SALT)
