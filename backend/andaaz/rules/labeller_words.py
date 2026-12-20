"""Fixed word tables for the rule-based labeller (Hindi and Hinglish spellings).

Every entry is compared through match_key(), so nukta, long and short vowel
signs and Latin double vowels need not be listed twice. These lists only
recognise sentence patterns; a word missing here makes the labeller leave a
segment unplaced, never guess.

NATIVE CHECK NEEDED: the Hindi in this file was written without a native
speaker's review (see PROJECT_CONTEXT.md, open issues). Entries added in the
vocabulary review (2026-12-18) are marked "(V)" and are listed, with an example
sentence each, in tests/eval/vocabulary_cases.yaml (hindi_checked: false).
"""

from andaaz.rules import number_words as numbers
from andaaz.text import match_key


def _keys(words: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in words.split())


# Verb stems by what the action does to an ingredient. "Add, prep or later:
# the action decides" (measuring doc, "Things said out of order").
ADD_STEMS = _keys("डाल छिड़क निचोड़ daal chhidak nichod")  # nichod: lemon over the dish
# NATIVE CHECK NEEDED (2026-12-19). "Uska paani nichod do" takes water out, and adds nothing;
# "aakhir mein neembu nichodenge" is an add
SQUEEZE_STEMS = _keys("निचोड़ nichod")
WATER = _keys("पानी paani water")
# "Halke haath se": how she does it, never an ingredient
LIGHT = _keys("हल्के halke")
HANDS = _keys("हाथ हाथों haath haathon")
# Mixing: with an ingredient named it mixes that ingredient in (an add); with
# none ("achhe se mila lo") it only stirs what is already in the pan.
MIX_STEMS = _keys("मिला mila")
# (V) कूट कतर गूंथ गूंध बेल मसल घिस: crush, chop fine, knead, roll, mash by hand, grate.
# (V) कट पिस छिल धुल भीग: the "got cut" forms, for "कटा हुआ प्याज", "पिसी हुई चीनी".
# Latin "masal" and "pis" are left out: they would match "masala" and "pista".
PREP_STEMS = _keys(
    "काट पीस भिगो छील धो कद्दूकस कूट कतर गूंथ गूंध बेल मसल घिस कट पिस छिल धुल भीग "
    "kaat pees bhigo chheel dho kaddukas koot katar goondh gundh bel ghis"
)
COOK_STEMS = _keys(
    "भून भुन पका पक चला उबाल उबल तल सेक सेंक ढक ढंक हिला पलट छौंक गला गल पिघल "
    "bhoon bhun paka pak chala ubaal ubal tal sek dhak hila palat chhaunk chhonk gala gal pighal"
)
# (V) Garnish goes on the finished dish: "dhaniya se sajaayein"
GARNISH_STEMS = _keys("सजा saja")
# (V) Serving ends the recipe; it adds and cooks nothing: "garam garam paros dijiye"
SERVE_STEMS = _keys("परोस paros")
# "Dhak ke rakh do", "kaat ke rakh lo": after "ke" it keeps the first action
KEEP_STEMS = _keys("रख rakh")
# (V) Prep words before an ingredient: "कटे टमाटर", "उबले आलू", "भुना जीरा". Without
# "hua" only these stems are read as a participle; with "hua/hui/hue" after it any
# prep or cook stem is ("बारीक कटा हुआ प्याज", "तले हुए पकौड़े").
PARTICIPLE_STEMS = _keys("कट उबल भीग पिस छिल भुन kat ubal bheeg chhil bhun")
PARTICIPLE_ENDINGS = _keys("ा ि े a i e")
DESCRIBING_STEMS = PARTICIPLE_STEMS | PREP_STEMS | COOK_STEMS


def is_participle(key: str, stems: frozenset[str] = DESCRIBING_STEMS) -> bool:
    """ "Kate", "ubli", "bhuna": a stem with a participle ending."""
    return any(key.startswith(stem) and key[len(stem):] in PARTICIPLE_ENDINGS for stem in stems)


# (V) Ingredient names that look like a stem plus an ending ("pista" = pis + ta,
# because Latin "pees" and "pis" share one key). Never verbs.
NOT_VERBS = _keys("pista pishta masala masale kutta")
# (G) Taking the food out of the pan: "abhi nikaal isko", "utaar lo". A step that adds
# nothing; placed only when no ingredient is named (which pan it goes to is S07's).
REMOVE_STEMS = _keys("निकाल उतार nikaal utaar")
# Verbs the labeller recognises but does not place (keep, look...)
OTHER_STEMS = (numbers.VERB_STEMS | _keys(
    "देख रख बना आ dekh rakh bana"
)) - ADD_STEMS - MIX_STEMS - PREP_STEMS - COOK_STEMS - GARNISH_STEMS - SERVE_STEMS - REMOVE_STEMS - _keys(
    "कर दे kar de"
)

# (G) Entries marked (G) come from the first real informal recording (garlic bread,
# 2026-12-20, tests/fixtures/garlic_bread), where she speaks to herself in the "tu" form:
# "डाल", "निकाल इसको", "मसल मसल". A bare stem is the command there, so it is read as one,
# but only in Devanagari (Latin "dal" may be the lentil) and with the guards below.
# "Got cooked" stems: their bare form is never said to the cook ("पक" is not "cook it").
INTRANSITIVE_STEMS = _keys("कट पिस छिल धुल भीग उबल पक भुन गल पिघल")
# Stems that are also common nouns when bare: "तल" (the bottom), "बेल" (the bael fruit)
NOUN_LIKE_STEMS = _keys("तल बेल")
# "Phaila isko", "paka isko": a stem ending in "aa" looks like the past ("phaila" = it
# spread), so bare it is a command only with "it" right after it
OBJECT_PRONOUNS = _keys("इसको उसको इसे उसे isko usko ise use")
# (G) "Fold maar", "cutting maar": like "karo" after an action word
MAAR = _keys("मार मारो मारें maar maaro")

# "Aane do", "seeti aaye": the Latin spellings are listed whole, because the
# stem "aa" alone would also match "aata" (flour).
COME_WORDS = _keys("aane aaye aaya aate")

# Endings after a stem. One set serves stems ending in a consonant (डाल+ो)
# and in a vowel (पका+ओ).
ENDINGS = _keys(
    "ो ा ि े ें ना ने ते ता ती ेंगे ेंगी ेगा ेगी िए िये कर के "
    "ओ ए एं या यी ये एंगे एंगी एगा एगी इए इये ई "
    "o a i e en ein na ne te ta ti enge engi ega egi yenge yengi yega yegi iye ie ye ya yi "
    "ke kar"
)
FUTURE_ENDINGS = tuple(_keys(
    "ेंगे ेंगी ेगा ेगी एंगे एंगी एगा एगी enge engi ega egi yenge yengi yega yegi"
))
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
    # (V) keep doing: "daalte jaao", "chalaate raho", "bhoonte rahiye"
    "जाओ जाइए जाइये रहो रहिए रहिये रहना "
    "le de do den dijiye dena dete deti denge diya di diye lo len lein lijiye lena lete leti lenge "
    "liya li liye jata jati jate jaye jayega jana jane gaya gayi gaye rahe raha rahi chahiye "
    "sakte lage laga lagi jao jaiye raho rahiye rahna"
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
    **dict.fromkeys(_keys("गरम गर्म ठंडा garam garm thanda बंद band"), "cook"),
    **dict.fromkeys(_keys("add ऐड"), "add"),
    **dict.fromkeys(_keys("mix मिक्स"), "mix"),
    # (V) मैश mash
    **dict.fromkeys(_keys("chop चॉप cut कट grate soak peel wash मैश mash"), "prep"),
    **dict.fromkeys(_keys("fry फ्राई roast boil बॉयल cook stir"), "cook"),
    # (G) "Fold maar" (fold it over in the pan), "cutting maar" (cut it)
    **dict.fromkeys(_keys("फोल्ड fold"), "cook"),
    **dict.fromkeys(_keys("कटिंग cutting"), "prep"),
    # (V) garnish, serve
    **dict.fromkeys(_keys("गार्निश garnish"), "garnish"),
    **dict.fromkeys(_keys("सर्व serve"), "serve"),
}
# (V) "Gas dheemi kar do", "flame low kar do": a heat level is an action only
# right after the heat it sets ("namak kam kar do" is not cooking)
HEAT_SOURCES = _keys("गैस आंच आँच फ्लेम चूल्हा बर्नर gas aanch aanch flame burner")
HEAT_LEVELS = _keys(
    "धीमी धीमा धीमे कम तेज़ तेज मीडियम हल्की dheemi dhimi dheema dhima kam tez medium low high "
    "slow sim halki"
)
# (V) "Tadka lagao", "chhaunk laga do", "dhakkan laga do": a noun and "laga" make one action
APPLIED_NOUNS = _keys("तड़का तड़के छौंक बघार ढक्कन tadka tadke tarka chhaunk chhonk baghaar dhakkan")
APPLY_STEMS = _keys("लगा laga")
# (V) "Ab ye taiyaar hai": ready
READY = _keys("तैयार taiyar tayyar taiyaar ready")
# (V) "Paste bana lo", "puree bana lo": making a paste is prep
PREP_NOUNS = _keys("पेस्ट प्यूरी paste puree")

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
# (V) "Serve karte samay", "paroste waqt": at serving time, a later time phrase
TIME_NOUNS = _keys("समय वक्त वक़्त टाइम samay waqt vakt time")
# (V) Conditional adds: "achha lage to aur daalo", "pasand ho to", "chahein to".
# The words before "to" are a condition only with one of these in them; any other
# condition ("zaroorat lage to", "gaadha lage to") leaves the line unplaced.
IF = _keys("अगर agar")
TASTE_JUDGEMENTS = _keys("अच्छा अच्छी कम फीका फीकी ज़्यादा achha accha kam pheeka phika zyada")
SEEMS = _keys("लगे लग lage lag")
LIKING = _keys("पसंद pasand")
WISHES = _keys("चाहें चाहो चाहे chahein chahen chaho chahe")
MIND = _keys("मन इच्छा man ichha")
MIND_VERBS = _keys("हो करे ho kare")
TASTE_NOUNS = _keys("स्वाद swaad")
OPTIONAL_WORDS = _keys("ऑप्शनल optional")
# The verb right before "to" that makes a condition, known or not
CONDITION_VERBS = _keys("लगे हो है हों करे चाहें चाहो चाहे lage ho hai hon kare chahein chaho chahe")

# (V) "Usse pehle": before that
THAT_FROM = _keys("उससे इससे usse isse")
RECAP_SUBJECTS = _keys("हमने मैंने humne hamne maine")

# (V) "Chatakne lage", "tel chhodne lage": starts to (a cue only with a sense word)
STARTS = _keys("लगे लगा लगी लगेगा lage laga lagi lagega")
# (V) "Gulaabi ho jaaye", "khushboo chali jaaye": may it become (a cue only with a sense word)
MAY_IT_GO = _keys("जाए जाये जाएं jaye jaaye")

# Cue senses, matched as the start of a word ("सुनहरा", "सुनहरी")
SENSE_STEMS = {
    # (V) उबाल उबल भाप गोल्डन ब्राउन ट्रांसपेरेंट: boil, steam, golden, brown, see-through
    "look": tuple(_keys(
        "सुनहर sunehr sunahr golden brown भूर bhoor लाल laal गुलाबी gulabi मेहरून mehroon "
        "पारदर्शी transparent गाढ़ gaadh रंग rang colour color चमक chamak "
        "उबाल उबल भाप गोल्डन ब्राउन ट्रांसपेरेंट ubaal ubal bhaap"
    )),
    "smell": tuple(_keys("खुशबू khushboo khushbu महक mehak smell सुगंध sugandh")),
    # (V) सीटी whistle (without a count: "seeti aane do")
    "sound": tuple(_keys("चटक chatak आवाज़ awaaz sound सीटी seeti")),
    # (V) गल: dal "gal jaaye" is checked by pressing a grain
    "touch": tuple(_keys("नरम naram मुलायम mulayam soft दबा daba गल gal")),
    "taste": tuple(_keys("चख chakh स्वाद swaad taste")),
}
# Words that describe a cue without naming what is cooked: "kachchi khushboo"
CUE_MODIFIERS = _keys("कच्ची कच्चा कच्चे कच्चापन हल्का हल्की हल्के kachchi kachcha halka halki")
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
# An ingredient list before cooking: "aaj humein chahiye ...", "saamagri"
LIST_WORDS = _keys("सामग्री saamagri ingredients")

# Lines the labeller never places
NEGATION = numbers.NAHI | _keys("मत ना न mat na")
HEDGES = _keys("शायद क्या पता shayad kya pata")  # maybe, what, (don't) know
GESTURE_AMOUNTS = _keys("इतना इतनी इतने उतना उतनी उतने itna itni itne utna utni utne")
# (V) "Yahan tak paani daalo": up to here, shown with her hand. A gesture before "tak"
HERE = _keys("यहाँ यहां वहाँ वहां yahan yaha wahan waha")
# (V) दाल (lentil) and डाल (add) sound alike. Transcribe may write "दाल दो" for
# "डाल दो"; read as lentil, "दो" would become the amount 2. Lentil before a
# "give" word is left unplaced.
LENTIL = _keys("दाल")
LENTIL_OR_ADD = _keys("dal")  # Latin "dal" and "daal" share one key
GIVE_WORDS = _keys("दो दें दीजिए दिया दी दिए देना देते देंगे do den dijiye diya diye dena dete")
# After Latin "dal" these show the lentil: "dal ko dho lo", "dal mein"
NOUN_AFTER = _keys("ko ka ki mein me se")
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
        # (V) how it is cut, and "everything": never part of an ingredient name
        "बारीक लंबा लंबी लंबे गोल कुछ सबको सबकुछ "
        # (G) an ordinal is never an ingredient name ("पहले" is a time word, below)
        "पहला पहली "
        # (V) "chali jaaye", "chale jaaye": goes away (in "kachchi khushboo chali jaaye")
        "चली चले "
        "hum main aap tum hume ise use is us yahan wahan apna apni apne sab sara sari sare pura "
        "puri bahut ekdam bilkul achhe achhi lagbhag kareeb sa si saath side der samay time "
        "aanch gas dheemi medium flame low high sabse raatbhar raat "
        "bareek barik lamba lambi lambe gol kuch kuchh sabko sabkuch chali pehla pehli"
    )
    # Time words are never part of an ingredient name ("abhi jeera" is jeera)
    | NOW | TAB | JAB | TAK | LATER_FIRST | EARLIER | TOH | TODAY | FOR | OVERNIGHT | NIGHT
    | TIME_NOUNS | THAT_FROM
)
NUMBER_WORDS = (
    frozenset(numbers.CARDINALS) | frozenset(numbers.MULTIPLIERS)
    | frozenset(numbers.WHOLE_FRACTIONS) | frozenset(numbers.PARTS_OF_ONE)
    | numbers.QUARTER_LESS | numbers.QUARTER_MORE | numbers.HALF_MORE
)
