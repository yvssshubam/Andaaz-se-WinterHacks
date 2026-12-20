"""Every question the cook sees, in plain English (approved 2026-12-20, docs/english-plan.md).

One text per question. Her own words fill the { } places, exactly as they were heard. Nothing
here names a rule, a segment or a pan letter: the reason a question is asked goes into
Issue.log_detail, for logs only. The English of {thing} is her word until the ingredient
table exists (S12d), then the English name with her word beside it.

Change no wording without the user's approval.
"""

from andaaz.contracts import Button
from andaaz.text import match_key

HEARD_BADLY = "We could not hear this clearly."
SMALL_BUT_IMPORTANT = "Small but important."

# question type, or "type/variant" where one type asks in several ways
WORDING = {
    "misheard_amount": f"{HEARD_BADLY} {{thing}}: how much was it?",
    "misheard_amount/guess": f'{HEARD_BADLY} Did you say "{{guess}}"?',
    "unclear_amount": '"{amount}": we did not understand this. How much was it?',
    "low_confidence_amount": 'Did you really say "{amount}"?',
    "low_confidence_mix_up": 'We could not hear "{word}" clearly. What did you say?',
    "labeller_unsure": '"{her_words}": what did this mean?',
    "amount_shared": '"{amount}": for each one separately, or for all of them together?',
    "cue_has_a_step": '"{her_words}": which step was this for?',
    "correction_target": '"{her_words}": what did you want to change here?',
    "correction_target/which_amount": 'You later said "{amount}". Which ingredient is this amount for?',
    "correction_target/size_or_amount":
        '"{her_words}": was this the size of the utensil, or the amount in the recipe?',
    "sensitive_amount": f"{SMALL_BUT_IMPORTANT} {{thing}}: how much?",
    "sensitive_amount/pinch": f'{SMALL_BUT_IMPORTANT} "{{amount}} {{thing}}": a small pinch or a full pinch?',
    "sensitive_amount/amount": f'{SMALL_BUT_IMPORTANT} "{{amount}} {{thing}}": just this much?',
    # When Transcribe was also unsure of the amount. Never as if she had made a mistake
    "sensitive_amount/unsure": 'One more check. "{amount} {thing}": is this what you said?',
    "aise_needs_an_answer": 'You said "{her_words}". What should it look like?',
    "move_needs_answer": "{thing}: when should this be added?",
    "move_needs_answer/after_step":
        '{thing}: should this be added after "{step}", or is it fine where it is?',
    "forgot_where": "{thing}: when should this have been added?",
    "when_added": "{thing}: when was this added?",
    "recap_only": "{thing}: when was this added?",
    "prep_never_added": "{thing}: was this added? When?",
    "promise_kept": "{thing}: was this added later?",
    "which_pan": "{thing}: which pan was this added to?",
    "transfer_source": "{thing}: which pan did this come from?",
    "pan_left_over": "What was in {pan}{contents}: what did you do with it?",
    # She never named this pan, so it is "the pan" of her own sentence
    "pan_left_over/unnamed":
        'You said "{step}". What did you do with what was in that pan{contents}?',
    "role_mismatch": "{pan}: is this a garnish, or added while cooking?",
    "too_many_pans": "This recipe has {count} pans. Is every step in the right pan?",
    # A pan is unnamed or uncertain, so no count is shown
    "too_many_pans/uncertain": "Is every step in the right pan?",
    "done_not_shown": '"{her_words}": when was this ready?',
    "fill_not_said": '"{amount}": level with the rim, or heaped up high?',
    # Both the same utensil and the same fill: her yes narrows the grams, so it must say both
    "same_fill_as_her_size": '"{amount}": {in_this_utensil}, filled the same as when it held {grams} g?',
    "size_needs_a_food": 'You said "{her_words}". What food is this the weight of?',
    "size_food_never_added": '"{her_words}": was this added, or only used to give a size?',
    "servings_not_clear": 'You said "{her_words}". How many people should the recipe say?',
    # Which of her utensils, when her kitchen set has several of that kind
    "which_utensil": '"{amount}": which utensil did you measure with?',
    # The same, when her hand was measured in the video but left a doubt. No recipe has such
    # a measurement before S14
    "which_utensil/nearest":
        '"{amount}": in the video this looks about as big as your "{guess}", but we are not sure. '
        "Which one did you use?",
    "which_utensil/none_fits":
        '"{amount}": in the video this looks a different size from the utensils you set up. '
        "Which one did you use?",
    "which_utensil/check": 'One thing to make sure of. "{amount}": which utensil did you measure with?',
    # Cook's tips: fixed kinds, at most 3 a recipe, always skippable
    "tip_how_long": '"{her_words}": how long does this usually take?',
    "tip_how_much": "{thing}: how much do people usually add?",
    "title_not_clear": "What should this recipe be called?",
}

# The value code stores for an answer: what she reads on the button
BUTTONS = {
    "haan": "Yes",
    "nahi": "No",
    "haan, yahi kaha tha": "Yes, that is what I said",
    "nahi, kuchh aur kaha tha": "No, I said something else",
    "yes": "Yes",
    "no": "No",
    "haan, itna hi": "Yes, just this much",
    "nahi, badlo": "No, change it",
    "chhoti chutki (a few grains)": "Small pinch (just a few grains)",
    "poori chutki": "Full pinch",
    "level": "Level with the rim",
    "heaped": "Heaped up high",
    "soft": "Soft",
    "crisp": "Crisp",
    "thick": "Thick",
    "thin": "Thin",
    "smooth": "Smooth (no lumps)",
    "skip": "Skip",
}
# The last button when her hand was measured
ANOTHER_UTENSIL = "A different utensil"
# "Fine where it is": only where the question is whether a step is in the right place
RIGHT_HERE = "Fine where it is"
ASKS_IF_PLACED_RIGHT = frozenset({"move_needs_answer"})

# Her utensil, by the word she said (Hindi or Latin letters), as it is named in English
_UTENSILS = {
    "कटोरी कटोरियां कटोरियों katori katoriyan": "katori",
    "कटोरा कटोरे katora katore": "katora (large bowl)",
    "गिलास ग्लास glass gilaas": "glass",
    "कप cup cups": "cup",
    "चम्मच चमच चम्मचें स्पून chammach chamach spoon spoons": "spoon (chammach)",
    "चमचा चमचे chamcha chamche": "spoon (chamcha)",
    "करछी karchhi karchi": "ladle (karchi)",
    "कड़छी kadchhi": "ladle (karchi)",
    "कलछी kalchhi": "ladle (karchi)",
}
UTENSILS = {match_key(word): name for words, name in _UTENSILS.items() for word in words.split()}


def this_utensil(her_word: str) -> str:
    """"Is this your glass?", asked beside its picture."""
    return f"Is this your {UTENSILS[match_key(her_word)]}?"


def in_this_utensil(her_word: str) -> str:
    """"in your glass". Asked on its own it takes a "?"."""
    return f"in your {UTENSILS[match_key(her_word)]}"


def wording(kind: str, variant: str = "", **her) -> str:
    """The English text. A type with no wording raises: an internal name must never reach her."""
    key = f"{kind}/{variant}" if variant else kind
    if key not in WORDING:
        raise KeyError(f"no approved wording for the question {key}")
    return WORDING[key].format(**her)


def buttons_for(choices: tuple[str, ...]) -> tuple[Button, ...]:
    """Choices with a fixed wording. Steps, pans and names bring their own buttons."""
    return tuple(Button(choice, BUTTONS[choice]) for choice in choices)
