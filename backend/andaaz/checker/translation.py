"""The proof that an English step sentence added nothing and lost nothing (docs/english-plan.md, section 3).

Plain code, no model, and strict on purpose. What the facts prove is struck out of the sentence: each
amount together with its own ingredient, each time, each name. Every word that is left must be a verb,
a cue or a place she said, or a glue word that carries no fact. So a number or a unit can never stand
anywhere but where she put it, and a word nobody thought of fails by itself. Her condition comes first,
word for word as code translated it. Each thing has one name in a sentence, never two ("gas flame"). A step whose meaning code
cannot settle ("daal do na", "itna") is never reworded at all.

A quotation may only hold her words that the facts name. Anything outside plain English letters,
digits and punctuation fails, so her script cannot carry something past the tables either.

What it cannot see: a true sentence in the wrong order ("fry, then add" for "add, then fry"), and a
verb over the wrong ingredient, except for an "add" that she did not say (_wrong_adds).
"""

import re
from dataclasses import dataclass

from andaaz.english import ADD, AmountFact, EnglishLine, StepFacts
from andaaz.rules import english_words as table

LONGEST_SENTENCE = 400
QUOTED = re.compile(r'"([^"]*)"')
PLAIN = re.compile(r"[a-z0-9 .,;:/()'\-]*")
TOKEN = re.compile(r"\d+(?:[./]\d+)*|[a-z]+(?:'[a-z]+)?")
INTO = re.compile(r"\b(?:to|in|into|on|onto|with)\s+(?:the\s+)?$")
# What may stand between "or" and the second choice: its article, amount and size
NOT_A_NEW_THING = r"(?:(?!and\b|then\b|with\b|or\b)[a-z0-9/]+\s+){0,6}?"
MORE = r"(?:more\s+)?"
STRUCK = " | "  # where something was proved. Nothing may be read across it


@dataclass(frozen=True)
class TranslationFailure:
    rule: str
    text: str = ""  # the word at fault


def _plural(words: str) -> str:
    return r"\s+".join(re.escape(word) for word in words.lower().split()) + "(?:s|es)?"


_FOOD_WORDS = frozenset(word + end for name in table.INGREDIENTS for word in name.lower().split()
                        for end in ("", "s", "es"))
_VERB_WORDS = frozenset(form for forms, _ in table.VERBS.values() for form in forms)
_UNIT_WORDS = frozenset(form for forms in table.UNITS.values() for form in forms)


def check_sentence(sentence: str, facts: StepFacts) -> list[TranslationFailure]:
    """No failures means the sentence may be shown."""
    text = _plain_quotes(sentence).strip()
    if facts.only_her_words:
        return [TranslationFailure("only_her_words_will_do", facts.only_her_words)]
    if not text:
        return [TranslationFailure("empty")]
    if len(text) > LONGEST_SENTENCE:
        return [TranslationFailure("too_long", str(len(text)))]
    quoted = [quote.strip() for quote in QUOTED.findall(text)]
    failures = [TranslationFailure("quote_not_hers", quote) for quote in quoted if quote not in facts.quotes]
    failures += [TranslationFailure("dropped_quote", quote) for quote in facts.quotes if quote not in quoted]
    places = {quote: f" quote{number} " for number, quote in enumerate(facts.quotes)}
    rest, condition_failures = _without_condition(QUOTED.sub(lambda match: places.get(match.group(1).strip(), STRUCK), text).lower(), facts.condition)
    failures += condition_failures
    if not PLAIN.fullmatch(rest.replace("|", " ")):
        failures.append(TranslationFailure("not_plain_english"))
    said = frozenset(TOKEN.findall(rest))
    rest, missing_choices = _strike_choices(rest, facts, places)
    failures += missing_choices
    failures += [*_wrong_adds(rest, facts, places), *_named_twice(rest, facts, places)]
    rest, missing = _strike_out(rest, facts, places)
    failures += [*missing, *_two_names_for_one_thing(rest, facts)]
    failures += [TranslationFailure("two_names_for_one_thing", phrase) for phrase in facts.may_phrases
                 if phrase in rest and phrase.removeprefix(table.LET_IT) in TOKEN.findall(rest.replace(phrase, ""))]
    failures += [TranslationFailure("dropped_phrase", phrase) for phrase in facts.must_phrases
                 if not re.search(rf"\b{phrase}\b", rest)]
    for phrase in (*facts.must_phrases, *facts.may_phrases, *_phrases(facts)):
        rest = re.sub(rf"\b{phrase}\b", STRUCK, rest)
    return [*failures, *_left_over(rest, facts), *_lost(said, facts)]


def proves(sentence: str, facts: StepFacts) -> bool:
    return not check_sentence(sentence, facts)


def retry_reason(failures: list[TranslationFailure]) -> str:
    """What the model is told on its one retry."""
    return "; ".join(f"{failure.rule}: {failure.text}" if failure.text else failure.rule
                     for failure in failures[:8])


def _plain_quotes(sentence: str) -> str:
    return sentence.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")


def _without_condition(rest: str, condition: str | None) -> tuple[str, list[TranslationFailure]]:
    """Her condition holds for the whole step only when the sentence starts with it."""
    if condition is None:
        return rest, []
    if rest.startswith(f"{condition},"):
        return rest[len(condition) + 1:], []
    rule = "condition_not_first" if condition in rest else "dropped_condition"
    return rest.replace(condition, STRUCK), [TranslationFailure(rule, condition)]


def _phrases(facts: StepFacts) -> list[str]:
    """Names of several words ("pressure cooker"): none of the words may stand alone unless it is a name too."""
    return sorted((name for names in facts.said for name in names if " " in name), key=len, reverse=True)


def _two_names_for_one_thing(rest: str, facts: StepFacts) -> list[TranslationFailure]:
    """ "Gas flame heat stove" for her one "gas". Two names are right only when she said two things."""
    things = [*(table.VERB_SYNONYMS[name] for name in facts.verb_names),
              *(table.CUE_SYNONYMS[name] for name in facts.cue_names),
              *(tuple(frozenset({name}) for name in names) for names in facts.said)]
    failures = []
    for index, thing in enumerate(things):
        elsewhere = frozenset(form for other in things[:index] + things[index + 1:] for names in other for form in names)
        text, used = rest, []
        for phrase in (name for other in things[:index] + things[index + 1:] for names in other
                       for name in names if " " in name):  # the "pan" of "tadka pan" is no kadhai
            text = re.sub(rf"\b{phrase}\b", STRUCK, text)
        for names in sorted(thing, key=lambda names: -max(map(len, names))):
            for form in sorted(names - elsewhere, key=len, reverse=True):
                text, found = re.subn(rf"\b{form}\b", STRUCK, text)
                if found and names not in used:
                    used.append(names)
        if len(used) > 1:
            failures.append(TranslationFailure("two_names_for_one_thing", " ".join(min(names, key=len) for names in used)))
    return failures


def _strike_qualifiers(rest: str, facts: StepFacts,
                       places: dict[str, str]) -> tuple[str, list[TranslationFailure]]:
    """ "Small" right before the kadhai, "lightly" anywhere. The word alone is taken out, so that
    "2 small potatoes" is still an amount with its ingredient."""
    missing = []
    names = {line.name: _name(line, places) for line in facts.lines}
    for qualifier in facts.qualifiers:
        things = "|".join(names.get(thing) or rf"\b{_plural(thing)}\b" for thing in qualifier.things)
        before = rf"\s+(?=(?:{things}))" if things else r"\b"
        rest, found = re.subn(rf"\b(?:{'|'.join(qualifier.english)}){before}", " ", rest, count=1)
        if not found:
            missing.append(TranslationFailure("dropped_qualifier", qualifier.text))
    return rest, missing


def _strike_out(rest: str, facts: StepFacts, places: dict[str, str]) -> tuple[str, list[TranslationFailure]]:
    rest, missing = _strike_qualifiers(rest, facts, places)
    # Longest names first, so "coconut milk" is never read as milk
    by_length = sorted(facts.lines, key=lambda line: -len(line.name))
    for line in by_length:
        quoted = places.get(line.her_amount or "")  # an amount code could not read, in her words
        if line.amount is None and quoted is None:
            continue
        amount = _amount(line.amount, line.more) if line.amount else quoted.strip()
        rest, found = re.subn(amount + r"\s+(?:of\s+)?(?:the\s+)?" + _name(line, places), STRUCK, rest, count=1)
        if not found:
            shown = line.amount.text if line.amount else f'"{line.her_amount}"'
            missing.append(TranslationFailure("dropped_amount", f"{shown} {line.name}"))
    for measure in facts.measures:
        rest, found = re.subn(_measure(measure), STRUCK, rest, count=1)
        if not found:
            missing.append(TranslationFailure("dropped_measure", measure.text))
    for line in by_length:
        rest, found = re.subn(_name(line, places), STRUCK, rest)
        if not found and not line.amount and line.her_amount not in places:
            missing.append(TranslationFailure("dropped_ingredient", line.name))
    for name in sorted(facts.mentioned, key=len, reverse=True):
        rest = re.sub(rf"\b{_plural(name)}\b", STRUCK, rest)
    for place in places.values():
        rest = rest.replace(place.strip(), STRUCK)
    return rest, missing


def _strike_choices(rest: str, facts: StepFacts,
                    places: dict[str, str]) -> tuple[str, list[TranslationFailure]]:
    """ "Small kadhai or tadka pan": her "ya" needs both choices with "or" between them, in either order.
    Each "or" that is proved is blanked, so one that joins anything else is left over and fails."""
    missing, proved = [], set()
    lines = {line.name: _name(line, places) for line in facts.lines}
    for choice in facts.choices:
        one, other = ("|".join(lines.get(name) or rf"\b{_plural(name)}\b" for name in names)
                      for names in (choice.one, choice.other))
        found = next((match for first, second in ((one, other), (other, one)) for match in re.finditer(
            rf"(?:{first})\s+(?P<or>or)\s+{NOT_A_NEW_THING}(?:{second})", rest)
            if match.start("or") not in proved), None)
        if found:
            proved.add(found.start("or"))
        else:
            missing.append(TranslationFailure("dropped_choice", f"{choice.one[0]} or {choice.other[0]}"))
    for start in proved:
        rest = f"{rest[:start]} ,{rest[start + len(table.OR):]}"
    return rest, missing


def _named_twice(rest: str, facts: StepFacts, places: dict[str, str]) -> list[TranslationFailure]:
    """ "Chop tomato and add 1 tomato" can be read as two tomatoes. A food stands once, or as often as her
    own words name it."""
    failures = []
    patterns = {line.name: rf"\b{_plural(line.name) if line.translated else places[line.name].strip()}\b"
                for line in facts.lines}
    patterns |= {name: rf"\b{_plural(name)}\b" for name in facts.mentioned}
    for name in sorted(patterns, key=len, reverse=True):  # "coconut milk" is not read again as milk
        rest, found = re.subn(patterns[name], STRUCK, rest)
        if found > (1 if name in facts.once else max(1, facts.named.count(name))):
            failures.append(TranslationFailure("named_twice", name))
    return failures


def _wrong_adds(rest: str, facts: StepFacts, places: dict[str, str]) -> list[TranslationFailure]:
    """ "Ek chutki hing" has no verb. "Add" is right for it only because the labeller's code marked that
    line, so the word must stand over that line, and, when she never said it, over no other food."""
    if not any(line.add_inferred for line in facts.lines):
        return []
    add_forms = table.VERBS[ADD][0]
    verbs = [(match.start(), match.group() in add_forms) for match in TOKEN.finditer(rest)
             if match.group() in _forms_of(facts.verb_names)]

    def is_added(position: int) -> bool:
        """Whether the last verb before this place is "add"."""
        return next((adds for start, adds in reversed(verbs) if start < position), False)

    failures = []
    foods = [(line.name, _name(line, places), line) for line in facts.lines]
    foods += [(name, rf"\b{_plural(name)}\b", None) for name in facts.mentioned]
    for name, pattern, line in sorted(foods, key=lambda food: -len(food[0])):
        found = [(match.start(), is_added(match.start())) for match in re.finditer(pattern, rest)]
        if line is not None and line.add_inferred:
            wrong = bool(found) and not found[0][1]
        elif facts.add_said:
            wrong = False
        else:  # "add the hing to the dal" puts nothing in but the hing
            wrong = any(adds and not (line is None and INTO.search(rest[:start])) for start, adds in found)
        if wrong:
            failures.append(TranslationFailure("add_not_marked", name))
        # Same length, so every place stays where it was, and "coconut milk" is not read again as milk
        rest = re.sub(pattern, lambda match: " " * len(match.group()), rest)
    return failures


def _name(line: EnglishLine, places: dict[str, str]) -> str:
    """With how it comes right before it: "boiled chickpeas" is one thing, and the boiling is no step."""
    name = _plural(line.name) if line.translated else places[line.name].strip()
    prep = "".join(rf"(?:{'|'.join(table.PARTICIPLES[verb])})\s+" for verb in line.prep)
    return rf"\b{MORE if line.more else ''}{prep}{name}\b"


def _measure(fact: AmountFact) -> str:
    """With its fixed phrase: "wait for 2 whistles", "let it come to a boil"."""
    amount = _amount(fact, fact.more) + r"\b" + (r"(?:\s+more\b)?" if fact.more else "")
    if fact.number == "1" and "boil" in fact.unit_forms:
        amount = rf"(?:{amount}|a\s+boil\b)"
    return rf"\b{fact.lead}\s+{amount}" if fact.lead else amount


def _amount(fact: AmountFact, more: bool = False) -> str:
    words = [word for word in (fact.fill, fact.size) if word]
    start = r"\s+".join(re.escape(part) for part in fact.number.split()) + (r"(?:\s+more)?" if more else "")
    start += "".join(r"\s+" + r"\s+".join(map(re.escape, word.split())) for word in words)
    unit = rf"\s+(?:{'|'.join(map(re.escape, fact.unit_forms))})" if fact.unit_forms else ""
    # Not the end of a longer number ("2 1/2"), nor of a range ("1 to 2")
    return rf"(?<![\d/.])(?<!\d )(?<!\d to )(?<!\d-){start}{unit}"


def _forms_of(verb_names: tuple[str, ...]) -> frozenset[str]:
    return frozenset(form for name in verb_names for form in table.VERBS[name][0])


def _left_over(rest: str, facts: StepFacts) -> list[TranslationFailure]:
    names = frozenset(name for row in facts.said for name in row if " " not in name) - {"more"}
    allowed = table.GLUE_WORDS | _forms_of(facts.verb_names) | names | frozenset(facts.heat) \
        | frozenset(form for name in facts.cue_names for form in table.CUE_FORMS[name])
    if table.LET_CUES["crackle"] in facts.must_phrases:
        allowed -= table.CUE_FORMS["crackle"]  # "add the cumin, crackle" says nothing a reader can follow
    failures = []
    for token in TOKEN.findall(rest):
        rule = _rule_broken(token, facts, allowed)
        if rule:
            failures.append(TranslationFailure(rule, token))
    return failures


def _rule_broken(token: str, facts: StepFacts, allowed: frozenset[str]) -> str | None:
    if token[0].isdigit():
        return "number_not_said"
    if token in table.NUMBER_WORDS_ENGLISH:
        return "number_word_not_said"
    if token in table.ENGLISH_NEGATIONS or token.endswith("n't"):
        return None if facts.negated else "negation_not_said"
    if token in allowed:
        return None
    if token in table.REPETITION:
        return "repetition_not_said"
    if token in table.ONLY_IN_A_PHRASE:
        return "only_in_a_fixed_phrase"
    if token in table.ENGLISH_CONDITIONS:
        return "condition_not_said"
    if token in _VERB_WORDS:
        return "verb_not_in_step"
    if token in _UNIT_WORDS:
        return "unit_not_said"
    return "other_ingredient" if token in _FOOD_WORDS else "unknown_word"


def _lost(said: frozenset[str], facts: StepFacts) -> list[TranslationFailure]:
    """What she said that the sentence left out, and that changes the cooking."""
    failures = [TranslationFailure("dropped_verb", name) for name in facts.verb_names
                if not said & table.VERBS[name][0]]
    failures += [TranslationFailure("dropped_cue", name) for name in facts.cue_names
                 if not said & table.CUE_FORMS[name]]
    failures += [TranslationFailure("dropped_word", names[0]) for names in facts.said
                 if set(names) & table.MUST_STAY and not said & set(names)]
    failures += [TranslationFailure("dropped_heat", level) for level in facts.heat if level not in said]
    if facts.negated and not any(word in table.ENGLISH_NEGATIONS or word.endswith("n't") for word in said):
        failures.append(TranslationFailure("dropped_negation"))
    return failures
