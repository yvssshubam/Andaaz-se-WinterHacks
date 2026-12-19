"""Fixed word tables for the number parser (Hindi and Hinglish spellings).

Each entry lists spellings that match_key() does not already treat as equal.
"""

from fractions import Fraction

from andaaz.text import match_key


def _keys(words: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in words.split())


def _index(table: dict) -> dict:
    """Turn {meaning: "spelling spelling"} into {key: meaning}, refusing clashes."""
    index = {}
    for meaning, spellings in table.items():
        for key in _keys(spellings):
            if index.get(key, meaning) != meaning:
                raise ValueError(f"{key} is listed as both {index[key]} and {meaning}")
            index[key] = meaning
    return index


# Latin spellings are listed up to 20 and for the round numbers cooks use.
# 60 has no Latin spelling here: "saath" is also "with".
CARDINALS = _index({
    0: "शून्य ज़ीरो zero", 1: "एक ek", 2: "दो do", 3: "तीन teen", 4: "चार chaar",
    5: "पाँच paanch", 6: "छह छः छे छै chhe chhah chah che", 7: "सात saat", 8: "आठ aath",
    9: "नौ nau", 10: "दस das", 11: "ग्यारह gyarah", 12: "बारह baarah", 13: "तेरह terah",
    14: "चौदह chaudah", 15: "पंद्रह pandrah", 16: "सोलह solah", 17: "सत्रह सतरह satrah",
    18: "अठारह अट्ठारह atharah", 19: "उन्नीस unnees", 20: "बीस bees", 21: "इक्कीस ikkees",
    22: "बाईस baais", 23: "तेईस teis", 24: "चौबीस chaubees",
    25: "पच्चीस पचीस pachchees pachees pacchees", 26: "छब्बीस", 27: "सत्ताईस",
    28: "अट्ठाईस अठाईस", 29: "उनतीस", 30: "तीस tees", 31: "इकतीस इकत्तीस", 32: "बत्तीस",
    33: "तैंतीस तेंतीस", 34: "चौंतीस", 35: "पैंतीस paintees", 36: "छत्तीस", 37: "सैंतीस",
    38: "अड़तीस", 39: "उनतालीस", 40: "चालीस chaalees", 41: "इकतालीस", 42: "बयालीस",
    43: "तैंतालीस", 44: "चवालीस चौवालीस", 45: "पैंतालीस paintaalees", 46: "छियालीस",
    47: "सैंतालीस", 48: "अड़तालीस", 49: "उनचास", 50: "पचास pachaas", 51: "इक्यावन",
    52: "बावन", 53: "तिरपन तिरेपन", 54: "चौवन", 55: "पचपन", 56: "छप्पन", 57: "सत्तावन",
    58: "अट्ठावन अठावन", 59: "उनसठ", 60: "साठ", 61: "इकसठ", 62: "बासठ", 63: "तिरसठ तिरेसठ",
    64: "चौंसठ चौसठ", 65: "पैंसठ", 66: "छियासठ", 67: "सड़सठ", 68: "अड़सठ", 69: "उनहत्तर",
    70: "सत्तर sattar", 71: "इकहत्तर", 72: "बहत्तर", 73: "तिहत्तर", 74: "चौहत्तर",
    75: "पचहत्तर पिचहत्तर pachhattar", 76: "छिहत्तर", 77: "सतहत्तर", 78: "अठहत्तर",
    79: "उनासी उन्यासी", 80: "अस्सी assi", 81: "इक्यासी", 82: "बयासी", 83: "तिरासी",
    84: "चौरासी", 85: "पचासी", 86: "छियासी", 87: "सत्तासी", 88: "अट्ठासी अठासी",
    89: "नवासी", 90: "नब्बे nabbe", 91: "इक्यानवे इक्यानबे", 92: "बानवे", 93: "तिरानवे",
    94: "चौरानवे", 95: "पचानवे पंचानवे", 96: "छियानवे", 97: "सत्तानवे",
    98: "अट्ठानवे अठानवे", 99: "निन्यानवे",
})
MULTIPLIERS = _index({100: "सौ sau", 1000: "हज़ार hazaar"})

# Fractions that stand alone as an amount.
WHOLE_FRACTIONS = _index({
    Fraction(3, 2): "डेढ़ डेड़ dedh derh",
    Fraction(5, 2): "ढाई अढ़ाई dhaai adhaai",
    Fraction(3, 4): "पौन पौना पौनी paun pauna pauni",
    Fraction(1, 2): "आधा आधी आधे aadha aadhi aadhe half",
})
HALF = _keys("आधा आधी आधे aadha aadhi aadhe half")
PARTS_OF_ONE = _index({
    Fraction(1, 4): "चौथाई chauthaai chauthai", Fraction(1, 3): "तिहाई tihaai",
})
QUARTER_LESS = _keys("पौने पोने paune pone")
QUARTER_MORE = _keys("सवा sawa sava savva")
HALF_MORE = _keys("साढ़े साड़े साढ़ें saadhe sadhe saade saarhe")
PAAV = _keys("पाव paav pav pao")
VULGAR_FRACTIONS = {"½": Fraction(1, 2), "¼": Fraction(1, 4), "¾": Fraction(3, 4)}

# unit -> (kind, letter of the variable it becomes, spellings)
_UNITS = {
    "katori": ("vessel", "K", "कटोरी कटोरियां कटोरियों katori katoriyan"),
    "katora": ("vessel", "K", "कटोरा कटोरे katora katore"),
    "spoon": ("vessel", "C", "चम्मच चमच चमचा चमचे चम्मचें स्पून chammach chamach chamcha chamche spoon spoons"),
    "glass": ("vessel", "G", "गिलास ग्लास glass gilaas"),
    "ladle": ("vessel", "L", "करछी कड़छी कलछी karchhi karchi kadchhi kalchhi"),
    "pinch": ("pinch", "P", "चुटकी चुटकियां chutki pinch"),
    "handful": ("handful", "H", "मुट्ठी मुठ्ठी मुठी mutthi muthi muththi"),
    # NATIVE CHECK NEEDED (2026-12-19). No letter and no size: drops never become grams.
    "drop": ("drop", None, "बूँद बूँदें बूँदों boond boondein drop drops"),
    "gram": ("real", None, "ग्राम gram grams gm gms g"),
    "kilo": ("real", None, "किलो किलोग्राम kilo kilos kg"),
    "ml": ("real", None, "एमएल मिलीलीटर ml"),
    "litre": ("real", None, "लीटर litre liter litres ltr"),
    "cup": ("real", None, "कप cup cups"),
    "paav": ("real", None, "पाव paav pav pao"),
    "packet": ("packet", None, "पैकेट पैकिट पैक packet packets pack"),
    "minute": ("time", None, "मिनट मिनिट मिनटों minute minutes min mins minat"),
    "hour": ("time", None, "घंटा घंटे घंटों ghanta ghante hour hours"),
    "second": ("time", None, "सेकंड सेकेंड second seconds sec"),
    "day": ("time", None, "दिन दिनों din"),
    "night": ("time", None, "रात raat"),
    "whistle": ("event", None, "सीटी सीटियां सीटियों seeti seetiyan whistle whistles"),
    "boil": ("event", None, "उबाल ubaal"),
    "times": ("event", None, "बार baar"),
    "people": ("people", None, ("लोग लोगों जन जनों जने व्यक्ति log logon people "
               "आदमी आदमियों बंदा बंदे बंदों सदस्य सदस्यों मेंबर मेंबर्स मेंबरों मेहमान मेहमानों "
               "सर्विंग सर्विंग्स aadmi aadmiyon banda bande bandon sadasya sadasyon member "
               "members mehmaan mehmaanon serving servings")),
    "inch": ("length", None, "इंच inch"),
    "degree": ("temperature", None, "डिग्री degree"),
}
UNITS = _index({unit: spellings for unit, (_, _, spellings) in _UNITS.items()})
UNIT_KINDS = {unit: kind for unit, (kind, _, _) in _UNITS.items()}
VARIABLE_LETTERS = {unit: letter for unit, (_, letter, _) in _UNITS.items() if letter}

# A cup is a real unit, but it is filled by hand like a katori, so an amount
# such as "35 cup" is just as likely to be misheard.
HOUSEHOLD_UNITS = frozenset({*VARIABLE_LETTERS, "cup"})

# (bigger unit, smaller unit): how many of the smaller one, for "ek kilo do sau gram"
COMPOUND_UNITS = {("kilo", "gram"): 1000, ("litre", "ml"): 1000, ("hour", "minute"): 60}

# "4 serving" counts people only where the phrase ends: "serving bowl" is a bowl, and
# "ek serving chawal" is rice
SERVING = _keys("सर्विंग सर्विंग्स serving servings")
AFTER_SERVING = _keys(
    "के का की है हैं बनेगी बनेंगी बनेगा बनेंगे ke ka ki hai hain banegi banengi banega banenge"
)

UNIT_SIZES = _index({
    "small": "छोटा छोटी छोटे chhota chhoti chhote chota choti chote",
    "big": "बड़ा बड़ी बड़े bada badi bade टेबल table",
    "tea": "टी tea",
})
SIZE_BEFORE_KA = _index({"tea": "चाय chai chaay", "big": "खाने khaane"})

# Fill words. "Bhar" alone ("mutthi bhar") means one full unit, not a heap.
BHAR = _keys("भर bhar")
KE_AFTER_BHAR = _keys("के कर ke kar")
BHAR_KE = _keys("भरके भरकर bharke bharkar")
BHARI = _keys("भरा भरी भरे bhara bhari bhare")
HUI = _keys("हुआ हुई हुए hua hui hue")
LEVEL = _keys("समतल सपाट लेवल samtal sapaat level")
HEAPED = _keys("heaped heaping")

KA = _keys("का की के वाला वाली वाले ka ki ke wala wali wale")
KE_PLURAL = _keys("के वाले ke wale")
SE = _keys("से se")
YA = _keys("या ya")
AND = _keys("और aur")
INSIDE = _keys("में mein me main")
MORE_OR_LESS = _keys("ज़्यादा कम zyada jyada kam")
A_LITTLE = _keys("थोड़ा थोड़ी थोड़े ज़रा thoda thodi thode zara")

# "Der" heard where "dedh" was said, unless it is part of a time phrase.
DER = _keys("देर der")
BEFORE_DER = _keys(
    "थोड़ी कुछ इतनी उतनी कितनी बहुत काफी ज़्यादा thodi kuch kuchh itni utni kitni bahut kaafi zyada"
)

# Known mix-ups beside a household unit (S08, approved 2026-12-18). Each one only makes
# a question; the word in quotes may pre-fill it. Entries need a native Hindi check.
MIXED_UP_BEFORE_UNIT = _index({"ढाई": "दही dahi", "सवा": "सेवा seva sewa"})  # "dahi katori chawal"
MIXED_UP_VALUES = {"ढाई": Fraction(5, 2), "सवा": Fraction(5, 4)}
MIXED_UP_PAUNE = _keys("पुणे pune")  # "pune do katori chawal"
MIXED_UP_CHUTKI = _keys("छुट्टी chhutti chutti")  # "ek chhutti hing"
# These may be foods or places, so on their own they are never flagged as misheard
MIXED_UP_WORDS = frozenset(MIXED_UP_BEFORE_UNIT) | MIXED_UP_PAUNE | MIXED_UP_CHUTKI | DER
AFTER_DER = _keys("तक से बाद में tak se baad mein me")  # "der tak", "der baad": only time
# Nobody counts this many spoons or katoris aloud: "125 katori" is sawa, "23 chammach"
# is do teen. Only a reason to ask, never a value.
LARGE_HOUSEHOLD_COUNT = 20
# "Itni katori", "wahi katori", "poori katori": not a number that got lost
BEFORE_UNIT_WITHOUT_NUMBER = _keys(
    "इतनी इतना इतने उतनी उतना उतने कितनी कितना वही यही इसी उसी अपनी अपना हर सारी पूरी पूरा दूसरी दूसरा "
    "itni itna itne utni utna utne kitni kitna wahi yahi isi usi apni apna har saari poori poora "
    "doosri dusri doosra dusra"
)
# The verbs that put a measured amount in: "katori chawal daalo"
PUTS_IN_STEMS = _keys("डाल मिला छिड़क daal mila chhidak")

# "Ek" that is grammar, not an amount: ek saath, ek baar, ek taraf...
AFTER_IDIOM_EK = _keys(
    "साथ बार दम तरफ ओर जैसा जैसी जैसे सा सी सार दूसरे बात तो "
    "saath baar dam taraf or jaisa jaisi jaise sa saar doosre baat to"
)
AFTER_STATE_HALF = _keys("पका पकी पके कच्चा कच्ची कच्चे paka paki pake kachcha kaccha")
COOKWARE = _keys(
    "कढ़ाई कढ़ाही कड़ाही कड़ाई पैन कुकर पतीला पतीली पतीले बर्तन बाउल प्लेट थाली तवा तवे भगोना "
    "डिब्बा जार kadhai kadahi kadai karahi pan cooker kukar patila patili bartan bowl plate "
    "thali tawa jar"
)
DIVISIONS = _keys("हिस्से हिस्सों भाग भागों hisse hisson bhaag parts")
BREAD_AFTER_PAAV = _keys("भाजी को bhaji ko")

# "Do" is both 2 and "give / let". After these it is the verb.
DO_IS_A_WORD = _keys("दो do")
VERB_STEMS = _keys(
    "डाल मिला छोड़ रख काट पका कर बना चला भून उबाल निकाल हटा ढक ढंक लगा पीस छिड़क सजा उतार पलट "
    "घोल गला सेक सेंक तल धो छान फेंट फेट गूंथ बेल दे छौंक जला घुमा हिला दबा फैला निचोड़ भर सुखा भिगो "
    "daal mila chhod chod rakh kaat paka kar bana chala bhoon ubaal nikaal hata dhak laga pees "
    "chhidak saja utaar palat ghol gala sek tal dho chhaan phent phet goondh bel de chhaunk jala ghuma "
    "hila daba phaila nichod bhar sukha bhigo"
)
GIVEN_THINGS = _keys("ध्यान तड़का दम हवा धुआं आराम रेस्ट dhyan dhyaan tadka dum hawa rest")
# Words that end like "hone, pakne" but are not verbs: chane do katori is an amount.
NOT_VERBS_IN_NE = _keys(
    "चने मखाने दाने पुदीने सामने अपने पुराने मैंने हमने आपने उसने इसने किसने नमकीने "
    "chane chhane makhane daane pudine saamne apne purane maine humne hamne aapne usne isne"
)

# Words after a number that show no counted thing follows it.
PARTICLES = _keys(
    "अब और फिर तो को का की के से में पर तक भी ही है हैं था थी थे जब तब या कि लेकिन मगर बस हाँ "
    "अरे चलो ठीक बाद पहले यह ये वो वह इसमें उसमें इसको उसको इसके उसके ऊपर नीचे सॉरी नहीं मतलब "
    "ab aur phir fir to ko ka ki ke se mein me main par tak bhi hi hai hain tha thi the jab tab ya "
    "lekin magar bas haan arre are chalo theek baad pehle yeh ye vo woh isme usme isko usko iske "
    "uske upar oopar neeche sorry nahi nahin matlab"
)
VERBS = VERB_STEMS | _keys(
    "डालना डालें डालिए डालेंगे डाला डाली डाले डालते लें ले लीजिए लिया ली लिए लेंगे लेते दें दीजिए "
    "दिया देते देंगे करें कीजिए करेंगे करते किया मिलाएं मिलाएंगे हुआ हुई हुए गया गई गए चाहिए "
    "daalo dalna daalna dalen daalenge dala daali dale lo le len lijiye liya li lenge do den dijiye "
    "diya dete denge karo karen kijiye karenge milao milaye kato kaato pakao bhuno chalao rakho "
    "hua hui hue gaya gayi gaye chahiye"
)


def is_command(key: str) -> bool:
    """ "Daalo", "pakao": a verb stem with its ending. Cocoa ends the same way, but
    has no stem, so the ending alone is not enough."""
    return key[-1:] in {"ो", "ओ", "o"} and key[:-1] in VERB_STEMS


CORRECTIONS = _keys("सॉरी सोरी माफ गलती sorry maaf galti")
NAHI = _keys("नहीं nahi nahin")
TO = _keys("तो toh to")  # "nahi to": or else
OPENERS = _keys("अरे अच्छा चलो हाँ तो फिर अब और arre are achha accha chalo haan to phir fir ab aur")
