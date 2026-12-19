"""Words around a utensil size ("meri katori matlab 200 gram hoti hai").

List approved by the user on 2026-12-19. Entries marked (+) are Latin spellings of an
approved word or close forms added by Claude. Every entry needs a native Hindi check.
Only whole words match: "मानक" (standard) is not "मान" (suppose).
"""

from andaaz.rules import number_words as numbers
from andaaz.text import EDGE_PUNCTUATION, match_key


def _keys(words: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in words.split())


MEANS = _keys("मतलब यानी यानि matlab yaani yani")

# No effect on the size
MINE = _keys("मेरी मेरा मेरे हमारी हमारा हमारे meri mera mere hamari hamara hamare")
USUALLY = _keys("होता होती होते hota hoti hote")
IGNORED = MINE | USUALLY
# "Meri katori mein 200 gram chawal aata hai": what it holds (+)
HOLDS = _keys("आता आती आते aata aati aate")  # read only inside a size line
ONE = _keys("एक ek 1")
# A standard katori is not hers. Its size is a typical value and is never saved or mapped.
# (मानक is the user's word, the others are (+))
NOT_HERS = _keys("मानक स्टैंडर्ड स्टैण्डर्ड maanak standard")

# She is guessing or supposing, so this is not her size
SUPPOSING = _keys(
    "समझ समझो समझिए मान मानो मानना होगा होगी होंगे लगभग करीब शायद तकरीबन तक़रीबन आसपास "
    "samajh samjho maano lagbhag kareeb karib hoga hogi shayad takreeban ish "
    "समझिये मानिए samjhiye maaniye maanna honge aaspaas "  # (+)
)
# "Maan lo", compared as written: its key is also the key of "man" (मन, mind), which the
# user ruled out
SUPPOSING_AS_WRITTEN = frozenset({"maan"})


def is_supposing(word: str) -> bool:
    return match_key(word) in SUPPOSING or \
        word.lower().strip(EDGE_PUNCTUATION) in SUPPOSING_AS_WRITTEN


def says_not_sure(said: list[str]) -> bool:
    """ "Lagbhag", "maan lo", "hogi", or "thoda kam", "se zyada"."""
    return any(is_supposing(word) or match_key(word) in numbers.MORE_OR_LESS for word in said)
