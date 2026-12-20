"""Every question the cook sees, in everyday Hindi and Hinglish (approved 2026-12-19).

Hindi is shown by default and both are stored. Her own words fill the { } places, exactly
as they were heard, in both versions. Nothing here names a rule, a segment or a pan letter:
the reason a question is asked goes into Issue.log_detail, for logs only.

Change no wording without the user's approval.
"""

from andaaz.contracts import Button
from andaaz.text import match_key

HEARD_BADLY = ("ठीक से सुनाई नहीं दिया।", "Theek se sunai nahi diya.")
SMALL_BUT_IMPORTANT = ("छोटी बात, पर ज़रूरी।", "Chhoti baat, par zaroori.")

# question type, or "type/variant" where one type asks in several ways: (Hindi, Hinglish)
WORDING = {
    "misheard_amount": (
        f"{HEARD_BADLY[0]} {{thing}}: कितनी मात्रा थी?",
        f"{HEARD_BADLY[1]} {{thing}}: kitni matra thi?"),
    "misheard_amount/guess": (
        f'{HEARD_BADLY[0]} क्या आपने "{{guess}}" कहा था?',
        f'{HEARD_BADLY[1]} Kya aapne "{{guess}}" kaha tha?'),
    "unclear_amount": (
        '"{amount}": यह समझ नहीं आया। कितनी मात्रा थी?',
        '"{amount}": yeh samajh nahi aaya. Kitni matra thi?'),
    "low_confidence_amount": (
        'क्या आपने "{amount}" ही कहा था?', 'Kya aapne "{amount}" hi kaha tha?'),
    "low_confidence_mix_up": (
        '"{word}" ठीक से सुनाई नहीं दिया। आपने क्या कहा था?',
        '"{word}" theek se sunai nahi diya. Aapne kya kaha tha?'),
    "labeller_unsure": (
        '"{her_words}": इसका क्या मतलब था?', '"{her_words}": iska kya matlab tha?'),
    "amount_shared": (
        '"{amount}": हर चीज़ की अलग-अलग, या सब मिलाकर?',
        '"{amount}": har cheez ki alag-alag, ya sab milakar?'),
    "cue_has_a_step": (
        '"{her_words}": यह किस स्टेप के लिए था?', '"{her_words}": yeh kis step ke liye tha?'),
    "correction_target": (
        '"{her_words}": यहाँ क्या बदलना था?', '"{her_words}": yahan kya badalna tha?'),
    "correction_target/which_amount": (
        'आपने बाद में "{amount}" कहा। यह किस चीज़ की मात्रा है?',
        'Aapne baad mein "{amount}" kaha. Yeh kis cheez ki matra hai?'),
    "correction_target/size_or_amount": (
        '"{her_words}": यह बर्तन का नाप था, या रेसिपी की मात्रा?',
        '"{her_words}": yeh bartan ka naap tha, ya recipe ki matra?'),
    "sensitive_amount": (
        f"{SMALL_BUT_IMPORTANT[0]} {{thing}}: कितनी मात्रा?",
        f"{SMALL_BUT_IMPORTANT[1]} {{thing}}: kitni matra?"),
    "sensitive_amount/pinch": (
        f'{SMALL_BUT_IMPORTANT[0]} "{{amount}} {{thing}}": छोटी चुटकी या पूरी चुटकी?',
        f'{SMALL_BUT_IMPORTANT[1]} "{{amount}} {{thing}}": chhoti chutki ya poori chutki?'),
    "sensitive_amount/amount": (
        f'{SMALL_BUT_IMPORTANT[0]} "{{amount}} {{thing}}": इतना ही?',
        f'{SMALL_BUT_IMPORTANT[1]} "{{amount}} {{thing}}": itna hi?'),
    # When Transcribe was also unsure of the amount. Never as if she had made a mistake
    "sensitive_amount/unsure": (
        "एक बात फिर से पूछनी है। '{amount} {thing}': क्या आपने इतना ही कहा था?",
        "Ek baat phir se poochhni hai. '{amount} {thing}': kya aapne itna hi kaha tha?"),
    "aise_needs_an_answer": (
        'आपने "{her_words}" कहा। कैसा होना चाहिए?',
        'Aapne "{her_words}" kaha. Kaisa hona chahiye?'),
    "move_needs_answer": (
        "{thing}: इसे कब डालना था?", "{thing}: ise kab daalna tha?"),
    "move_needs_answer/after_step": (
        '{thing}: इसे "{step}" के बाद डालना था, या यहीं ठीक है?',
        '{thing}: ise "{step}" ke baad daalna tha, ya yahin theek hai?'),
    "forgot_where": ("{thing}: इसे कब डालना था?", "{thing}: ise kab daalna tha?"),
    "when_added": ("{thing}: इसे कब डाला था?", "{thing}: ise kab daala tha?"),
    "recap_only": ("{thing}: इसे कब डाला था?", "{thing}: ise kab daala tha?"),
    "prep_never_added": ("{thing}: क्या इसे डाला था? कब?", "{thing}: kya ise daala tha? Kab?"),
    "promise_kept": (
        "{thing}: क्या इसे बाद में डाला था?", "{thing}: kya ise baad mein daala tha?"),
    "which_pan": (
        "{thing}: इसे किस बर्तन में डाला था?", "{thing}: ise kis bartan mein daala tha?"),
    "transfer_source": ("{thing}: यह किस बर्तन से आया?", "{thing}: yeh kis bartan se aaya?"),
    "pan_left_over": (
        "{pan} में जो था{contents}, उसका क्या किया?",
        "{pan} mein jo tha{contents}, uska kya kiya?"),
    # She never named this pan, so it is "the pan" of her own sentence
    "pan_left_over/unnamed": (
        'आपने "{step}" कहा। उस बर्तन में जो था{contents}, उसका क्या किया?',
        'Aapne "{step}" kaha. Us bartan mein jo tha{contents}, uska kya kiya?'),
    "role_mismatch": (
        "{pan}: यह गार्निश के लिए है, या पकाते समय डालना है?",
        "{pan}: yeh garnish ke liye hai, ya pakaate samay daalna hai?"),
    "too_many_pans": (
        "इस रेसिपी में {count} बर्तन हैं। क्या हर स्टेप सही बर्तन में है?",
        "Is recipe mein {count} bartan hain. Kya har step sahi bartan mein hai?"),
    # A pan is unnamed or uncertain, so no count is shown
    "too_many_pans/uncertain": (
        "क्या हर स्टेप सही बर्तन में है?", "Kya har step sahi bartan mein hai?"),
    "done_not_shown": (
        '"{her_words}": यह कब तैयार हुआ था?', '"{her_words}": yeh kab taiyaar hua tha?'),
    "fill_not_said": (
        '"{amount}": किनारे तक बराबर, या ऊपर तक ढेर लगाकर?',
        '"{amount}": kinaare tak barabar, ya oopar tak dher lagakar?'),
    "same_fill_as_her_size": (
        # Both the same utensil and the same fill: her yes narrows the grams, so it must say both
        '"{amount}": {in_this_utensil}, उतना ही भरकर जितने में {grams} ग्राम आता है?',
        '"{amount}": {in_this_utensil}, utna hi bharkar jitne mein {grams} gram aata hai?'),
    "size_needs_a_food": (
        'आपने "{her_words}" कहा। यह किस चीज़ का वज़न है?',
        'Aapne "{her_words}" kaha. Yeh kis cheez ka wazan hai?'),
    "size_food_never_added": (
        '"{her_words}": क्या इसे डाला भी था, या सिर्फ़ नाप बताया था?',
        '"{her_words}": kya ise daala bhi tha, ya sirf naap bataya tha?'),
    "servings_not_clear": (
        'आपने "{her_words}" कहा। रेसिपी कितने लोगों के लिए लिखें?',
        'Aapne "{her_words}" kaha. Recipe kitne logon ke liye likhein?'),
    # Which of her utensils, when her kitchen set has several of that kind (approved 2026-12-20)
    "which_utensil": (
        '"{amount}": यह किस बर्तन से नापा था?', '"{amount}": yeh kis bartan se naapa tha?'),
    # The same, when her hand was measured in the video but left a doubt. WAITING FOR APPROVAL
    # (S15 gate 2): no recipe has such a measurement before S14, so she cannot see these yet
    "which_utensil/nearest": (
        '"{amount}": वीडियो में यह बर्तन "{guess}" जितना बड़ा लग रहा है, पर पक्का नहीं। किससे नापा था?',
        ('"{amount}": video mein yeh bartan "{guess}" jitna bada lag raha hai, par pakka '
         'nahi. Kisse naapa tha?')),
    "which_utensil/none_fits": (
        '"{amount}": वीडियो में यह बर्तन आपके बताए बर्तनों से अलग नाप का लग रहा है। किससे नापा था?',
        ('"{amount}": video mein yeh bartan aapke bataye bartanon se alag naap ka lag raha hai. '
         'Kisse naapa tha?')),
    "which_utensil/check": (
        'एक बात पक्की करनी है। "{amount}": यह किस बर्तन से नापा था?',
        'Ek baat pakki karni hai. "{amount}": yeh kis bartan se naapa tha?'),
    # Cook's tips: fixed kinds, at most 3 a recipe, always skippable (approved 2026-12-20)
    "tip_how_long": (
        '"{her_words}": इसमें आम तौर पर कितना समय लगता है?',
        '"{her_words}": ismein aam taur par kitna samay lagta hai?'),
    "tip_how_much": (
        "{thing}: आम तौर पर कितनी मात्रा डालते हैं?",
        "{thing}: aam taur par kitni matra daalte hain?"),
    "title_not_clear": ("इस रेसिपी का नाम क्या रखें?", "Is recipe ka naam kya rakhein?"),
}

# The value code stores for an answer: what she reads on the button
BUTTONS = {
    "haan": ("हाँ", "Haan"),
    "nahi": ("नहीं", "Nahi"),
    "haan, yahi kaha tha": ("हाँ, यही कहा था", "Haan, yahi kaha tha"),
    "nahi, kuchh aur kaha tha": ("नहीं, कुछ और कहा था", "Nahi, kuchh aur kaha tha"),
    "yes": ("हाँ", "Haan"),
    "no": ("नहीं", "Nahi"),
    "haan, itna hi": ("हाँ, इतना ही", "Haan, itna hi"),
    "nahi, badlo": ("नहीं, बदलो", "Nahi, badlo"),
    "chhoti chutki (a few grains)": ("छोटी चुटकी (बस कुछ दाने)", "Chhoti chutki (bas kuchh daane)"),
    "poori chutki": ("पूरी चुटकी", "Poori chutki"),
    "level": ("किनारे तक बराबर", "Kinaare tak barabar"),
    "heaped": ("ऊपर तक ढेर लगाकर", "Oopar tak dher lagakar"),
    "soft": ("नरम", "Naram"),
    "crisp": ("कुरकुरा", "Kurkura"),
    "thick": ("गाढ़ा", "Gaadha"),
    "thin": ("पतला", "Patla"),
    "smooth": ("मुलायम (बिना गाँठ)", "Mulayam (bina gaanth)"),
    "skip": ("छोड़ें", "Chhodein"),
}
# The last button when her hand was measured. WAITING FOR APPROVAL, with the three texts above
ANOTHER_UTENSIL = ("कोई और बर्तन", "Koi aur bartan")
# "Yahin theek hai": only where the question is whether a step is in the right place
RIGHT_HERE = ("यहीं ठीक है", "Yahin theek hai")
ASKS_IF_PLACED_RIGHT = frozenset({"move_needs_answer"})

# Her utensil, by the word she said: (is it feminine, as a name, before "mein"), each in
# (Hindi, Hinglish). "Aapka yeh katora", but "aapke isi katore mein".
_UTENSILS = {
    "कटोरी कटोरियां कटोरियों katori katoriyan": (True, ("कटोरी", "katori"), ("कटोरी", "katori")),
    "कटोरा कटोरे katora katore": (False, ("कटोरा", "katora"), ("कटोरे", "katore")),
    "गिलास ग्लास glass gilaas": (False, ("गिलास", "gilaas"), ("गिलास", "gilaas")),
    "कप cup cups": (False, ("कप", "cup"), ("कप", "cup")),
    "चम्मच चमच चम्मचें स्पून chammach chamach spoon spoons": (
        False, ("चम्मच", "chammach"), ("चम्मच", "chammach")),
    "चमचा चमचे chamcha chamche": (False, ("चमचा", "chamcha"), ("चमचे", "chamche")),
    "करछी karchhi karchi": (True, ("करछी", "karchhi"), ("करछी", "karchhi")),
    "कड़छी kadchhi": (True, ("कड़छी", "kadchhi"), ("कड़छी", "kadchhi")),
    "कलछी kalchhi": (True, ("कलछी", "kalchhi"), ("कलछी", "kalchhi")),
}
UTENSILS = {match_key(word): forms for words, forms in _UTENSILS.items() for word in words.split()}


def this_utensil(her_word: str) -> tuple[str, str]:
    """ "Aapka yeh gilaas?", "aapki yeh katori?", beside its picture."""
    feminine, (hindi, hinglish), _ = UTENSILS[match_key(her_word)]
    return (f"{'आपकी' if feminine else 'आपका'} यह {hindi}?",
            f"{'Aapki' if feminine else 'Aapka'} yeh {hinglish}?")


def in_this_utensil(her_word: str) -> tuple[str, str]:
    """ "Aapke isi gilaas mein", "aapki isi katori mein". Asked on its own it takes a "?"."""
    feminine, _, (hindi, hinglish) = UTENSILS[match_key(her_word)]
    return (f"{'आपकी' if feminine else 'आपके'} इसी {hindi} में",
            f"{'Aapki' if feminine else 'Aapke'} isi {hinglish} mein")


def wording(kind: str, variant: str = "", **her) -> tuple[str, str]:
    """(Hindi, Hinglish). A value may be her words, or a (Hindi, Hinglish) pair. A type with
    no wording raises: an internal name must never reach her."""
    key = f"{kind}/{variant}" if variant else kind
    if key not in WORDING:
        raise KeyError(f"no approved wording for the question {key}")
    hindi, hinglish = (
        text.format(**{name: value[side] if isinstance(value, tuple) else value
                       for name, value in her.items()})
        for side, text in enumerate(WORDING[key]))
    return hindi, hinglish


def buttons_for(choices: tuple[str, ...]) -> tuple[Button, ...]:
    """Choices with a fixed wording. Steps, pans and names bring their own buttons."""
    return tuple(Button(choice, *BUTTONS[choice]) for choice in choices)
