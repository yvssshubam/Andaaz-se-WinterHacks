"""Spelling-tolerant keys for comparing words.

Transcribe and cooks spell the same word in several ways (with or without the
nukta, short or long vowel signs, Hindi or Latin letters). A key is only ever
used to compare words. Her own words are stored and shown exactly as they came.
"""

import re
import unicodedata

NUKTA = "\u093c"
CHANDRABINDU = "\u0901"
ANUSVARA = "\u0902"
VISARGA = "\u0903"
VIRAMA = "\u094d"
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"))

# Long and short i and u are swapped freely in casual spelling (bhuno).
# The o and au signs are left alone: "so" and "sau" (100) must stay apart.
LONG_TO_SHORT_VOWELS = str.maketrans({"ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ"})
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# A nasal consonant before its own consonant group is the same sound as the
# dot above (pandrah, ghanta).
NASAL_BEFORE_OWN_GROUP = re.compile(
    f"(?:ङ{VIRAMA}(?=[क-घ])|ञ{VIRAMA}(?=[च-झ])|ण{VIRAMA}(?=[ट-ढ])"
    f"|न{VIRAMA}(?=[त-ध])|म{VIRAMA}(?=[प-भ]))"
)
EDGE_PUNCTUATION = " \t\r\n.,;:!?\"'()[]{}।॥\u2026\u2018\u2019\u201c\u201d-\u2013\u2014" + VISARGA


def match_key(word: str) -> str:
    """The form of a word used for matching. Never shown, never stored as her words."""
    key = unicodedata.normalize("NFD", word).replace(NUKTA, "")
    key = unicodedata.normalize("NFC", key).translate(ZERO_WIDTH).lower()
    key = key.replace(CHANDRABINDU, ANUSVARA)
    key = NASAL_BEFORE_OWN_GROUP.sub(ANUSVARA, key)
    key = key.translate(LONG_TO_SHORT_VOWELS).translate(DEVANAGARI_DIGITS)
    key = key.replace("aa", "a").replace("ee", "i").replace("oo", "u")
    return key.strip(EDGE_PUNCTUATION)


def same_word(first: str, second: str) -> bool:
    return match_key(first) == match_key(second)
