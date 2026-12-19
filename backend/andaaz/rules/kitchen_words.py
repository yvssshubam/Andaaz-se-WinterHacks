"""Fixed word tables for pans, roles, done moments and question blocking (S07).

Code reads her words with these tables; no AI judgement. Entries marked (V) need a
native Hindi check, like the other tables.
"""

from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.text import match_key


def _keys(text: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in text.split())


# Risky lines: a question about one of these blocks publishing (the user's rule in
# S07: hing, salt, chilli). S08 adds sensitive amounts and two-meaning words.
RISKY_INGREDIENTS = _keys(
    "हींग हिंग नमक मिर्च मिर्ची hing heeng namak salt mirch mirchi chilli chili"
)
# "Shimla mirch" (capsicum) and "kali mirch" (pepper) are not chilli: said right before
# mirch, these words mean something else (the user's fix, S08).
CHILLI = _keys("मिर्च मिर्ची mirch mirchi chilli chili")
NOT_CHILLI_BEFORE = _keys("शिमला काली shimla kali")

# Roles from her words: "tadke ke liye", "garnish ke liye", "upar daalne ke liye"
FOR = numbers.KA | _keys("लिए liye")  # "ke liye"
TADKA_WORDS = _keys("तड़का तड़के तड़की छौंक बघार tadka tadke tarka chhaunk chhonk baghaar")
GARNISH_WORDS = _keys("गार्निश गार्निशिंग सजाने सजावट garnish garnishing sajane sajavat")
UPAR = _keys("ऊपर upar oopar")  # "upar se": on top
SIDE_WORDS = _keys("साथ saath")  # "saath mein serve karo"
SERVE_WORDS = _keys("सर्व serve") | words.SERVE_STEMS
FATS = words.OIL  # a pan that starts with oil or ghee and is poured in is a tadka
# A pan is cooking once it is heated: "garam karo" (cook verbs come from labeller_words)
HEAT_WORDS = _keys("गरम गर्म garam garm")

# Done-moment visits (measuring doc, "Finding the done moment" and "Edge cases").
# (V) Not yet: "lagbhag", "thoda aur", "abhi nahi", "nahi hua". These win over "ho gaya".
LAGBHAG = _keys("लगभग करीब lagbhag kareeb")
THODA = numbers.A_LITTLE | _keys("थोड़ा थोड़ी थोड़े thoda thodi thode")
AUR = numbers.AND
HUA = numbers.HUI
NOT_WORDS = words.NEGATION
# (V) Done: "ho gaya", "aa gayi", "chhod diya", "ban gaya", "taiyaar hai"
DONE_STEMS = _keys("हो आ छोड़ छोड बन ho a chhod chod ban")
PAST_AUX = words.PAST_AUX
READY = words.READY
# (V) A check with no verdict: "dekhte hain", "dekho"
CHECK_STEMS = _keys("देख dekh")
# "Jeera bhi tha, skip ho gaya": forgot, not done
NOT_A_VISIT = words.FORGOT | _keys("स्किप skip रह reh rah")
