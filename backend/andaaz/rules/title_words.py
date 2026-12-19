"""Fixed word tables for reading the dish name ("aaj hum matar pulao banayenge").

Approved shapes and people words: user, 2026-12-19. A word missing here can only leave an
extra word in the pre-filled guess or the title; it never adds a word she did not say.

NATIVE CHECK NEEDED: see PROJECT_CONTEXT.md, open issues.
"""

from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.text import match_key


def _keys(text: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in text.split())


RECIPE = _keys("रेसिपी रेसिपि डिश recipe dish")
SAATH = _keys("साथ saath")
# "Banana sikhaungi", "banana seekhenge", "dikhaungi", "bataungi"
SHOW_STEMS = _keys("सिखा सीख दिखा बता sikha seekh dikha bata")
MAKE_ENDINGS = words.ENDINGS | _keys("ऊंगी ऊंगा उंगी उंगा ungi unga oongi oonga") | {""}
# Around the dish name, never in it
FRAME = (
    words.TODAY | words.GREETINGS | words.COPULA | words.HEDGES | words.RECAP_SUBJECTS
    | numbers.OPENERS
    | _keys("हम मैं आप आपको आपके तुमको सबको हमारी हमारे घर कैसे फ्रेंड्स "
            "hum main aap aapko aapke tumko sabko hamari hamare ghar kaise "
            # "Kaun si recipe banayenge": a question, not a name
            "कौन कौनसी कौनसा कैसी kaun kaunsi kaunsa kaisi")
)
# Says nothing about which dish: "kuchh achha", "lunch". Dropped at either end of a name,
# and never a title on its own
NOT_A_NAME = _keys(
    "कुछ सा सी एक ये यह वो वह इसे उसे ऐसा ऐसी बहुत जल्दी फटाफट आसान सिंपल अच्छा अच्छी अच्छे बढ़िया मज़ेदार टेस्टी "
    "स्वादिष्ट एकदम सिर्फ बस वही खाना खाने लंच डिनर नाश्ता नाश्ते ब्रेकफास्ट स्नैक स्नैक्स चीज़ अपना अपनी अपने "
    "kuch kuchh sa si ek ye yeh vo woh ise use aisa aisi bahut jaldi phataphat aasaan simple achha "
    "achhi ekdam sirf bas wahi vahi badhiya mazedaar tasty khana khane lunch dinner nashta breakfast snack "
    "snacks cheez apna apni apne"
)
# Says something about a dish, and stays in its name ("naye aaloo ki sabzi", "special thali").
# With no other word it names nothing: "kuchh naya banayenge", "aaj ki recipe healthy hai"
DESCRIBES = _keys(
    "नया नई नए नये हेल्दी स्पेशल खास मुश्किल कठिन लाजवाब मशहूर फेमस पसंद पसंदीदा फेवरेट फरमाइश पुराना पुरानी "
    "पुराने पारंपरिक ज़बरदस्त शानदार कमाल यूनिक अलग बड़ा बड़ी बड़े थोड़ा थोड़ी काफी इतना इतनी पौष्टिक चटपटा चटपटी "
    "तीखा तीखी हल्का हल्की सादा सादी सस्ता सस्ती झटपट देसी स्वाद "
    "naya nayi naye healthy special khaas mushkil kathin lajawab mashhoor famous pasand pasandida favourite "
    "favorite farmaish purana purani purane zabardast shandaar kamaal unique alag bada badi bade thoda thodi "
    "kaafi itna itni chatpata chatpati teekha teekhi halka halki saada saadi sasta sasti jhatpat desi swaad easy"
)
# "Aaj ki recipe jaldi ban jaati hai", "sabko pasand aati hai": says something about the recipe.
# Latin "aata" is left out: it is also flour
SAYS_MORE = _keys(
    "बन बने बनने बनती बनता बनी बनाने जाती जाता जाते आती आता आते होती होता होते करते करती करता करना लगती "
    "लगता लगते चाहिए सकते सकती सकता रही रहा रहे मिलती मिलता शुरू "
    "banne banti banta banane jaati jaata jaate aati hoti hota hote karte karti karta karna lagti lagta "
    "lagte chahiye sakte sakti sakta rahi raha rahe milti milta shuru"
)
IS = _keys("है हैं hai hain")
# "Aaj hum sabse pehle masala banayenge", "ismein tadka banayenge": something made along the
# way, so the name may only pre-fill the question
STEP_NOT_TITLE = _keys(
    "पहले सबसे फिर अब बाद इसमें इसके इसका इसकी इसको उसमें साइड "
    "pehle sabse phir fir ab baad ismein isme iske iska iski isko usmein usme side"
)
# "Subah se khana bana rahi hoon"
TIME_OF_DAY = _keys("सुबह दोपहर शाम रात कल subah dopahar shaam raat kal")
TITLE_VERB_STEMS = words.ADD_STEMS | words.MIX_STEMS | words.PREP_STEMS | words.COOK_STEMS
