"""The English side of the recognition tables (S12d, docs/english-plan.md section 3).

Her names, units, cues and verbs stay Hindi and Hinglish in the other tables. This file only says
what each one is called in English, and lists the closed set of English words a step sentence may
use. Nothing here is a typical value: no amount, size or time is ever stored.

A word that is not here is shown as her own word with "Name not translated". NATIVE CHECK NEEDED
for the Hindi spellings, like the other tables (the English side is plain cooking vocabulary).
"""

from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules.number_words import KA
from andaaz.rules.sensitive_words import phrases
from andaaz.text import match_key

NAME_NOT_TRANSLATED = "Name not translated"


def _table(rows: dict[str, str]) -> dict[str, tuple[frozenset[str], ...]]:
    return {english: phrases(names) for english, names in rows.items()}


def _her(text: str) -> frozenset[str]:
    return frozenset(match_key(word) for word in text.split())


# English name -> her spellings, comma separated. A phrase matches a name that has exactly its words
# (the words "ka, ke, ki" are dropped first). Built from weight_per_ml.FOODS, spice_words,
# sensitive_words and kitchen_words; a test checks that every one of their names is found here.
INGREDIENTS = _table({
    "rice": "चावल, chawal, rice, chaawal",
    "dal": "दाल, dal, daal, lentils",
    "moong dal": "मूंग दाल, moong dal, mung dal",
    "masoor dal": "मसूर दाल, masoor dal",
    "toor dal": "अरहर दाल, तूर दाल, arhar dal, toor dal, tur dal",
    "urad dal": "उड़द दाल, urad dal",
    "chana dal": "चना दाल, chana dal",
    "kidney beans": "राजमा, rajma",
    "chickpeas": "छोले, चने, chane, काबुली चना, काबुली चने, chhole, chole, kabuli chana, chana",
    "semolina": "सूजी, रवा, sooji, suji, rava",
    "sago": "साबूदाना, sabudana",
    "sugar": "चीनी, शक्कर, cheeni, chini, sugar, shakkar",
    "jaggery": "गुड़, gud, gur, jaggery",
    "salt": "नमक, namak, salt",
    "rock salt": "सेंधा नमक, सेंधा, sendha namak, sendha",
    "whole wheat flour": "आटा, गेहूं आटा, aata, atta, gehu aata",
    "refined flour": "मैदा, maida",
    "gram flour": "बेसन, besan",
    "rice flour": "चावल आटा, चावल का आटा, chawal aata, chawal atta, rice flour",
    "cornflour": "कॉर्नफ्लोर, कॉर्न फ्लोर, cornflour, corn flour, cornstarch",
    "cocoa": "कोको, कोको पाउडर, cocoa, cocoa powder",
    "turmeric": "हल्दी, हल्दी पाउडर, haldi powder, haldi, turmeric",
    "red chilli powder": "लाल मिर्च पाउडर, मिर्च पाउडर, lal mirch powder, mirch powder, chilli powder, red chilli powder",
    "Kashmiri red chilli powder": "कश्मीरी लाल मिर्च पाउडर, कश्मीरी मिर्च पाउडर, kashmiri lal mirch powder, kashmiri mirch powder, kashmiri red chilli powder",
    "Kashmiri red chilli": "कश्मीरी लाल मिर्च, कश्मीरी मिर्च, kashmiri lal mirch, kashmiri mirch",
    "red chilli": "लाल मिर्च, lal mirch, red chilli",
    "dried red chilli": "सूखी लाल मिर्च, sukhi lal mirch, sookhi lal mirch",
    "green chilli": "हरी मिर्च, hari mirch, green chilli, green chili",
    "chilli": "मिर्च, मिर्ची, mirch, mirchi, chilli, chili",
    "black pepper": "काली मिर्च, काली मिर्च पाउडर, kali mirch, kali mirch powder, black pepper",
    "capsicum": "शिमला मिर्च, shimla mirch, capsicum",
    "cardamom": "इलायची, elaichi, cardamom",
    "cardamom powder": "इलायची पाउडर, elaichi powder",
    "cinnamon": "दालचीनी, dalchini, cinnamon",
    "cinnamon powder": "दालचीनी पाउडर, dalchini powder",
    "dry ginger powder": "सोंठ, सोंठ पाउडर, sonth, sonth powder",
    "baking soda": "बेकिंग सोडा, मीठा सोडा, मीठे सोडे, खाने सोडा, baking soda, meetha soda, khane soda",
    "soda": "सोडा, soda",
    "baking powder": "बेकिंग पाउडर, baking powder",
    "yeast": "यीस्ट, ख़मीर, yeast, khameer, khamir",
    "fruit salt": "ईनो, फ्रूट सॉल्ट, eno, fruit salt",
    "cumin": "जीरा, jeera, zeera, jira, cumin",
    "fennel seeds": "सौंफ, saunf, fennel",
    "fenugreek seeds": "मेथी दाना, मेथीदाना, methi dana, methidana, dana methi",
    "dried fenugreek leaves": "कसूरी मेथी, kasuri methi",
    "fenugreek": "मेथी, methi",
    "mustard seeds": "राई, सरसों, rai, sarson, mustard seeds",
    "mustard oil": "सरसों तेल, सरसों का तेल, sarson tel, sarson ka tel",
    "asafoetida": "हींग, हिंग, hing, heeng",
    "carom seeds": "अजवाइन, ajwain",
    "nigella seeds": "कलौंजी, kalonji",
    "cloves": "लौंग, laung, cloves",
    "nutmeg": "जायफल, jaiphal, nutmeg",
    "mace": "जावित्री, javitri",
    "dry mango powder": "अमचूर, amchur",
    "saffron": "केसर, kesar, saffron",
    "coriander powder": "धनिया पाउडर, धनिया पावडर, dhaniya powder",
    "coriander seeds": "साबुत धनिया, sabut dhaniya",
    "fresh coriander": "हरा धनिया, hara dhaniya",
    "coriander": "धनिया, dhaniya, coriander",
    "garam masala": "गरम मसाला, garam masala",
    "masala": "मसाला, मसाले, masala, masale",
    "bay leaf": "तेज पत्ता, tej patta, bay leaf",
    "curry leaves": "कढ़ी पत्ता, करी पत्ता, kadhi patta, kadi patta, curry patta, curry leaves",
    "sesame seeds": "तिल, til, sesame",
    "peanuts": "मूंगफली, मुंगफली, mungphali, moongphali, peanuts",
    "almonds": "बादाम, badam, almonds",
    "cashews": "काजू, kaju, cashew, cashews",
    "pistachios": "पिस्ता, pista, pistachio",
    "raisins": "किशमिश, kishmish, raisins",
    "peas": "मटर, हरी मटर, हरे मटर, matar, hari matar, hare matar, peas",
    "ghee": "घी, ghee",
    "oil": "तेल, tel, oil",
    "sesame oil": "तिल तेल, til tel, til ka tel",
    "peanut oil": "मूंगफली तेल, मुंगफली तेल, mungphali tel, moongphali tel",
    "coconut oil": "नारियल तेल, nariyal tel, coconut oil",
    "yogurt": "दही, dahi, curd, yogurt",
    "buttermilk": "छाछ, chaas, chhaas, buttermilk",
    "water": "पानी, paani, pani, water",
    "cold water": "ठंडा पानी, ठंडे पानी, thanda paani, thande paani, thanda pani, thande pani",
    "hot water": "गरम पानी, garam paani, garam pani",
    "milk": "दूध, dudh, doodh, milk",
    "cream": "क्रीम, मलाई, cream, malai",
    "fresh cream": "फ्रेश क्रीम, fresh cream",
    "butter": "मक्खन, बटर, makkhan, butter",
    "paneer": "पनीर, paneer",
    "lemon juice": "नींबू रस, निम्बू रस, nimbu ras, neembu ras, lemon juice",
    "lemon": "नींबू, निम्बू, nimbu, neembu, lemon",
    "citric acid": "नींबू सत, निम्बू सत, टाटरी, सिट्रिक एसिड, साइट्रिक एसिड, nimbu sat, neembu sat, tatri, citric acid",
    "vinegar": "सिरका, sirka, vinegar",
    "honey": "शहद, shahad, honey",
    "coconut milk": "नारियल दूध, कोकोनट मिल्क, nariyal dudh, coconut milk",
    "coconut": "नारियल, nariyal, coconut",
    "condensed milk": "कंडेंस्ड मिल्क, मिल्कमेड, condensed milk, milkmaid",
    "chocolate": "चॉकलेट, chocolate",
    "onion": "प्याज, प्याज़, pyaaz, pyaz, onion",
    "tomato": "टमाटर, tamatar, tomato",
    "potato": "आलू, aloo, aalu, potato",
    "garlic": "लहसुन, lehsun, lahsun, garlic",
    "ginger": "अदरक, adrak, ginger",
    "ginger garlic paste": "अदरक लहसुन पेस्ट, adrak lehsun paste, ginger garlic paste",
    "spinach": "पालक, palak, spinach",
    "cauliflower": "गोभी, फूलगोभी, gobhi, phoolgobhi, cauliflower",
    "cabbage": "पत्तागोभी, पत्ता गोभी, patta gobhi, pattagobhi, cabbage",
    "carrot": "गाजर, gajar, carrot",
    "beans": "बीन्स, फलियां, beans, phaliyan",
    "okra": "भिंडी, bhindi, okra",
    "brinjal": "बैंगन, baingan, brinjal, eggplant",
    "bottle gourd": "लौकी, lauki, bottle gourd",
    "ridge gourd": "तोरी, turai, tori",
    "bitter gourd": "करेला, karela",
    "pumpkin": "कद्दू, kaddu, pumpkin",
    "cucumber": "खीरा, kheera, cucumber",
    "radish": "मूली, mooli, radish",
    "beetroot": "चुकंदर, chukandar, beetroot",
    "sweet potato": "शकरकंद, shakarkand, sweet potato",
    "mushroom": "मशरूम, mushroom",
    "corn": "भुट्टा, मक्का, bhutta, makka, corn",
    "mint": "पुदीना, pudina, mint",
    "tamarind": "इमली, imli, tamarind",
    "tamarind water": "इमली पानी, इमली का पानी, imli paani, imli ka paani, tamarind water",
    "green peas paste": "मटर पेस्ट, matar paste",
    "tomato puree": "टमाटर प्यूरी, tamatar puree",
    "onion paste": "प्याज पेस्ट, pyaaz paste, pyaz paste",
    "poha": "पोहा, poha",
    "vermicelli": "सेवइयां, सेवई, seviyan, sevai, vermicelli",
    "noodles": "नूडल्स, noodles",
    "bread": "ब्रेड, bread",
    "roti": "रोटी, roti, chapati",
    "egg": "अंडा, अंडे, anda, ande, egg, eggs",
    "chicken": "चिकन, murga, chicken",
    "mutton": "मटन, mutton",
    "meat": "मीट, meat",
    "fish": "मछली, machhli, machli, fish",
    "prawns": "झींगा, jheenga, prawns",
    "tea leaves": "चायपत्ती, चाय पत्ती, chai patti, chaipatti, tea leaves",
    "tea": "चाय, chai, chaay, tea",
    "coffee": "कॉफी, कॉफ़ी, coffee",
    "jeera rice": "जीरा राइस, jeera rice",
    "black salt": "काला नमक, kala namak, black salt",
    "chaat masala": "चाट मसाला, chaat masala, chat masala",
    "sambar powder": "सांभर मसाला, sambar masala, sambar powder",
    "kitchen king masala": "किचन किंग, kitchen king",
    "ice": "बर्फ, baraf, ice",
    "jaggery syrup": "गुड़ का शरबत, gud ka sharbat",
    "sugar syrup": "चाशनी, chashni, sugar syrup",
    "dough": "आटा गूंथा, गुंथा आटा, dough",
    "batter": "घोल, ghol, batter",
    "tadka": "तड़का, तड़के, छौंक, बघार, tadka, tadke, chhaunk, baghaar",
    "pakoda": "पकोड़े, pakode, pakoda",
})

# her word -> English name, built once
_LOOKUP: dict[frozenset[str], str] = {}
for _english, _phrases in INGREDIENTS.items():
    for _phrase in _phrases:
        _LOOKUP.setdefault(_phrase, _english)


def name_keys(her_name: str) -> frozenset[str]:
    """Comparable words of a name, without "ka, ke, ki" (so "chawal ka aata" is "chawal aata")."""
    return frozenset(match_key(word) for word in her_name.split()) - KA - {""}


def english_for(her_name: str) -> str | None:
    """The English name of her ingredient, or None. Every word of hers must be accounted for: the entry
    itself, or a word that never names food ("chhoti", "saara"). "Nimbu ka achaar" is not lemon."""
    keys = name_keys(her_name)
    return _LOOKUP.get(keys) or _LOOKUP.get(keys - words.FUNCTION_WORDS)


def is_entry(her_name: str) -> bool:
    """Whether the table has the whole name, every word of it: "garam paani", and not "chhote aloo"."""
    return name_keys(her_name) in _LOOKUP


# Her unit -> (one, many). A katori stays "katori": it is her own measure.
UNITS: dict[str, tuple[str, str]] = {
    "katori": ("katori", "katori"), "katora": ("katora", "katora"),
    "spoon": ("spoon", "spoons"), "glass": ("glass", "glasses"), "ladle": ("ladle", "ladles"),
    "pinch": ("pinch", "pinches"), "handful": ("handful", "handfuls"), "drop": ("drop", "drops"),
    "gram": ("gram", "grams"), "kilo": ("kilo", "kilos"), "ml": ("ml", "ml"),
    "litre": ("litre", "litres"), "cup": ("cup", "cups"), "paav": ("paav", "paav"),
    "packet": ("packet", "packets"), "minute": ("minute", "minutes"), "hour": ("hour", "hours"),
    "second": ("second", "seconds"), "day": ("day", "days"), "night": ("night", "nights"),
    "whistle": ("whistle", "whistles"), "boil": ("boil", "boils"), "times": ("time", "times"),
    "people": ("person", "people"), "inch": ("inch", "inches"), "degree": ("degree", "degrees"),
}
SIZE_WORDS = {"small": "small", "big": "big", "tea": "tea"}
FILL_WORDS = {"heaped": "heaped", "half": "half full", "level": "level"}

# Cooking verbs. Her stem (a match key prefix of a verb word) -> every English form a sentence may
# use for it, a slash between two different words for the same thing. A step may use only the verbs of its own action words (checker/translation.py).
_VERBS = {
    "add": ("add adds added adding / put putting / pour pouring", "डाल daal dal ऐड add"),
    "sprinkle": ("sprinkle sprinkled sprinkling / scatter", "छिड़क chhidak"),
    "squeeze": ("squeeze squeezed squeezing", "निचोड़ nichod"),
    "mix": ("mix mixed mixing / combine combined / stir stirred stirring", "मिला mila मिक्स mix"),
    "stir": ("stir stirred stirring / mix", "हिला hila चला chala stir"),
    "fry": ("fry fried frying", "तल tal फ्राई fry"),
    "saute": ("saute sauteed sauteing / fry fried frying / roast roasted roasting", "भून भुन bhoon bhun"),
    "roast": ("roast roasted roasting / toast toasted toasting", "सेक सेंक sek roast"),
    "boil": ("boil boiled boiling", "उबाल उबल ubaal ubal boil बॉयल"),
    "cook": ("cook cooked cooking", "पका पक paka pak cook"),
    "cool": ("cool cooled cooling", "ठंडा ठंडी ठंडे thanda thandi thande"),
    "melt": ("melt melted melting", "पिघल pighal"),
    "soften": ("soften softened softening", "गल gal गला gala"),
    "cover": ("cover covered covering", "ढक ढंक dhak"),
    "flip": ("flip flipped flipping / turn turned turning", "पलट palat"),
    "temper": ("temper tempered tempering", "छौंक chhaunk chhonk"),
    "apply": ("apply applied applying", "लगा laga"),
    "chop": ("chop chopped chopping / cut cutting / slice sliced", "काट kaat chop चॉप cut कट"),
    "grind": ("grind ground grinding / blend blended blending", "पीस pees पिस pis"),
    "soak": ("soak soaked soaking", "भिगो bhigo soak भीग"),
    "peel": ("peel peeled peeling", "छील chheel peel छिल"),
    "wash": ("wash washed washing / rinse rinsed rinsing", "धो dho wash धुल"),
    "grate": ("grate grated grating", "कद्दूकस kaddukas grate घिस ghis"),
    "crush": ("crush crushed crushing / pound", "कूट koot मसल masal"),
    "knead": ("knead kneaded kneading", "गूंथ गूंध goondh gundh"),
    "roll": ("roll rolled rolling", "बेल bel"),
    "mash": ("mash mashed mashing", "मैश mash"),
    "chop_fine": ("chop chopped chopping / cut cutting", "कतर katar"),
    "garnish": ("garnish garnished garnishing / decorate", "सजा saja गार्निश garnish"),
    "serve": ("serve served serving", "परोस paros सर्व serve"),
    "keep": ("keep kept keeping / set / leave", "रख rakh"),
    "take": ("take took taking", "ले le lo लीज lij"),
    "heat": ("heat heated heating / warm", "गरम garam गर्म garm"),
    "switch": ("switch switched / turn turned", "बंद band"),
    "lower": ("lower lowered / reduce reduced / turn", "कम kam"),
    "make": ("make made making", "बना bana"),
    "check": ("check checked checking / taste tasted tasting", "चख chakh देख dekh"),
    "wait": ("wait waiting", "रुक ruk"),
    "remove": ("remove removed removing / take", "निकाल nikal"),
    "strain": ("strain strained straining", "छान chhan"),
    "fold": ("fold folded folding", "फोल्ड fold"),
    "spread": ("spread spreading", "फैला phaila"),
    "pat": ("pat / shape shaped shaping", "थाप thaap"),
    "fill": ("fill filled filling / stuff stuffed", "भर bhar"),
    "dip": ("dip dipped dipping", "डुबो dubo"),
    "press": ("press pressed pressing", "दबा daba"),
    "reduce": ("reduce reduced reducing / simmer simmered simmering", "सिम sim"),
    "steam": ("steam steamed steaming", "भाप bhaap"),
    "burn": ("burn burnt burning", "जल jal"),
    "release": ("release releases released / leave leaves", "छोड़ chhod chod"),
    "come": ("come comes coming", "आ aa"),
    "become": ("become becomes becoming", "हो ho हुआ hua"),
    "turn": ("turn turns turned", "बदल badal"),
    "get": ("get gets getting", "मिल mil"),
    "give": ("give giving", "दे de do दो"),
    "go": ("go goes going gone", "जा ja जाए jaye"),
}


def _synonyms(forms: str) -> tuple[frozenset[str], ...]:
    return tuple(frozenset(word.split()) for word in forms.split("/"))


VERB_SYNONYMS = {name: _synonyms(forms) for name, (forms, _) in _VERBS.items()}
VERB_TO_SAY = {name: forms.split()[0] for name, (forms, _) in _VERBS.items()}  # "take", never "took"
VERBS = {name: (frozenset().union(*VERB_SYNONYMS[name]), tuple(match_key(stem) for stem in stems.split()))
         for name, (forms, stems) in _VERBS.items()}


def verb_names(her_word: str) -> set[str]:
    """The verb entries her word is: a stem and then nothing, or an ending of her verbs. So "dalo" is
    add, and "dalchini" (cinnamon) is not."""
    key = match_key(her_word)
    if key in words.NOT_VERBS:
        return set()
    endings = words.ENDINGS | words.PARTICIPLE_ENDINGS | {""}
    return {name for name, (_, stems) in VERBS.items()
            if any(key.startswith(stem) and key[len(stem):] in endings for stem in stems)}


# "Uble hue chane" are boiled already: only these forms may say how an ingredient comes, and only right
# before its name. "Boil the chickpeas" would be a step she never did
_NOT_IN_ED = frozenset({"cut", "ground"})
PARTICIPLES = {name: tuple(form for form in forms.split() if form.endswith("ed") or form in _NOT_IN_ED)
               for name, (forms, _) in _VERBS.items()}

# Helper verbs ("daal do", "bhoon lo", "ho jaaye"): they count only when she said no other verb
LIGHT_VERBS = frozenset({"take", "give", "go", "come", "become", "get", "keep", "make"})

# Cues and textures: her stem -> English phrase. The five evidence levels stay as they are.
CUES = {
    "sunehr": "golden", "sunahr": "golden", "golden": "golden", "गोल्डन": "golden",
    "brown": "brown", "ब्राउन": "brown", "भूर": "brown", "लाल": "red", "laal": "red",
    "गुलाबी": "pink", "gulabi": "pink", "पारदर्शी": "transparent", "transparent": "transparent",
    "गाढ़": "thick", "gaadh": "thick", "पतला": "thin", "patla": "thin", "chamak": "shiny",
    "khushboo": "aroma", "खुशबू": "aroma", "mehak": "aroma", "महक": "aroma", "smell": "aroma",
    "naram": "soft", "नरम": "soft", "mulayam": "soft", "मुलायम": "soft", "soft": "soft",
    "कुरकुरा": "crisp", "kurkura": "crisp", "खस्ता": "crisp", "khasta": "crisp",
    "चिकना": "smooth", "chikna": "smooth", "smooth": "smooth",
    "फूला": "fluffy", "phoola": "fluffy", "fluffy": "fluffy",
    "chatak": "crackle", "चटक": "crackle", "aawaz": "sound", "आवाज़": "sound",
    "ubaal": "boil", "उबाल": "boil", "bhaap": "steam", "भाप": "steam",
    "kachchi": "raw", "कच्ची": "raw", "kachcha": "raw", "कच्चा": "raw",
    "oil": "oil", "तेल": "oil", "tel": "oil", "सीटी": "whistle", "seeti": "whistle",
    "halk": "light", "हल्क": "light",
    "सुनहर": "golden", "स्वाद": "taste", "swaad": "taste", "अनुसार": "taste",
    "anusaar": "taste", "taste": "taste",
}
_CUE_FORMS = {
    "taste": "taste tasting tasted", "crackle": "crackle crackles crackling / sputter / splutter",
    "boil": "boil boils boiling boiled", "steam": "steam steams steaming", "soft": "soft softens softened",
    "aroma": "aroma / smell / fragrance fragrant", "thick": "thick thickens thickened",
    "raw": "raw / uncooked", "light": "light lightly", "whistle": "whistle whistles",
    "sound": "sound / hear heard", "shiny": "shiny shines / glossy",
}
TASTE_CUE = "taste"  # "swaad anusaar"
CUE_SYNONYMS = {english: _synonyms(_CUE_FORMS.get(english, english)) for english in set(CUES.values())}
CUE_FORMS = {english: frozenset().union(*forms) for english, forms in CUE_SYNONYMS.items()}



def cue_english(her_word: str) -> str | None:
    """The English name of a cue word of hers."""
    key = match_key(her_word)
    for stem, english in CUES.items():
        stem_key = match_key(stem)
        if key == stem_key or len(stem_key) >= 3 and key.startswith(stem_key):
            return english
    return None


# How she says no. "Na" is left out: "daal do na" asks for it, so a step with a lone "na" is never
# written by a model. "Jab tak sunehra na ho" is "until golden", and holds no "not" at all.
HER_NEGATIONS = words.NEGATION - {match_key("na"), match_key("ना"), match_key("न")}
HER_NA = words.NEGATION - HER_NEGATIONS
UNTIL_JAB, UNTIL_TAK, HEAT_SOURCES = words.JAB, words.TAK, words.HEAT_SOURCES
ENGLISH_NEGATIONS = frozenset(["not", "never", "no", "without", "nor"])


# She leaves it to liking. Any other "agar" is read word by word (english_details.condition_in)
LIKING = words.LIKING | words.WISHES | words.OPTIONAL_WORDS
ONLY_IF = words.IF | LIKING
IF_YOU_LIKE = "if you like"
ENGLISH_CONDITIONS = frozenset({"if", "optional", "unless", "until", "till", "when", "while", "whenever",
                                "after", "later", "before", "first", "once"})
# What a condition can be about, besides the foods of INGREDIENTS
CONDITION_NOUNS = {english: _her(hers) for english, hers in {
    "raita": "रायता रायते raita raite", "gravy": "ग्रेवी gravy", "sabzi": "सब्ज़ी sabzi sabji",
    "chutney": "चटनी chatni chutney", "curry": "करी curry", "masala": "मसाला मसाले masala masale",
}.items()}
# How it is: English word, her words, and whether one sees it ("looks") or not ("seems")
CONDITION_ADJECTIVES = (
    ("thick", _her("गाढ़ा गाढ़ी गाढ़े gaadha gaadhi gaadhe gadha gadhi"), True),
    ("thin", _her("पतला पतली पतले patla patli patle"), True),
    ("dry", _her("सूखा सूखी सूखे sookha sookhi sukha sukhi"), True),
    ("low", _her("कम kam"), False), ("sour", _her("खट्टा खट्टी खट्टे khatta khatti khatte"), False),
    ("sweet", _her("मीठा मीठी मीठे meetha meethi meethe"), False),
    ("spicy", _her("तीखा तीखी तीखे teekha teekhi teekhe"), False),
    ("bitter", _her("कड़वा कड़वी कड़वे kadwa kadwi kadwe"), False),
    ("hard", _her("सख्त sakht"), False), ("raw", _her("कच्चा कच्ची कच्चे kachcha kachchi kachche"), False),
)
TOO = _her("बहुत ज़्यादा ज्यादा bahut zyada jyada")
A_LITTLE = _her("थोड़ा थोड़ी थोड़े thoda thodi thode")
SEEMS = words.SEEMS | _her("लगता लगती लगते lagta lagti lagte")
GOING_ON = _her("रहा रही रहे raha rahi rahe")

COOKWARE = (
    (_her("कढ़ाई कड़ाही कढ़ाही kadhai kadai karahi"), ("kadhai", "pan")),
    (_her("पैन pan"), ("pan",)), (_her("तवा तवे tawa tawe"), ("tawa",)),
    (_her("कुकर cooker"), ("pressure cooker", "cooker")),
    (_her("पतीला पतीले भगोना बर्तन patila patile bhagona bartan"), ("pot",)),
    (_her("बाउल bowl"), ("bowl",)), (_her("ढक्कन dhakkan"), ("lid",)),
)
# Time words, cookware, place and repetition: allowed only when she said it, because each is a fact about
# her cooking. Each row is one thing, and a sentence uses one of its English names, never two. A name of
# several words is a fixed phrase: "pressure" alone means nothing she said
SAID_WORDS = (
    (words.TAK, ("until", "till")), (words.JAB, ("when", "while")),
    (_her("बाद baad"), ("after", "later")), (words.EARLIER, ("before", "first")),
    *COOKWARE,
    (words.HEAT_SOURCES, ("heat", "flame", "gas", "stove")),
    (words.READY, ("ready",)), (_her("ऊपर upar oopar"), ("on top", "over the top", "top", "over")),
    (_her("साथ saath"), ("together",)),
    (_her("भी bhi"), ("also", "too")), (_her("दोबारा दुबारा dobara dubara"), ("again",)),
)
# The same for two words of hers side by side
SAID_PAIRS = (
    (tuple(_her(word) for word in ("तड़का तड़के tadka tadke", "पान पैन pan paan")), ("tadka pan",)),
    (tuple(_her(word) for word in ("फिर phir fir", "से se")), ("again",)),
)
# "Kadhai ya pan": both choices and the "or" between them must be said (english_details.choices_in)
OR_HERS, OR = numbers.YA, "or"
OR_ELSE = _her("फिर phir fir")  # "ghee ya phir tel"
AND_OR_MORE = _her("और aur")  # "namak aur daalo" is more salt, "namak aur haldi" is not
REPETITION = frozenset({"again", "more", "also", "another", "too", "extra", "additional", "further"})

# "Chatakne dijiye": the only places where "let" and "it" may stand
LET_IT = "let it "
ONLY_IN_A_PHRASE = frozenset({"let", "it", "wait", "pressure"})
LET_CUES = {"crackle": "let it crackle", "boil": "let it come to a boil"}
LET_VERBS = frozenset({"cook", "boil", "melt", "soften", "cool", "soak", "reduce", "steam"})
COMES = _her("आने लगने aane lagne")  # "do seeti aane do"
LET_UNITS = {"whistle": "wait for", "boil": "let it come to"}

# How much, how big, how hot, in what way. When she said one, its English must be in the sentence.
# her words -> (before a thing, beside a verb). None: what it means there is not clear, so her own
# sentence is shown. Words about the flame are in HEAT_LEVELS
QUALIFIERS = (
    (_her("छोटा छोटी छोटे chhota chhoti chhote chota choti chote"), ("small",), None),
    (_her("बड़ा बड़ी बड़े bada badi bade"), ("big", "large"), None),
    (_her("ठंडा ठंडी ठंडे thanda thandi thande"), ("cold",), None),
    (_her("गरम गर्म garam garm"), ("hot",), None), (_her("गुनगुना गुनगुने gunguna gungune"), ("lukewarm",), None),
    (_her("हल्का हल्की हल्के halka halki halke"), None, ("lightly", "gently")),
    (A_LITTLE, ("a little",), ("a little",)),
    (_her("बारीक bareek barik"), ("fine",), ("finely",)),
    (_her("लंबा लंबे लंबी lamba lambe lambi"), ("long",), ("lengthwise",)),
    (_her("पतला पतली पतले patla patli patle"), ("thin",), ("thinly",)),
    (_her("मोटा मोटी मोटे mota moti mote"), ("thick",), ("thickly",)),
    (_her("धीरे dheere dhire"), None, ("slowly",)),
    (words.OVERNIGHT, None, ("overnight",)),
    (_her("मध्यम मीडियम madhyam medium तेज़ तेज tez धीमी धीमा धीमे dheemi dhimi dheema dhima dheeme"), None, None),
)
SORT_OF = _her("सा सी से sa si se")  # "halka sa", "thoda sa"
CHANGES = words.HO | words.KAR  # "garam karo", "thanda hone do": a verb, not how something is
# "Nimbu jitni imli": how big, said by a lemon
LEMON_SIZED = (_her("नींबू नीबू निम्बू nimbu neembu"), _her("जितना जितनी जितने jitna jitni jitne"))

# Said about the gas or the flame. These must stay: "low heat" is part of how she cooks it
HEAT_LEVELS = (
    (_her("धीमी धीमा धीमे हल्की कम dheemi dhimi dheema dhima halki kam low slow sim"), "low"),
    (_her("मध्यम मीडियम madhyam medium"), "medium"), (_her("तेज़ तेज tez high"), "high"), (_her("बंद band"), "off"),
)
# "Gas band karo" turns it off. "Cooker band karo" closes it, and "khushboo band ho jaati hai" keeps it in
BAND = _her("बंद band")
COVERS = _her("कुकर cooker ढक्कन dhakkan")
MUST_STAY = frozenset({"lid"})  # of SAID_WORDS: without it, it is another step

# "Thodi der", "itna", "aise": what she means is in the video, so her sentence is shown, never a rewording
ONLY_HER_WORDS_WILL_DO = numbers.DER | words.GESTURE_AMOUNTS | words.AISE

# Words inside her cue words that only join the cue to the verb ("hone tak", "ho jaaye"): never quoted
CUE_SKIPPED = (words.FUNCTION_WORDS | words.TEXTURE_VERBS | words.TAK | words.HO | words.DONE_AFTER_HO
               | words.COPULA | words.AUX | words.LIKE | words.AISE | words.MAY_IT_GO | words.TOH
               | words.TAB | words.JAB | words.STARTS | words.SHOULD
               | words.KAR | words.TAKE | words.GIVE_WORDS | words.NUMBER_WORDS | words.NEGATION | words.IF
               | words.LIKING | words.OPTIONAL_WORDS | words.WISHES | words.HEAT_SOURCES)

# Words that carry no fact at all. Nothing about how much, how, where, when or whether: "a little",
# "slowly", "in a bowl" and "may" would each add something she did not say. "It" stands only in the fixed
# phrases of LET_IT: anywhere else it could mean another thing than hers.
GLUE_WORDS = frozenset(["a", "an", "the", "and", "then", "with", "into", "in", "on", "onto", "to", "of", "for", "from", "at", "by", "its", "this", "that", "these", "those", "them", "they", "her", "she", "you", "your", "is", "are", "be", "do", "does", "now", "next"])
# English number words and the value each stands for. Only a number she said may appear
# (checker/translation.py), whether written as digits or as one of these words.
NUMBER_WORDS_ENGLISH = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "hundred": 100, "half": "1/2",
    "quarter": "1/4", "once": 1, "twice": 2, "single": 1, "double": 2, "pair": 2, "couple": 2,
}
