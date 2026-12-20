"""Rule-based labeller: the fallback while Bedrock is blocked (S05).

It reads fixed Hindi sentence patterns ("... hone tak", "jab tak ... na",
"tab tak", "pehle daalna tha", "baad mein", "toh humne daala", "sorry ...
nahi nahi"), action verbs (daalo, milao, bhuno, kaat lo) and the amounts the
number parser finds. Like the Bedrock labeller it only points at word
positions: it never retypes a word and never writes a number.

It is built to be right rather than complete. A segment it cannot place with
certainty gets no label at all, so the checker puts it on the "We didn't
understand" list with her words and the video moment. The answer also lists
every unplaced segment with its reason, for debugging.

Pans: a letter is given only when her words name the pan in that segment
("kukar mein"). "Isme" is kept as vessel words with no letter: which pan it
means is decided by S07 (words, thread, video), never by position alone.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from andaaz.contracts import ReadingStatus, Segment
from andaaz.findings import sentence_is_risky
from andaaz.numbers import is_taken_back, is_the_amount_taken_back, read_amounts
from andaaz.recipe_info import gives_recipe_info
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.rules.size_words import HOLDS, is_supposing
from andaaz.sizes import read_statement
from andaaz.text import match_key

LABELLER_NAME = "rules"
STATUS = "rules"

# Unparsed readings that are still an amount she said: they get a question, never a value
UNCLEAR_AMOUNT_REASONS = frozenset({
    "do_give_or_two", "number_missing_after_paune", "number_missing_after_saadhe",
    "numbers_do_not_combine", "unreadable_number", "one_more", "paav_weight_or_bread",
    "half_without_number", "number_of_packets_missing",
})
# Readings where the number names a bowl or a tool, or one span covers several amounts
UNSURE_READING_REASONS = frozenset({"container", "tool", "part_or_limit", "several_numbers_here"})
MOST_INGREDIENT_WORDS = 4
# Words a "hone tak" cue may start with, walking back from "hone"
CUE_WORD_CLASSES = frozenset({"content", "ho", "size", "state", "taste", "bare_verb"})
# Counted events that are cues, not amounts: "teen seeti", "ek ubaal"
EVENT_SENSES = {"whistle": "sound", "boil": "look"}
# When one action is joined to another by "ke", the first kind here names the pair
JOINED_KIND_ORDER = ("other", "take", "add", "garnish", "mix", "prep", "cook", "remove", "serve")
# Kinds of verb that put an ingredient into the dish
ADDING_KINDS = frozenset({"add", "mix", "garnish"})


class Unplaced(Exception):
    """This segment gets no label. The message is the reason."""


@dataclass
class _Group:
    """One verb with the helper words after it: "daal dete hain", "garam hone do"."""

    kind: str  # add, mix, garnish, prep, cook, serve, take, become, done, other
    positions: list[int]
    main: int  # position of the main verb
    ending: str = ""

    @property
    def last(self) -> int:
        return self.positions[-1]


@dataclass
class _Sentence:
    """One segment, with every word sorted into a class."""

    segment: Segment
    keys: list[str] = field(init=False)
    classes: dict[int, str] = field(init=False)
    amounts: list[tuple[int, ...]] = field(init=False)  # amount spans, in order
    numbers: list = field(init=False)  # parsed readings that are not ingredient amounts
    taken_back: list = field(init=False)  # "2.5 nahi": readings she says are not it
    unsure_reading: str | None = field(init=False)
    verb_info: dict[int, tuple[str, str]] = field(init=False)  # position -> (kind, ending)
    state_kinds: dict[int, str] = field(init=False)  # "garam karo", "tadka lagao": the action
    groups: list[_Group] = field(init=False)
    later_phrase: list[int] = field(init=False)  # "serve karte samay"
    condition: list[int] = field(init=False)  # "pasand ho to": an add left to taste or liking
    unknown_condition: bool = field(init=False)  # "zaroorat lage to": a condition not understood

    def __post_init__(self):
        self.keys = [match_key(word.text) for word in self.segment.words]
        self.classes, self.verb_info, self.state_kinds = {}, {}, {}
        self.amounts, self.numbers, self.unsure_reading = [], [], None
        self.taken_back = []
        self._read_numbers()
        self.condition, self.unknown_condition = self._read_condition()
        for position in self.condition:
            self.classes[position] = "condition"
        for position in self.positions:
            if position not in self.classes:
                self.classes[position] = self._word_class(position)
        self._mark_bare_participles()
        self.groups = self._verb_groups()
        self.later_phrase = self._serving_time()

    @property
    def positions(self) -> range:
        return range(1, len(self.keys) + 1)

    @property
    def number(self) -> int:
        return self.segment.number

    def key(self, position: int) -> str | None:
        if position is None or not 1 <= position <= len(self.keys):
            return None
        return self.keys[position - 1]

    def is_in(self, position: int, table) -> bool:
        return self.key(position) in table

    def where(self, *classes: str) -> list[int]:
        return [p for p in self.positions if self.classes[p] in classes]

    def has(self, *classes: str) -> bool:
        return bool(self.where(*classes))

    def where_key(self, table) -> list[int]:
        return [p for p in self.positions if self.key(p) in table]

    # Sorting her words

    def _read_numbers(self):
        said = [word.text for word in self.segment.words]
        for reading in read_amounts(said):
            if is_taken_back(said, reading):
                self.taken_back.append(reading)
                self.classes.update(dict.fromkeys(reading.positions, "taken_back"))
                continue
            if reading.reason in UNSURE_READING_REASONS:
                self.unsure_reading = reading.reason
            if reading.status is ReadingStatus.PARSED and reading.is_ingredient_amount:
                word_class = "amount"
                self.amounts.append(reading.positions)
            elif reading.status is ReadingStatus.PARSED:
                word_class = "number"  # a time, a whistle count, people
                self.numbers.append(reading)
            elif reading.status is ReadingStatus.SUSPECT or (
                reading.status is ReadingStatus.UNPARSED
                and reading.reason in UNCLEAR_AMOUNT_REASONS
            ):
                word_class = "amount"
                self.amounts.append(reading.positions)
            else:
                continue  # grammar such as "daal do": those words are read as words
            for position in reading.positions:
                self.classes[position] = word_class

    def _word_class(self, position: int) -> str:
        key = self.key(position)
        named_classes = (
            (numbers.CORRECTIONS, "correction"), (words.NEGATION, "negation"),
            (words.HEDGES, "hedge"), (words.GESTURE_AMOUNTS, "gesture"), (words.AISE, "aise"),
            (numbers.COOKWARE, "cookware"), (words.PLACE_PRONOUNS, "isme"),
            (numbers.AND, "and"), (words.TASTE_WORDS, "taste"), (words.FORGOT, "forgot"),
            (words.RECAP_SUBJECTS, "subject"), (words.HO, "ho"), (words.KAR, "kar"),
            (words.AUX | words.COPULA, "aux"),
        )
        for table, name in named_classes:
            if key in table:
                return name
        if key in numbers.BHAR and self.is_in(position - 1, words.NIGHT):
            return "function"  # "raat bhar"
        if key in numbers.HUI and self._participle_at(position - 1):
            return "prep"  # the "hua" of "kata hua pyaaz": a prep word
        if key in words.HERE and self.is_in(position + 1, words.TAK):
            return "gesture"  # "yahan tak": up to here, shown with her hand
        if key in words.LENTIL and self._give_follows(position):
            return "lentil_or_add"  # "दाल दो" may be "डाल दो" misheard
        if (key in words.LIGHT and self.is_in(position + 1, words.HANDS)) or (
            key in words.HANDS and self.is_in(position - 1, words.LIGHT)
        ):
            return "function"  # "halke haath se"
        state = self._state_action(position)
        if state:
            self.state_kinds[position] = state
            return "state"
        if key in words.MAAR and self.classes.get(position - 1) == "state":
            return "kar"  # "fold maar": the helper of the action word before it
        verb = self._verb(key)
        if verb and key in words.LENTIL_OR_ADD and not verb[1] and self._lentil_follows(position):
            return "content"  # "dal ko dho lo", "dal pakao": the lentil
        if verb and self._participle_at(position):
            return "prep"  # "kata hua pyaaz", "pisi hui cheeni": how it was prepared
        if verb:
            self.verb_info[position] = verb
            if verb[1] or self._helper_follows(position) or self._bare_command(position):
                return "verb"
            return "bare_verb"
        if key in numbers.UNITS:
            return "stray_unit"
        if key in numbers.UNIT_SIZES or key in words.SECOND_PAN:
            return "size"
        if key in words.FUNCTION_WORDS or key in words.NUMBER_WORDS:
            return "function"
        return "content"

    def _state_action(self, position: int) -> str | None:
        """The action of a word that is not a verb but names one with the word after it:
        "garam karo", "gas dheemi kar do", "tadka lagao", "paste bana lo", "taiyaar hai"."""
        key, following = self.key(position), self.key(position + 1) or ""
        makes_it = following in words.KAR | words.HO | words.MAAR
        if key in words.HEAT_LEVELS:
            heat_before = self.is_in(position - 1, words.HEAT_SOURCES) or (
                self.is_in(position - 1, {"को", "ko"})
                and self.is_in(position - 2, words.HEAT_SOURCES)
            )
            return "cook" if makes_it and heat_before else None
        if key in words.STATE_ACTIONS:
            return words.STATE_ACTIONS[key] if makes_it else None
        if key in words.APPLIED_NOUNS and (
            _has_stem(following, words.APPLY_STEMS) or following in words.GIVE_AFTER_NE
        ):
            return "cook"
        if key in words.PREP_NOUNS and _has_stem(following, words.MAKE_STEMS):
            return "prep"
        if key in words.READY and following in words.COPULA | words.HO:
            return "done"
        return None

    def _participle_at(self, position: int) -> bool:
        """A prep or cook verb in its done form followed by "hua/hui/hue": "kata hua"."""
        verb = self._verb(self.key(position) or "")
        return (
            verb is not None
            and verb[0] in {"prep", "cook"}
            and words.is_participle(self.key(position))
            and self.is_in(position + 1, numbers.HUI)
        )

    def _mark_bare_participles(self):
        """ "Kate tamatar daalo", "ek katori uble chawal daalo": a participle without "hua"
        is a prep word only at the start of a name (nothing she named just before it),
        right before the name, with the line's own verb still to come. "Pyaaz kata
        tamatar daalo" stays two actions."""
        for position in list(self.verb_info):
            if not (
                words.is_participle(self.key(position), words.PARTICIPLE_STEMS)
                and self.classes.get(position + 1) == "content"
                and self.classes.get(position - 1) not in {"content", "prep"}
                and any(self.classes[later] in {"verb", "state"} or self.is_in(later, words.TAKE)
                        for later in self.positions if later > position + 1)
            ):
                continue
            del self.verb_info[position]
            self.classes[position] = "prep"

    def _read_condition(self) -> tuple[list[int], bool]:
        """ "Achha lage to", "pasand ho to", "agar aapko teekha pasand hai to", "optional"."""
        optional = self.where_key(words.OPTIONAL_WORDS)
        if optional:
            return optional, False
        to = next((p for p in self.where_key(words.TOH) if p > 1), None)
        if to is None:
            return [], False
        if_words = [p for p in self.where_key(words.IF) if p < to]
        # "Achha" opens many lines ("achha, ab..."), but here it is the taste judgement
        openers = numbers.OPENERS - words.TASTE_JUDGEMENTS
        start = if_words[0] if if_words else next(
            p for p in self.positions if not self.is_in(p, openers) or p == to
        )
        before = range(start, to)
        keys = [self.key(p) for p in before]
        pairs = list(zip(keys, [*keys[1:], None], strict=True))
        known = (
            any(key in words.TASTE_JUDGEMENTS and after in words.SEEMS for key, after in pairs)
            or any(key in words.TASTE_NOUNS | words.LIKING | words.WISHES for key in keys)
            or any(key in words.MIND and after in words.MIND_VERBS for key, after in pairs)
        )
        if known and start < to:
            return [*before, to], False
        conditional = bool(if_words) or self.is_in(to - 1, words.CONDITION_VERBS)
        return [], conditional

    def _give_follows(self, position: int) -> bool:
        """A "give" word next, which is not the start of an amount ("दाल दो कटोरी")."""
        following = position + 1
        in_amount = any(following in span and len(span) > 1 for span in self.amounts)
        return self.is_in(following, words.GIVE_WORDS) and not in_amount

    def _lentil_follows(self, position: int) -> bool:
        """Latin "dal" is the lentil when a postposition or another verb follows it."""
        following = self.key(position + 1)
        if following is None:
            return False
        return following in words.NOUN_AFTER or (
            following not in words.AUX | words.KAR | words.CONJUNCTIVE | words.COPULA
            and self._verb(following) is not None
        )

    @staticmethod
    def _verb(key: str) -> tuple[str, str] | None:
        """(kind, ending) when the word is a known verb stem with a known ending."""
        if key in words.COME_WORDS:
            return "other", "ne"
        if key in words.NOT_VERBS:
            return None
        stem_tables = (
            (words.ADD_STEMS, "add"), (words.MIX_STEMS, "mix"),
            (words.GARNISH_STEMS, "garnish"), (words.SERVE_STEMS, "serve"),
            (words.PREP_STEMS, "prep"), (words.COOK_STEMS, "cook"),
            (words.REMOVE_STEMS, "remove"), (words.OTHER_STEMS, "other"),
        )
        found = [
            (len(stem), kind, key[len(stem):])
            for table, kind in stem_tables for stem in table
            if key.startswith(stem) and key[len(stem):] in words.ENDINGS | {""}
        ]
        if found:
            _, kind, ending = max(found)  # the longest stem: पका+ओ, not पक+ाओ
            return kind, ending
        if numbers.is_command(key) or key in numbers.VERBS:
            return "other", key[-1:]
        return None

    def _helper_follows(self, position: int) -> bool:
        return self.is_in(position + 1, words.AUX | words.KAR | words.CONJUNCTIVE | words.COPULA)

    def _bare_command(self, position: int) -> bool:
        """ "Daal ek kachcha anda", "abhi nikaal isko", "masal masal": a bare stem said as
        a command (the informal "tu" form). Only in Devanagari, because Latin "dal" may be
        the lentil; never a "got cooked" stem or a stem that is also a noun; and not when a
        verb follows, because then the bare word is a noun ("ubaal aane tak")."""
        key = self.key(position)
        if not _is_devanagari(key) or key in words.INTRANSITIVE_STEMS | words.NOUN_LIKE_STEMS:
            return False
        after = position + 1
        while self.key(after) == key:
            after += 1  # "masal masal masal": the repeat is one command
        following = self.key(after)
        if key.endswith("ा") and following not in words.OBJECT_PRONOUNS:
            return False  # "phaila" alone may be "it spread"; "phaila isko" is the command
        if following is None:
            return True
        helper_or_verb = (words.AUX | words.KAR | words.HO | words.COPULA | words.TAK
                          | words.COME_WORDS | words.CONJUNCTIVE)
        return following not in helper_or_verb and self._verb(following) is None

    def _verb_groups(self) -> list[_Group]:
        groups: list[_Group] = []
        position = 1
        while position <= len(self.keys):
            group = self._group_at(position)
            if group is None:
                position += 1
                continue
            groups.append(group)
            position = group.last + 1
        return self._join_conjunctive(self._join_repeats(groups))

    def _join_repeats(self, groups: list[_Group]) -> list[_Group]:
        """ "Masal masal masal": the same verb said again at once is one action."""
        joined: list[_Group] = []
        for group in groups:
            previous = joined[-1] if joined else None
            if (previous and group.positions[0] == previous.last + 1
                    and len(group.positions) == 1
                    and all(self.key(p) == self.key(group.main) for p in previous.positions)):
                previous.positions.extend(group.positions)
            else:
                joined.append(group)
        return joined

    def _group_at(self, start: int) -> _Group | None:
        word_class = self.classes[start]
        if word_class == "verb":
            kind, ending = self.verb_info[start]
            group = _Group(kind, [start], start, ending)
        elif word_class == "state":
            group = _Group(self.state_kinds[start], [start, start + 1], start + 1)
        elif word_class == "ho":
            group = _Group("other", [start], start)
        elif word_class == "kar" and self.classes.get(start - 1) == "content":
            return _Group("other", [start], start)  # "tadka karo": an action not in the tables
        elif word_class == "aux" and self.is_in(start, words.TAKE):
            group = _Group("take", [start], start)  # "dahi lo"
        else:
            return None
        position = group.last + 1
        while position <= len(self.keys) and (
            self.classes[position] in {"aux", "kar", "ho"} or self.is_in(position, words.CONJUNCTIVE)
        ):
            group.positions.append(position)
            position += 1
        self._name_ho_group(group)
        return group

    def _name_ho_group(self, group: _Group):
        """ "Ho gaya" is done; "hone do" lets something happen."""
        ho = [p for p in group.positions if self.classes[p] == "ho"]
        if not ho or group.kind not in {"other", "cook"}:
            return
        after = {self.key(p) for p in group.positions if p > ho[0]}
        if after & words.DONE_AFTER_HO:
            group.kind = "done"
        elif after & words.GIVE_AFTER_NE and group.kind == "other":
            group.kind = "become"

    def _join_conjunctive(self, groups: list[_Group]) -> list[_Group]:
        """ "Kaat ke daalo" is one action. Add wins over prep, prep over cook."""
        joined: list[_Group] = []
        for group in groups:
            previous = joined[-1] if joined else None
            conjunctive = previous and (
                self.is_in(previous.last, words.CONJUNCTIVE) or previous.ending in words.CONJUNCTIVE
            )
            if conjunctive and group.positions[0] == previous.last + 1:
                kinds = {previous.kind, group.kind}
                if _has_stem(self.key(group.main), words.KEEP_STEMS):
                    kinds = {previous.kind}  # "dhak ke rakh do": cover, and leave it
                kind = next(k for k in (*JOINED_KIND_ORDER, group.kind) if k in kinds)
                joined[-1] = _Group(kind, previous.positions + group.positions, group.main,
                                    group.ending)
            else:
                joined.append(group)
        return joined

    def _serving_time(self) -> list[int]:
        """ "Serve karte samay", "paroste waqt", "parosne se pehle": a later time phrase.
        The serving verb in it is not an action of this line, so its group is dropped."""
        for group in self.groups:
            if group.kind != "serve":
                continue
            after = group.last + 1
            if self.is_in(after, words.TIME_NOUNS):
                phrase = [*group.positions, after]
            elif self.is_in(after, numbers.SE) and self.is_in(after + 1, words.EARLIER):
                phrase = [*group.positions, after, after + 1]
            else:
                continue
            self.groups.remove(group)
            return phrase
        return []

    # Reading a verb group

    def tense(self, group: _Group) -> str:
        """present, future, should_have ("daalna tha"), past_perfect, past, oblique, unclear."""
        helpers = {self.key(p) for p in group.positions if p != group.main}
        ending = group.ending
        if ending.endswith(words.FUTURE_ENDINGS) or helpers & words.FUTURE_AUX:
            return "future"
        if ending in words.VERBAL_NOUN_ENDINGS:
            return "should_have" if helpers & words.WAS else "present"
        if ending in words.OBLIQUE_ENDINGS:
            return "present" if helpers & words.GIVE_AFTER_NE else "oblique"
        perfective = ending in words.PERFECTIVE_ENDINGS or bool(helpers & words.PAST_AUX)
        if perfective or ending in words.UNCLEAR_ENDINGS:
            if helpers & words.WAS:
                return "past_perfect"
            return "past" if perfective else "unclear"
        return "present"

    def action_words(self, group: _Group) -> list[int]:
        return [p for p in group.positions if not self.is_in(p, words.COPULA)]

    def content_runs(self) -> list[tuple[int, ...]]:
        """Runs of words that may name one ingredient: "hari mirch", "adrak ka paste"."""
        runs: list[list[int]] = []
        for position in self.positions:
            word_class = self.classes[position]
            if word_class == "size" and self.classes.get(position + 1) == "cookware":
                continue  # "chhoti kadhai" names a pan
            if word_class not in {"content", "size"}:
                continue
            joined = (runs and runs[-1][-1] == position - 2
                      and self.is_in(position - 1, words.JOINERS))
            if runs and runs[-1][-1] == position - 1:
                runs[-1].append(position)
            elif joined:
                runs[-1] += [position - 1, position]
            else:
                runs.append([position])
        return [tuple(run) for run in runs]


@dataclass(frozen=True)
class LineFacts:
    """What the word tables know about one line, for judging a model's suggestion."""

    off_limits: str | None  # why only she, or a fixed rule, may say what this line means
    verbs: frozenset[int]  # positions of words that are a verb in the tables
    puts_something_in: bool
    has_number: bool
    may_hold_an_ingredient: bool  # an amount, an add, or a risky ingredient
    pan_words: list[int]  # "kukar mein", "isme"


def line_facts(segment: Segment) -> LineFacts:
    sentence = _Sentence(segment)
    adds = any(group.kind in ADDING_KINDS for group in sentence.groups)
    amount = bool(sentence.amounts or sentence.taken_back or sentence.unsure_reading)
    return LineFacts(
        off_limits=_off_limits(sentence),
        verbs=frozenset(p for p in sentence.positions
                        if sentence.classes[p] in {"verb", "bare_verb", "state", "kar", "aux", "ho"}),
        puts_something_in=adds,
        has_number=amount or bool(sentence.numbers),
        may_hold_an_ingredient=amount or adds or sentence_is_risky(sentence.keys),
        pan_words=sentence.where("isme", "cookware"),
    )


def names_in_cue(segment: Segment, positions: list[int]) -> set[str]:
    """Words of a cue that name what is cooking: the jeera in "jab jeera chatakne lage"."""
    return _named_in_cue(_Sentence(segment), positions)


def _off_limits(sentence: _Sentence) -> str | None:
    if sentence.taken_back or _opens_correction(sentence) or sentence.has("correction"):
        return "she_corrects_something"
    if sentence.unsure_reading:
        return "amount_not_certain"
    for word_class, reason in (("negation", "she_says_not"), ("hedge", "she_is_not_sure"),
                               ("gesture", "amount_by_gesture"), ("aise", "shown_by_hand"),
                               ("forgot", "she_forgot_something"), ("lentil_or_add", "dal_or_daal")):
        if sentence.has(word_class):
            return reason
    if sentence.condition or sentence.unknown_condition:
        return "only_under_a_condition"
    if _later_words(sentence) or _earlier_words(sentence) or _overnight_words(sentence) or \
            sentence.where_key(words.WAS):
        return "another_time"
    if any(sentence.tense(group) == "future" for group in sentence.groups):
        return "another_time"
    return None


def label_segments(segments: Sequence[Segment], error_text: str | None = None) -> dict:
    """The labeller's raw answer for one part, in the same shape as the Bedrock one.

    error_text (the one retry) is not used: rules give the same answer twice,
    and whatever still fails is held back by the checker.
    """
    labeller = _PartLabeller(segments)
    return {
        "labeller": LABELLER_NAME,
        "labeller_status": STATUS,
        "labels": labeller.labels,
        "unplaced": labeller.unplaced,
    }


class _PartLabeller:
    def __init__(self, segments: Sequence[Segment]):
        self.labels: list[dict] = []
        self.unplaced: list[dict] = []
        self.sentences: dict[int, _Sentence] = {}
        self.by_number: dict[int, dict] = {}
        self.actions: dict[int, str] = {}  # segment number -> what its verb does
        self.pans: dict[str, str] = {}  # her word for a pan -> its letter
        self.pans_made = 0
        all_sentences = [_Sentence(segment) for segment in segments]
        self.next_sentence = {first.number: second for first, second in pairwise(all_sentences)}
        for segment, sentence in zip(segments, all_sentences, strict=True):
            self.sentences[segment.number] = sentence
            try:
                label = self.label(sentence)
            except Unplaced as reason:
                self.actions.pop(segment.number, None)
                self.unplaced.append({"segment_id": segment.segment_id, "reason": str(reason)})
                continue
            self.labels.append(label)
            self.by_number[segment.number] = label

    def label(self, sentence: _Sentence) -> dict:
        if sentence.unsure_reading:
            raise Unplaced(f"amount_reading_{sentence.unsure_reading}")
        if sentence.has("lentil_or_add"):
            raise Unplaced("dal_or_daal")
        if _opens_correction(sentence):
            if sentence.amounts:
                return self.correction(sentence)
            if sentence.taken_back:
                return self.took_back(sentence)
            if sentence.has("negation"):
                raise Unplaced("correction_without_amount")
        before = self.sentences.get(sentence.number - 1)
        if before is not None and before.taken_back and _opens_correction(before):
            taken_from = self.line_taken_back(before)
            if taken_from and self.gives_the_new_amount(sentence, taken_from):
                return self.correction(sentence, linked=f"S{taken_from}")
        for rule in (self.size_statement, self.recipe_info, self.not_about_recipe, self.cue,
                     self.texture):
            label = rule(sentence)
            if label:
                return label
        if sentence.unknown_condition:
            raise Unplaced("condition_not_understood")  # "zaroorat lage to", "gaadha lage to"
        _refuse_unsure_words(sentence)
        for rule in (self.recap, self.recap_list, self.verb_line, self.verbless_line):
            label = rule(sentence)
            if label:
                return label
        raise Unplaced("no_pattern")

    # Building blocks

    def new_label(self, sentence: _Sentence, label_type: str, **fields) -> dict:
        label = {
            "segment_id": sentence.segment.segment_id, "type": label_type, "cue_sense": "none",
            "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": None,
            "vessel_words": [], "linked_segment": None, "cue_words": [],
            "texture_family": "none", "action_words": [], "items": [], "unsure": False,
            "flags": [],
        }
        label.update(self.pan(sentence))
        for name, value in fields.items():
            label[name] = sorted(set(value)) if name.endswith("_words") else value
        if sentence.condition and label["cue_words"] == sentence.condition:
            label["flags"] = [*label["flags"], "optional"]  # "pasand ho to": hers to decide
        return label

    def pan(self, sentence: _Sentence) -> dict:
        """The pan her words name in this segment, if any."""
        cookware = sentence.where("cookware")
        pronouns = sentence.where("isme")
        if len({sentence.key(p) for p in cookware}) > 1:
            raise Unplaced("two_pans_named")
        if not cookware:
            return {"vessel": None, "vessel_words": pronouns}
        sizes = [p for p in sentence.where("size") if p + 1 in cookware]
        another = any(sentence.is_in(p, words.SECOND_PAN) for p in sizes)
        name = sentence.key(cookware[0])
        if another or name not in self.pans:
            self.pans[name] = chr(ord("A") + self.pans_made)
            self.pans_made += 1
        return {"vessel": self.pans[name], "vessel_words": sorted({*cookware, *sizes, *pronouns})}

    def items(self, sentence: _Sentence, need_ingredient: bool = True) -> list[dict]:
        """Pair each amount with its ingredient, in the order she said them."""
        runs, amounts = sentence.content_runs(), sentence.amounts
        if sentence.has("stray_unit"):
            raise Unplaced("unit_without_number")
        for run in runs:
            if any(is_supposing(sentence.segment.words[p - 1].text) for p in run):
                raise Unplaced("not_sure")  # "maan lo 200 gram", "200 gram hogi": no ingredient
            if len(run) > MOST_INGREDIENT_WORDS:
                raise Unplaced("ingredient_name_too_long")
            if sentence.is_in(run[-1] + 1, words.PLACE_AFTER):
                raise Unplaced("names_a_place_not_a_pan")  # "tel mein", "dal mein"
        prep = {run: _prep_before(sentence, run) for run in runs}
        attached = {p for words_before in prep.values() for p in words_before}
        if set(sentence.where("prep")) - attached:
            raise Unplaced("prep_words_without_ingredient")
        if not amounts:
            _joined_by_aur(sentence, runs)
            return [_item(run, (), prep[run]) for run in runs]
        if not runs:
            if need_ingredient:
                raise Unplaced("amount_without_ingredient")
            if len(amounts) > 1:
                raise Unplaced("several_amounts")
            return [_item((), amounts[0])]
        if len(amounts) == 1 and len(runs) == 1:
            return [_item(runs[0], amounts[0], prep[runs[0]])]
        if len(amounts) != len(runs):
            raise Unplaced("amounts_and_ingredients_do_not_pair")
        spans = sorted([("A", span) for span in amounts] + [("C", run) for run in runs],
                       key=lambda entry: entry[1][0])
        order = "".join(kind for kind, _ in spans)
        if order not in {"AC" * len(runs), "CA" * len(runs)}:
            raise Unplaced("amounts_and_ingredients_do_not_pair")
        pairs = [dict(spans[n:n + 2]) for n in range(0, len(spans), 2)]
        return [_item(pair["C"], pair["A"], prep[pair["C"]]) for pair in pairs]

    def step_before(
        self, sentence: _Sentence, vessel: str | None, named: set[str] = frozenset()
    ) -> str | None:
        """The nearest earlier step in this part that a cue can belong to.

        Prep and lines not about the recipe are skipped. Anything else (an
        unplaced line, a promise, a correction) stops the search, because the
        right step might be hidden there. A cue that names what is cooking
        ("jab jeera chatakne lage") links only to a step that added it.
        """
        number = sentence.number - 1
        while number in self.sentences:
            label = self.by_number.get(number)
            if label is None:
                return None
            if label["type"] in {"recipe_info", "not_about_recipe", "meanwhile_prep"}:
                number -= 1
                continue
            is_step = label["time_tag"] == "now" and self.actions.get(number) in {
                "add", "cook", "become",
            }
            other_pan = vessel and label["vessel"] and label["vessel"] != vessel
            if named and not named & self.ingredient_keys(number):
                return None
            return f"S{number}" if is_step and not other_pan else None
        return None

    def ingredient_keys(self, number: int) -> set[str]:
        sentence, label = self.sentences[number], self.by_number[number]
        return {sentence.key(p) for item in label["items"] for p in item["ingredient_words"]}

    def ingredients_so_far(self) -> set[tuple[str, ...]]:
        found = set()
        for number, label in self.by_number.items():
            sentence = self.sentences[number]
            for item in label["items"]:
                found.add(tuple(sentence.key(p) for p in item["ingredient_words"]))
        return found

    # The rules, tried in order

    def took_back(self, sentence: _Sentence) -> dict:
        """ "Nahi nahi, 2.5 nahi" gives no amount. When the line after it has the right one,
        that line is the correction. When nothing does, she is asked: an amount she took back
        must not stay on the card."""
        taken_from = self.line_taken_back(sentence)
        following = self.next_sentence.get(sentence.number)
        if taken_from is None or (
            following is not None and self.gives_the_new_amount(following, taken_from)
        ):
            raise Unplaced("took_back_an_amount")
        return self.new_label(sentence, "correction", linked_segment=f"S{taken_from}")

    def line_taken_back(self, sentence: _Sentence) -> int | None:
        """The last line before it with an amount, if it was placed and has that same amount."""
        for number in range(sentence.number - 1, 0, -1):
            earlier = self.sentences.get(number)
            if earlier is None or not earlier.amounts:
                continue
            if not self.by_number.get(number, {}).get("items"):
                return None
            said = read_amounts([word.text for word in earlier.segment.words])
            return number if any(is_the_amount_taken_back(amount, taken)
                                 for amount in said for taken in sentence.taken_back) else None
        return None

    def gives_the_new_amount(self, sentence: _Sentence, taken_from: int) -> bool:
        """ "Teen katori", or "teen katori paani" when paani was the one thing in that line."""
        items = self.by_number[taken_from]["items"]
        if len(sentence.amounts) != 1 or len(items) != 1:
            return False
        earlier = self.sentences[taken_from]
        was = [earlier.key(p) for p in items[0]["ingredient_words"]]
        return all([sentence.key(p) for p in run] == was for run in sentence.content_runs())

    def correction(self, sentence: _Sentence, linked: str | None = None) -> dict:
        """ "Sorry, nahi nahi, dedh chammach": replaces an amount said just before."""
        if len(sentence.amounts) != 1:
            raise Unplaced("correction_with_several_amounts")
        for word_class in ("hedge", "gesture", "aise", "bare_verb"):
            if sentence.has(word_class):
                raise Unplaced(f"correction_with_{word_class}")
        items = self.items(sentence, need_ingredient=False)
        named = [sentence.key(p) for p in items[0]["ingredient_words"]]
        actions = [p for group in sentence.groups for p in sentence.action_words(group)]
        return self.new_label(sentence, "correction", items=items, action_words=actions,
                              linked_segment=linked or self.corrected_segment(sentence, named))

    def corrected_segment(self, sentence: _Sentence, named: list[str]) -> str | None:
        """With no ingredient named, the last amount before it. Otherwise the last
        line with that same ingredient, or None for the join pass to find."""
        for number in range(sentence.number - 1, 0, -1):
            earlier = self.sentences.get(number)
            if earlier is None or not earlier.amounts:
                continue
            about_size = self.by_number.get(number, {}).get("type") == "size_statement"
            if not named or (about_size and set(named) <= set(earlier.keys)):
                return f"S{number}"
            for item in self.by_number.get(number, {}).get("items", []):
                if [earlier.key(p) for p in item["ingredient_words"]] == named:
                    return f"S{number}"
        return None

    def size_statement(self, sentence: _Sentence) -> dict | None:
        """ "Ek katori chawal matlab 200 gram": about her utensil. It adds nothing, and
        code reads the size (sizes.read_statement), so the label points at no words."""
        actions = sentence.where("verb", "bare_verb", "state")
        if any(not sentence.is_in(p, HOLDS) for p in actions) or \
                read_statement([word.text for word in sentence.segment.words]) is None:
            return None
        if self.actions.get(sentence.number - 1) == "list":
            self.actions[sentence.number] = "list"  # said inside "saamagri": the list goes on
        return self.new_label(sentence, "size_statement", vessel=None, vessel_words=[])

    def recipe_info(self, sentence: _Sentence) -> dict | None:
        """ "4 logon ke liye", "aaj hum matar pulao banayenge". Code reads the dish name and
        the number (recipe_info.py), so the label points at no words."""
        if not gives_recipe_info([word.text for word in sentence.segment.words]):
            return None
        return self.new_label(sentence, "recipe_info", vessel=None, vessel_words=[])

    def not_about_recipe(self, sentence: _Sentence) -> dict | None:
        """ "Aaj hum lunch banayenge", which names no dish, and greetings."""
        if sentence.amounts:
            return None
        first = next((p for p in sentence.positions
                      if not sentence.is_in(p, numbers.OPENERS)), None)
        makes = any(
            any(sentence.key(p).startswith(stem) for stem in words.MAKE_STEMS)
            for p, (kind, _) in sentence.verb_info.items() if kind == "other"
        )
        intro = sentence.is_in(first, words.TODAY) and makes and not sentence.numbers
        greeting = sentence.where_key(words.GREETINGS) and not (
            sentence.numbers or any(g.kind in {"add", "prep", "cook"} for g in sentence.groups)
        )
        if intro or greeting:
            return self.new_label(sentence, "not_about_recipe")
        return None

    def cue(self, sentence: _Sentence) -> dict | None:
        """ "Sunehra hone tak", "jab tak tel na chhode", "jab jeera chatakne lage", "teen seeti"."""
        found = (_hone_tak(sentence) or _jab_tak_na(sentence) or _jab_lage(sentence)
                 or _sense_led_cue(sentence))
        if found is None:
            events = [r for r in sentence.numbers if r.unit in EVENT_SENSES]
            if not events:
                return None
            if len(events) > 1:
                raise Unplaced("several_whistle_counts")
            found = list(events[0].positions), EVENT_SENSES[events[0].unit], False
        span, sense, guessed = found
        if sentence.amounts:
            raise Unplaced("cue_with_an_amount")
        outside = [p for p in sentence.positions if p not in span]
        for word_class in ("negation", "hedge", "gesture", "aise", "bare_verb", "correction"):
            if any(sentence.classes[p] == word_class for p in outside):
                raise Unplaced(f"cue_with_{word_class}")
        actions = [g for g in sentence.groups if not set(g.positions) & set(span)]
        if any(g.kind in {"add", "prep", "take"} for g in actions):
            raise Unplaced("cue_and_another_action")
        label = self.new_label(
            sentence, "done_when_cue", cue_sense=sense, cue_words=span,
            action_words=[p for g in actions for p in sentence.action_words(g)],
            unsure=guessed, flags=["cue_sense_guessed"] if guessed else [],
        )
        named = _named_in_cue(sentence, span)
        label["linked_segment"] = self.step_before(sentence, label["vessel"], named)
        self.actions[sentence.number] = "cue"
        return label

    def texture(self, sentence: _Sentence) -> dict | None:
        """ "Mulayam lagna chahiye", "pakode jaisa ghol", "aisa ho jaana chahiye"."""
        found = _texture_target(sentence)
        if found is None:
            return None
        target, ending = found
        if sentence.amounts or sentence.has("hedge", "gesture", "correction"):
            raise Unplaced("texture_target_unclear")
        return self.new_label(sentence, "texture_target", cue_words=[*target, *ending],
                              texture_family=_texture_family(sentence, target))

    def recap(self, sentence: _Sentence) -> dict | None:
        """ "Toh humne daala": a recap. Nothing in it is added again."""
        subjects = sentence.where("subject")
        added = [g for g in sentence.groups
                 if g.kind == "add" and sentence.tense(g) in {"past", "past_perfect"}]
        if not subjects or not added or sentence.has("forgot") or _earlier_words(sentence):
            return None  # "maine jeera pehle daala tha" is an earlier line, not a recap
        if len(sentence.groups) > 1:
            raise Unplaced("recap_with_another_action")
        tag_words = [*subjects, *added[0].positions]
        if sentence.is_in(subjects[0] - 1, words.TOH):
            tag_words.append(subjects[0] - 1)
        items = self.items(sentence)
        self.actions[sentence.number] = "recap"
        return self.new_label(sentence, "ingredient_amount" if items else "step",
                              time_tag="recap", time_tag_words=tag_words, items=items)

    def recap_list(self, sentence: _Sentence) -> dict | None:
        """ "Ghee", "pyaaz", "chawal aur matar", said right after "toh humne daala"."""
        previous = self.by_number.get(sentence.number - 1)
        if previous is None or previous["time_tag"] != "recap" or sentence.groups:
            return None
        for position in sentence.positions:
            word_class = sentence.classes[position]
            joiner = word_class == "function" and sentence.is_in(position, words.JOINERS)
            if word_class not in {"content", "and", "amount", "size"} and not joiner:
                return None
        items = [part for item in self.items(sentence)
                 for part in self._known_ingredient(sentence, item)]
        self.actions[sentence.number] = "recap"
        return self.new_label(sentence, "ingredient_amount", time_tag="recap", items=items)

    def _known_ingredient(self, sentence: _Sentence, item: dict) -> list[dict]:
        """A recap name of two words or more must be one she already used in this part,
        or each of its words must be. Otherwise "chawal matar" might be one thing or two."""
        run = item["ingredient_words"]
        if len(run) == 1:
            return [item]
        said = self.ingredients_so_far()
        if tuple(sentence.key(p) for p in run) in said:
            return [item]
        if not item["amount_words"] and all((sentence.key(p),) in said for p in run):
            return [_item((p,), ()) for p in run]
        raise Unplaced("recap_name_not_said_before")

    def verb_line(self, sentence: _Sentence) -> dict | None:
        if not sentence.groups:
            return None
        if len(sentence.groups) > 1:
            raise Unplaced("several_actions")
        group = sentence.groups[0]
        if group.kind == "other":
            raise Unplaced("action_not_in_the_tables")
        tense = sentence.tense(group)
        self.actions[sentence.number] = group.kind
        if sentence.condition and group.kind not in ADDING_KINDS | {"take"}:
            raise Unplaced("condition_on_a_step")  # "chahein to dhak do": only adds are optional
        if group.kind in {"mix", "garnish"}:
            # With an ingredient she mixes it in or puts it on top; without one
            # she only stirs, or decorates, what is already there
            if self.items(sentence):
                return self.add_line(sentence, group, tense)
            if sentence.condition:
                raise Unplaced("condition_on_a_step")
            self.actions[sentence.number] = "cook" if group.kind == "mix" else "garnish"
            return self.cook_line(sentence, group, tense)
        if self.squeezes_water_out(sentence, group):
            return self.cook_line(sentence, group, tense)
        if group.kind == "remove":
            # "Abhi nikaal isko": take the food out. With a name ("jeera nikaal do") it
            # might take one thing out of the dish, which only she can say
            if sentence.has("content"):
                raise Unplaced("remove_names_something")
            return self.cook_line(sentence, group, tense)
        if group.kind in {"add", "take"}:
            return self.add_line(sentence, group, tense)
        if group.kind == "prep":
            return self.prep_line(sentence, group, tense)
        return self.cook_line(sentence, group, tense)

    @staticmethod
    def squeezes_water_out(sentence: _Sentence, group: _Group) -> bool:
        return _has_stem(sentence.key(group.main), words.SQUEEZE_STEMS) and \
            any(sentence.is_in(p, words.WATER) for p in sentence.where("content"))

    def add_line(self, sentence: _Sentence, group: _Group, tense: str) -> dict:
        tag, tag_words = _add_time_tag(sentence, group, tense)
        items = self.items(sentence)
        taste = _taste_cue(sentence)
        has_amount = any(item["amount_words"] for item in items)
        # A promise ("baad mein daalenge") adds nothing yet
        adds = group.kind in ADDING_KINDS and tag != "later"
        label = self.new_label(
            # "Achha lage to aur daalo" names no ingredient: a step that carries the taste cue
            sentence, "ingredient_amount" if (has_amount or taste) and items else "step",
            time_tag=tag, time_tag_words=tag_words, vessel_event="add" if adds else "none",
            action_words=sentence.action_words(group), items=items, **taste,
        )
        if not items and group.kind == "add":
            label["linked_segment"] = self.single_item_before(sentence)
        return label

    def single_item_before(self, sentence: _Sentence) -> str | None:
        """ "Chalo ab daal dete hain" right after "jeera to pehle daalna tha" adds that jeera."""
        label = self.by_number.get(sentence.number - 1)
        if label and len(label["items"]) == 1 and label["items"][0]["ingredient_words"]:
            return f"S{sentence.number - 1}"
        return None

    def prep_line(self, sentence: _Sentence, group: _Group, tense: str) -> dict:
        """ "Tab tak tamatar kaat lete hain", "chawal raatbhar bhigoye the"."""
        if sentence.amounts:
            raise Unplaced("prep_with_an_amount")
        items = self.items(sentence)
        if not items:
            raise Unplaced("prep_without_ingredient")
        overnight = _overnight_words(sentence)
        actions = sentence.action_words(group)
        if tense == "past_perfect" or (overnight and tense == "past"):
            was = [p for p in group.positions if sentence.is_in(p, words.WAS)]
            return self.new_label(sentence, "step", time_tag="before_recording",
                                  time_tag_words=[*overnight, *was], vessel_event="prep",
                                  action_words=actions, items=items)
        if overnight:
            raise Unplaced("overnight_but_not_done_yet")
        if tense != "present":
            raise Unplaced(f"prep_in_{tense}_tense")
        tab_tak = _tab_tak_at_start(sentence)
        if tab_tak:
            return self.new_label(sentence, "meanwhile_prep", time_tag="meanwhile_prep",
                                  time_tag_words=tab_tak, vessel_event="prep",
                                  action_words=actions, items=items)
        return self.new_label(sentence, "step", time_tag="now",
                              time_tag_words=sentence.where_key(words.NOW), vessel_event="prep",
                              action_words=actions, items=items)

    def cook_line(self, sentence: _Sentence, group: _Group, tense: str) -> dict:
        """Cooking without adding: "thodi der pakao", "ghee garam hone do", "ho gaya",
        and stirring or serving: "achhe se mila lo", "garam garam serve karo"."""
        if sentence.amounts:
            raise Unplaced("cooking_line_with_an_amount")
        if sentence.has("taste", "forgot", "subject"):
            raise Unplaced("cooking_line_unclear")
        if sentence.is_in(group.positions[0], words.APPLIED_NOUNS) and sentence.has("content"):
            raise Unplaced("tempering_names_an_ingredient")  # "jeere ka tadka": added now, or not?
        if group.kind == "done":
            # "Haan ab ho gaya" stands alone. With other words ("jeera bhi tha, skip ho
            # gaya") it says something else, often that something was forgotten.
            if sentence.has("content") or sentence.where_key(words.WAS):
                raise Unplaced("done_with_other_words")
            if tense == "past":
                tense = "present"  # "ho gaya" is said about now
        tag, tag_words = _now_or_later(sentence, tense)
        return self.new_label(sentence, "step", time_tag=tag, time_tag_words=tag_words,
                              action_words=sentence.action_words(group))

    def verbless_line(self, sentence: _Sentence) -> dict | None:
        """A line with no verb. Hindi often drops it: "namak do chammach" said while
        cooking is an add, flagged verb_elided so later steps know it was inferred.
        An ingredient list ("aaj humein chahiye: ...") stays a list, not an add."""
        if sentence.groups or sentence.has("forgot", "subject", "ho", "kar"):
            return None
        if self.in_a_list(sentence):
            return self.list_line(sentence)
        items = self.items(sentence)
        taste = _taste_cue(sentence)
        continues = self.continues_add(sentence)
        has_amount = bool(sentence.amounts or taste)
        if not items or not (has_amount or continues):
            raise Unplaced("ingredient_without_amount_or_action")
        label_type = "ingredient_amount" if has_amount else "step"
        if not (continues or self.cooking_started(sentence)):
            # Before any cooking, an amount with no verb claims neither time nor pan
            return self.new_label(sentence, label_type, items=items, **taste)
        label = self.new_label(sentence, label_type, time_tag="now", vessel_event="add",
                               items=items, flags=["verb_elided"], **taste)
        if continues and not label["vessel_words"]:
            label["vessel"] = self.by_number[sentence.number - 1]["vessel"]
        self.actions[sentence.number] = "add"
        return label

    def in_a_list(self, sentence: _Sentence) -> bool:
        """ "Chahiye" or "saamagri" opens a list; it runs on through lines with no verb."""
        opens = sentence.where_key(words.SHOULD | words.LIST_WORDS)
        return bool(opens) or self.actions.get(sentence.number - 1) == "list"

    def list_line(self, sentence: _Sentence) -> dict:
        self.actions[sentence.number] = "list"
        heading = sentence.where_key(words.FOR) or not sentence.content_runs()
        if heading and not sentence.amounts:
            return self.new_label(sentence, "not_about_recipe")  # "aaj humein chahiye"
        items = self.items(sentence)
        return self.new_label(sentence, "ingredient_amount", items=items, **_taste_cue(sentence))

    def cooking_started(self, sentence: _Sentence) -> bool:
        """In a later part, or after an add, a cooking step or a cue in this part."""
        cooking = {"add", "cook", "become", "done", "cue"}
        return sentence.segment.part_number > 1 or any(
            self.actions.get(number) in cooking for number in range(1, sentence.number)
        )

    def continues_add(self, sentence: _Sentence) -> bool:
        """ "... chawal daalo / aur paani": a line opening with "aur" carries on the add."""
        previous = self.by_number.get(sentence.number - 1)
        return (
            sentence.is_in(1, numbers.AND)
            and previous is not None
            and previous["time_tag"] == "now"
            and previous["vessel_event"] == "add"
        )


# Patterns that need no context from the rest of the part


def _is_devanagari(key: str | None) -> bool:
    return bool(key) and all("\u0900" <= letter <= "\u097f" for letter in key)


def _item(ingredient: tuple[int, ...], amount: tuple[int, ...], prep: tuple[int, ...] = ()) -> dict:
    return {"ingredient_words": list(ingredient), "amount_words": list(amount),
            "prep_words": list(prep)}


def _prep_before(sentence: _Sentence, run: tuple[int, ...]) -> tuple[int, ...]:
    """The prep words right before a name: "kata hua" in "kata hua pyaaz"."""
    start = run[0]
    while sentence.classes.get(start - 1) == "prep":
        start -= 1
    return tuple(range(start, run[0]))


def _opens_correction(sentence: _Sentence) -> bool:
    first = sentence.key(1)
    return first in numbers.CORRECTIONS or (first in numbers.NAHI and sentence.key(2) == first)


def _refuse_unsure_words(sentence: _Sentence):
    reasons = {
        "negation": "negation", "hedge": "hedge", "gesture": "amount_by_gesture",
        "aise": "aise_needs_her_video", "bare_verb": "unclear_verb",
    }
    for word_class, reason in reasons.items():
        if sentence.has(word_class):
            raise Unplaced(reason)


def _joined_by_aur(sentence: _Sentence, runs: list[tuple[int, ...]]):
    """Two ingredient names without amounts must be joined by "aur" and nothing else."""
    for first, second in pairwise(runs):
        between = range(first[-1] + 1, second[0])
        if not between or any(sentence.classes[p] not in {"and", "prep"} for p in between):
            raise Unplaced("ingredients_not_joined_by_aur")


def _taste_cue(sentence: _Sentence) -> dict:
    """ "Swaad anusaar", "chakh ke": a taste cue in her words. A condition ("achha
    lage to", "pasand ho to") is the taste cue of an optional add."""
    taste = sentence.where("taste")
    if sentence.condition:
        if taste:
            raise Unplaced("condition_and_taste_words")
        return {"cue_sense": "taste", "cue_words": sentence.condition}
    if not taste:
        return {}
    span = list(range(taste[0], taste[-1] + 1))
    if sentence.is_in(span[-1] + 1, words.CONJUNCTIVE):
        span.append(span[-1] + 1)
    if any(sentence.classes[p] not in {"taste", "function"} for p in span):
        raise Unplaced("taste_words_split")
    return {"cue_sense": "taste", "cue_words": span}


def _has_stem(key: str | None, stems) -> bool:
    """A known stem with a known verb ending: "lagao", "laga", "banaa lo"."""
    return bool(key) and any(
        key.startswith(stem) and key[len(stem):] in words.ENDINGS | {""} for stem in stems
    )


def _later_words(sentence: _Sentence) -> list[int]:
    """ "Baad mein", "aakhir mein", "serve karte samay"."""
    if sentence.later_phrase:
        return sentence.later_phrase
    for position in sentence.where_key(words.LATER_FIRST):
        if sentence.is_in(position + 1, numbers.INSIDE):
            return [position, position + 1]
    return []


def _earlier_words(sentence: _Sentence) -> list[int]:
    """ "Pehle", but not "pehle se" (done before she started)."""
    return [p for p in sentence.where_key(words.EARLIER)
            if not sentence.is_in(p + 1, numbers.SE) and p not in sentence.later_phrase]


def _overnight_words(sentence: _Sentence) -> list[int]:
    """ "Raatbhar", "raat bhar", "pehle se": done before she started recording."""
    found = sentence.where_key(words.OVERNIGHT)
    for position in sentence.where_key(words.NIGHT):
        if sentence.is_in(position + 1, numbers.BHAR):
            found += [position, position + 1]
    for position in sentence.where_key(words.EARLIER):
        if sentence.is_in(position + 1, numbers.SE):
            found += [position, position + 1]
    return sorted(found)


def _tab_tak_at_start(sentence: _Sentence) -> list[int]:
    start = next((p for p in sentence.positions if not sentence.is_in(p, numbers.OPENERS)), 1)
    if sentence.is_in(start, words.TAB) and sentence.is_in(start + 1, words.TAK):
        return [start, start + 1]
    return []


def _now_or_later(sentence: _Sentence, tense: str) -> tuple[str, list[int]]:
    """Now or later, from the tense and her own time words. Anything else is unsure.
    Future tense alone is not "later": "jeera daalenge" with no time word is unplaced."""
    now, later = sentence.where_key(words.NOW), _later_words(sentence)
    if later and now:
        raise Unplaced("now_and_later_together")
    if later and tense in {"future", "present"}:
        return "later", later
    if tense == "present" or (tense == "future" and now):
        return "now", now
    raise Unplaced(f"{tense}_tense_without_a_time_word")


def _add_time_tag(sentence: _Sentence, group: _Group, tense: str) -> tuple[str, list[int]]:
    forgot = sentence.where("forgot")
    earlier = _earlier_words(sentence)
    was = [p for p in group.positions if sentence.is_in(p, words.WAS)]
    if forgot:
        # "Jeera daalna bhool gayi": the forgetting words and the helpers after them
        helpers = [p for p in sentence.positions if p > forgot[0] and sentence.classes[p] == "aux"]
        tag = "forgot_says_where" if earlier else "forgot_not_where"
        return tag, [*earlier, *forgot, *helpers]
    if tense == "should_have":
        if not earlier:
            raise Unplaced("should_have_added_but_not_where")
        return "forgot_says_where", [*earlier, group.main, *was]  # "pehle daalna tha"
    if tense == "past_perfect" or (tense == "past" and earlier):
        return "earlier", [*earlier, *was]  # "jeera pehle daala tha"
    if tense == "past":
        return "now", sentence.where_key(words.NOW)  # "jeera daal diya": she just added it
    if _overnight_words(sentence):
        raise Unplaced("overnight_with_an_add")
    if earlier and tense == "present" and not sentence.where_key(words.NOW):
        return "now", []  # "pehle jeera daalo": first of all, now
    return _now_or_later(sentence, tense)


def _hone_tak(sentence: _Sentence) -> tuple[list[int], str, bool] | None:
    """ "Sunehra hone tak", "tel chhodne tak": the words before "-ne tak"."""
    ends = [
        tak for tak in sentence.where_key(words.TAK)
        if not sentence.is_in(tak - 1, words.TAB | words.JAB)
        and (sentence.key(tak - 1) or "").endswith(("ने", "ne"))
    ]
    if len(ends) > 1:
        raise Unplaced("two_cues_in_one_line")  # one label holds one cue; keep both in review
    for tak in ends:
        start = tak - 1
        while start > 1 and sentence.classes[start - 1] in CUE_WORD_CLASSES:
            start -= 1
        span = list(range(start, tak + 1))
        return span, *_sense(sentence, span)
    return None


def _jab_tak_na(sentence: _Sentence) -> tuple[list[int], str, bool] | None:
    """ "Jab tak tel na chhode": until the oil leaves the masala."""
    for jab in sentence.where_key(words.JAB):
        if not sentence.is_in(jab + 1, words.TAK):
            continue
        negation = next((p for p in sentence.where("negation") if p > jab + 1), None)
        if negation is None:
            raise Unplaced("jab_tak_without_na")  # "jab tak ye pakta hai": meanwhile
        following = next((g for g in sentence.groups if g.positions[0] > negation), None)
        if following and following.positions[0] == negation + 1:
            end = following.last
        else:
            end = min(negation + 1, len(sentence.keys))
        span = list(range(jab, end + 1))
        return span, *_sense(sentence, span)
    return None


def _jab_lage(sentence: _Sentence) -> tuple[list[int], str, bool] | None:
    """ "Jab jeera chatakne lage": the cue of the step before it."""
    jab = next(iter(sentence.where_key(words.JAB)), None)
    if jab is None:
        return None
    if sentence.where_key(words.TAB):
        raise Unplaced("jab_and_tab_in_one_line")  # a cue and the next step together
    following = [g for g in sentence.groups if g.positions[0] > jab]
    end = following[0].last if following else len(sentence.keys)
    span = list(range(jab, end + 1))
    return span, *_sense(sentence, span)


def _sense_led_cue(sentence: _Sentence) -> tuple[list[int], str, bool] | None:
    """A cue without "tak" or "jab", found only when a sense word names it:
    "tel chhodne lage", "jeera chatakne do", "ubaal aane do", "pyaaz gulaabi ho jaaye",
    "kachchi khushboo chali jaaye". With no sense word ("pakne do", "garam hone do")
    the line stays a cooking step."""
    trigger = _starts_or_lets(sentence) or _may_it_become(sentence)
    if trigger is None:
        return None
    first, end, walk_classes = trigger
    start = first
    while start > 1 and sentence.classes[start - 1] in walk_classes:
        start -= 1
    while start < first and sentence.classes[start] == "function":
        start += 1  # "ab" or "to" before the cue is not part of it
    span = list(range(start, end + 1))
    if any(group.kind in ADDING_KINDS | {"prep", "take"} and set(group.positions) & set(span)
           for group in sentence.groups):
        return None  # "namak swaad anusaar daala jaaye" adds salt; it is not a cue
    sense, guessed = _sense(sentence, span)
    return None if guessed else (span, sense, False)


def _starts_or_lets(sentence: _Sentence) -> tuple[int, int, frozenset] | None:
    """ "-ne lage" (starts to) or "-ne do" (let it): the "-ne" word and the end of its helpers."""
    for position in sentence.positions:
        key = sentence.key(position)
        if not key.endswith(("ने", "ne")) or key in numbers.NOT_VERBS_IN_NE:
            continue
        if not sentence.is_in(position + 1, words.STARTS | words.GIVE_AFTER_NE):
            continue
        end = position + 1
        while sentence.classes.get(end + 1) in {"aux", "kar"}:
            end += 1
        return position, end, CUE_WORD_CLASSES | {"stray_unit"}
    return None


def _may_it_become(sentence: _Sentence) -> tuple[int, int, frozenset] | None:
    """ "... ho jaaye", "... chali jaaye" at the end of the line (a trailing "to" aside)."""
    last = len(sentence.keys)
    while last > 1 and sentence.classes[last] == "function":
        last -= 1
    if not sentence.is_in(last, words.MAY_IT_GO):
        return None
    # "Chali" in "khushboo chali jaaye" is a function word, so the walk goes through them
    return last, last, CUE_WORD_CLASSES | {"verb", "stray_unit", "function"}


def _sense(sentence: _Sentence, span: list[int]) -> tuple[str, bool]:
    """(sense, guessed). The pattern alone makes a cue ("mehroon hone tak"), so a
    word missing from the tables gives look, marked as a guess for her to confirm."""
    keys = [sentence.key(p) for p in span]
    senses = {
        sense for sense, stems in words.SENSE_STEMS.items()
        for key in keys if key.startswith(stems)
    }
    if _oil_leaves(keys):
        senses.add("look")  # "tel chhod de"
    if len(senses) > 1:
        raise Unplaced("cue_sense_mixed")
    return (senses.pop(), False) if senses else ("look", True)


def _oil_leaves(keys: list[str]) -> bool:
    return any(key in words.OIL for key in keys) and any(key.startswith(words.LEAVES) for key in keys)


def _named_in_cue(sentence: _Sentence, span: list[int]) -> set[str]:
    """Words in a cue that name what is cooking: the jeera in "jab jeera chatakne lage"."""
    keys = [sentence.key(p) for p in span]
    named = set()
    for position in span:
        key = sentence.key(position)
        describes = (
            key.startswith(tuple(stem for stems in words.SENSE_STEMS.values() for stem in stems))
            or key in words.CUE_MODIFIERS
            or (key in words.OIL and _oil_leaves(keys))
        )
        if sentence.classes[position] == "content" and not describes:
            named.add(key)
    return named


def _texture_target(sentence: _Sentence) -> tuple[list[int], list[int]] | None:
    """(target words, ending words) of "... hona chahiye", "... jaisa", "aisa ho jaana chahiye"."""
    for position in sentence.positions:
        key = sentence.key(position)
        ending = None
        if key in words.TEXTURE_VERBS:
            after = [position + 1]
            if sentence.classes.get(position + 1) == "negation":  # "chipakna nahi chahiye"
                after.append(position + 2)
            if sentence.is_in(after[-1], words.SHOULD):
                ending = [position, *after]
        elif (key in words.SHOULD and sentence.is_in(position - 2, words.HO)
              and sentence.key(position - 1) in {match_key("जाना"), "jana"}):
            ending = [position - 2, position - 1, position]  # "ho jaana chahiye"
        elif key in words.LIKE and sentence.classes.get(position - 1) == "content":
            ending = [position]  # "pakode jaisa"
        if ending is None:
            continue
        start = ending[0]
        while start > 1 and sentence.classes[start - 1] in {"content", "aise", "size"}:
            start -= 1
        target = list(range(start, ending[0]))
        known = [p for p in target if _texture_family(sentence, [p]) != "unsure"]
        if known:
            target = target[target.index(known[0]):]  # "aata mulayam": the target is mulayam
        if target:
            return target, ending
    return None


def _texture_family(sentence: _Sentence, target: list[int]) -> str:
    """Optional. Unsure costs nothing: the card always shows her own words."""
    families = {
        family for family, stems in words.TEXTURE_FAMILIES.items()
        for position in target if sentence.key(position).startswith(stems)
    }
    return families.pop() if len(families) == 1 else "unsure"
