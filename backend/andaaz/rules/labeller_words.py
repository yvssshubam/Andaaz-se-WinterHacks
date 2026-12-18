"""Fixed word tables for the rule-based labeller (Hindi and Hinglish spellings).

Every entry is compared through match_key(), so nukta, long and short vowel
signs and Latin double vowels need not be listed twice. These lists only
recognise sentence patterns; a word missing here makes the labeller leave a
segment unplaced, never guess.

NATIVE CHECK NEEDED: the Hindi in this file was written without a native
speaker's review (see PROJECT_CONTEXT.md, open issues).
"""

from andaaz.rules import number_words as numbers
from andaaz.text import match_key


def _keys(words: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in words.split())


# Verb stems by what the action does to an ingredient. "Add, prep or later:
# the action decides" (measuring doc, "Things said out of order").
ADD_STEMS = _keys("डाल मिला छिड़क daal mila chhidak")
PREP_STEMS = _keys("काट पीस भिगो छील धो कद्दूकस kaat pees bhigo chheel dho kaddukas")
COOK_STEMS = _keys(
    "भून भुन पका पक चला उबाल उबल तल सेक सेंक ढक ढंक हिला पलट छौंक गला गल "
    "bhoon bhun paka pak chala ubaal ubal tal sek dhak hila palat chhaunk gala gal"
)
# Verbs the labeller recognises but does not place (take out, keep, serve, look...)
OTHER_STEMS = (numbers.VERB_STEMS | _keys(
    "देख रख निकाल बना सजा परोस आ dekh rakh nikaal bana saja paros"
)) - ADD_STEMS - PREP_STEMS - COOK_STEMS - _keys("कर दे kar de")

# "Aane do", "seeti aaye": the Latin spellings are listed whole, because the
# stem "aa" alone would also match "aata" (flour).
COME_WORDS = _keys("aane aaye aaya aate")

# Endings after a stem. One set serves stems ending in a consonant (डाल+ो)
# and in a vowel (पका+ओ).
ENDINGS = _keys(
    "ो ा ि े ें ना ने ते ता ती ेंगे ेंगी ेगा ेगी िए िये कर के "
    "ओ ए एं या यी ये एंगे एंगी एगा एगी इए इये ई "
    "o a i e en ein na ne te ta ti enge engi ega egi iye ie ye ya yi ke kar"
)
FUTURE_ENDINGS = tuple(_keys("ेंगे ेंगी ेगा ेगी एंगे एंगी एगा एगी enge engi ega egi"))
PERFECTIVE_ENDINGS = _keys("ा ि या यी a i ya yi")  # डाला, डाली, मिलाया
UNCLEAR_ENDINGS = _keys("े ए ये e ye")  # डाले: done, or "may she add"
VERBAL_NOUN_ENDINGS = _keys("ना na")  # डालना
OBLIQUE_ENDINGS = _keys("ने ne")  # डालने (ke baad), होने (tak)
CONJUNCTIVE = _keys("के कर ke kar")  # डाल के, काट कर

# Words that follow a verb: डाल दो, काट लेते हैं, डाल दिया
AUX = _keys(
    "ले दे दो दें दीजिए देना देते देती देंगे देंगी दिया दी दिए लो लें लीजिए लेना लेते लेती लेंगे "
    "लेंगी लिया ली लिए जाता जाती जाते जाए जाएं जाएगा जाना जाने गया गई गए रहे रहा रही रहें "
    "चाहिए सकते सकती लगे लगा लगी लगेगा "
    "le de do den dijiye dena dete deti denge diya di diye lo len lein lijiye lena lete leti lenge "
    "liya li liye jata jati jate jaye jayega jana jane gaya gayi gaye rahe raha rahi chahiye "
    "sakte lage laga lagi"
)
PAST_AUX = _keys("दिया दी दिए लिया ली लिए गया गई गए diya di diye liya li liye gaya gayi gaye")
FUTURE_AUX = _keys("देंगे देंगी लेंगे लेंगी जाएगा denge lenge jayega")
COPULA = _keys("है हैं हूं हूँ था थी थे hai hain hun tha thi the")
WAS = _keys("था थी थे tha thi the")
SHOULD = _keys("चाहिए chahiye")
# "Dahi lo": take, measure out. Only the main verb when no other verb comes first.
TAKE = _keys("ले लो लें लीजिए le lo len lein lijiye")
KAR = _keys("करो करें करना करने करते करेंगे करेंगी कर किया कीजिए karo karen karna karne karte karenge kar kiya kijiye")
GIVE_AFTER_NE = _keys("दो दें देना दीजिए do den dena dijiye")  # होने दो, आने दो

# हो, होने, होना: "garam hone do", "ho gaya", "gaadha hona chahiye"
HO = _keys("हो होने होना ho hone hona")
DONE_AFTER_HO = _keys("गया गई गए gaya gayi gaye")

# A word before करो or होने that says the action: "garam karo", "add karo"
STATE_ACTIONS = {
    **dict.fromkeys(_keys("गरम गर्म ठंडा garam garm thanda बंद band धीमा तेज़ dhima tez"), "cook"),
    **dict.fromkeys(_keys("add ऐड mix मिक्स"), "add"),
    **dict.fromkeys(_keys("chop चॉप cut कट grate soak peel wash"), "prep"),
    **dict.fromkeys(_keys("fry फ्राई roast boil बॉयल cook stir"), "cook"),
}

# Time words
NOW = _keys("अब अभी ab abhi")
LATER_FIRST = _keys("बाद आखिर baad aakhir akhir last end")  # followed by "mein"
EARLIER = _keys("पहले pehle pahle")
OVERNIGHT = _keys("रातभर raatbhar")
NIGHT = _keys("रात raat")
TAB = _keys("तब tab")
TOH = _keys("तो toh to")
JAB = _keys("जब jab")
TAK = _keys("तक tak")
FORGOT = _keys("भूल bhool bhul")
RECAP_SUBJECTS = _keys("हमने मैंने humne hamne maine")

# Cue senses, matched as the start of a word ("सुनहरा", "सुनहरी")
SENSE_STEMS = {
    "look": tuple(_keys(
        "सुनहर sunehr sunahr golden brown भूर bhoor लाल laal गुलाबी gulabi मेहरून mehroon "
        "पारदर्शी transparent गाढ़ gaadh रंग rang colour color चमक chamak"
    )),
    "smell": tuple(_keys("खुशबू khushboo khushbu महक mehak smell सुगंध sugandh")),
    "sound": tuple(_keys("चटक chatak आवाज़ awaaz sound")),
    "touch": tuple(_keys("नरम naram मुलायम mulayam soft दबा daba")),
    "taste": tuple(_keys("चख chakh स्वाद swaad taste")),
}
# "Tel chhod de": oil leaving the masala is a look cue
OIL = _keys("तेल tel oil घी ghee")
LEAVES = tuple(_keys("छोड़ chhod chod"))

# "Namak swaad anusaar", "chakh ke daalna": to taste
TASTE_WORDS = _keys("स्वाद अनुसार हिसाब चख चखकर swaad anusaar hisaab chakh chakhkar taste")

# Texture targets: "… hona chahiye", "… lagna chahiye", "… jaisa"
TEXTURE_VERBS = _keys("होना लगना दिखना hona lagna dikhna")
LIKE = _keys("जैसा जैसी जैसे jaisa jaisi jaise")
AISE = _keys("ऐसा ऐसी ऐसे aisa aisi aise")
TEXTURE_FAMILIES = {
    "soft": tuple(_keys("मुलायम नरम फूला रुई स्पंजी mulayam naram phoola rui fluffy spongy soft")),
    "crisp": tuple(_keys("खस्ता कुरकुरा khasta kurkura crispy crisp")),
    "thick_or_thin": tuple(_keys("गाढ़ा पतला पकोड़े gaadha patla pakode thick thin")),
    "smooth": tuple(_keys("चिकना गांठ chikna gaanth smooth")),
}

# Lines that are not about the recipe
TODAY = _keys("आज aaj")
MAKE_STEMS = _keys("बना bana")
GREETINGS = _keys(
    "नमस्ते नमस्कार दोस्तों सब्सक्राइब चैनल वीडियो लाइक "
    "namaste namaskar hello doston friends subscribe channel video like"
)
FOR = _keys("लिए liye")

# Lines the labeller never places
NEGATION = numbers.NAHI | _keys("मत ना न mat na")
HEDGES = _keys("शायद क्या पता shayad kya pata")  # maybe, what, (don't) know
GESTURE_AMOUNTS = _keys("इतना इतनी इतने उतना उतनी उतने itna itni itne utna utni utne")
PLACE_PRONOUNS = _keys("इसमें उसमें इसमे उसमे इसपे इसपर उसपर isme usme ismein usmein ispe ispar uspar")
SECOND_PAN = _keys("दूसरा दूसरी दूसरे dusra dusri dusre doosra doosri another")
PLACE_AFTER = numbers.INSIDE | _keys("पर पे par pe")  # "tel mein", "tawa pe"
# Between two words of one ingredient: "adrak lehsun ka paste", "kata hua pyaaz"
JOINERS = numbers.KA | numbers.HUI

# Words that never name an ingredient
FUNCTION_WORDS = (
    numbers.PARTICLES | numbers.OPENERS | numbers.A_LITTLE | numbers.MORE_OR_LESS
    | numbers.KA | numbers.SE | numbers.YA | numbers.INSIDE | numbers.HUI
    | _keys(
        "हम मैं आप तुम हमें इसे उसे इस उस यहाँ वहाँ अपना अपनी अपने सब सारा सारी सारे पूरा पूरी "
        "बहुत एकदम बिल्कुल अच्छे अच्छी लगभग करीब सा सी साथ साइड देर समय टाइम आंच आँच गैस "
        "धीमी तेज़ मीडियम फ्लेम सबसे रातभर रात "
        "hum main aap tum hume ise use is us yahan wahan apna apni apne sab sara sari sare pura "
        "puri bahut ekdam bilkul achhe achhi lagbhag kareeb sa si saath side der samay time "
        "aanch gas dheemi medium flame low high sabse raatbhar raat"
    )
)
NUMBER_WORDS = (
    frozenset(numbers.CARDINALS) | frozenset(numbers.MULTIPLIERS)
    | frozenset(numbers.WHOLE_FRACTIONS) | frozenset(numbers.PARTS_OF_ONE)
    | numbers.QUARTER_LESS | numbers.QUARTER_MORE | numbers.HALF_MORE
)
