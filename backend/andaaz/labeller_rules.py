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

from andaaz.contracts import ReadingStatus, Segment, UnitKind
from andaaz.numbers import read_amounts
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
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


class Unplaced(Exception):
    """This segment gets no label. The message is the reason."""


@dataclass
class _Group:
    """One verb with the helper words after it: "daal dete hain", "garam hone do"."""

    kind: str  # add, prep, cook, take, become, done, other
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
    unsure_reading: str | None = field(init=False)
    verb_info: dict[int, tuple[str, str]] = field(init=False)  # position -> (kind, ending)
    groups: list[_Group] = field(init=False)

    def __post_init__(self):
        self.keys = [match_key(word.text) for word in self.segment.words]
        self.classes, self.verb_info = {}, {}
        self.amounts, self.numbers, self.unsure_reading = [], [], None
        self._read_numbers()
        for position in self.positions:
            if position not in self.classes:
                self.classes[position] = self._word_class(position)
        self.groups = self._verb_groups()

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
        for reading in read_amounts([word.text for word in self.segment.words]):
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
        verb = self._verb(key)
        if verb:
            self.verb_info[position] = verb
            return "verb" if verb[1] or self._helper_follows(position) else "bare_verb"
        if key in words.STATE_ACTIONS and self.is_in(position + 1, words.KAR | words.HO):
            return "state"
        if key in numbers.UNITS:
            return "stray_unit"
        if key in numbers.UNIT_SIZES or key in words.SECOND_PAN:
            return "size"
        if key in words.FUNCTION_WORDS or key in words.NUMBER_WORDS:
            return "function"
        return "content"

    @staticmethod
    def _verb(key: str) -> tuple[str, str] | None:
        """(kind, ending) when the word is a known verb stem with a known ending."""
        if key in words.COME_WORDS:
            return "other", "ne"
        stem_tables = (
            (words.ADD_STEMS, "add"), (words.PREP_STEMS, "prep"),
            (words.COOK_STEMS, "cook"), (words.OTHER_STEMS, "other"),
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
        return self._join_conjunctive(groups)

    def _group_at(self, start: int) -> _Group | None:
        word_class = self.classes[start]
        if word_class == "verb":
            kind, ending = self.verb_info[start]
            group = _Group(kind, [start], start, ending)
        elif word_class == "state":
            group = _Group(words.STATE_ACTIONS[self.key(start)], [start, start + 1], start + 1)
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
                kind = next(k for k in ("other", "take", "add", "prep", "cook", group.kind)
                            if k in kinds)
                joined[-1] = _Group(kind, previous.positions + group.positions, group.main,
                                    group.ending)
            else:
                joined.append(group)
        return joined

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
        for segment in segments:
            sentence = _Sentence(segment)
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
        if _opens_correction(sentence):
            if sentence.amounts:
                return self.correction(sentence)
            if sentence.has("negation"):
                raise Unplaced("correction_without_amount")
        for rule in (self.not_about_recipe, self.cue, self.texture):
            label = rule(sentence)
            if label:
                return label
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
        }
        label.update(self.pan(sentence))
        for name, value in fields.items():
            label[name] = sorted(set(value)) if name.endswith("_words") else value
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
            if len(run) > MOST_INGREDIENT_WORDS:
                raise Unplaced("ingredient_name_too_long")
            if sentence.is_in(run[-1] + 1, words.PLACE_AFTER):
                raise Unplaced("names_a_place_not_a_pan")  # "tel mein", "dal mein"
        if not amounts:
            _joined_by_aur(sentence, runs)
            return [_item(run, ()) for run in runs]
        if not runs:
            if need_ingredient:
                raise Unplaced("amount_without_ingredient")
            if len(amounts) > 1:
                raise Unplaced("several_amounts")
            return [_item((), amounts[0])]
        if len(amounts) == 1 and len(runs) == 1:
            return [_item(runs[0], amounts[0])]
        if len(amounts) != len(runs):
            raise Unplaced("amounts_and_ingredients_do_not_pair")
        spans = sorted([("A", span) for span in amounts] + [("C", run) for run in runs],
                       key=lambda entry: entry[1][0])
        order = "".join(kind for kind, _ in spans)
        if order not in {"AC" * len(runs), "CA" * len(runs)}:
            raise Unplaced("amounts_and_ingredients_do_not_pair")
        pairs = [dict(spans[n:n + 2]) for n in range(0, len(spans), 2)]
        return [_item(pair["C"], pair["A"]) for pair in pairs]

    def step_before(self, sentence: _Sentence, vessel: str | None) -> str | None:
        """The nearest earlier step in this part that a cue can belong to.

        Prep and lines not about the recipe are skipped. Anything else (an
        unplaced line, a promise, a correction) stops the search, because the
        right step might be hidden there.
        """
        number = sentence.number - 1
        while number in self.sentences:
            label = self.by_number.get(number)
            if label is None:
                return None
            if label["type"] in {"not_about_recipe", "meanwhile_prep"}:
                number -= 1
                continue
            is_step = label["time_tag"] == "now" and self.actions.get(number) in {
                "add", "cook", "become",
            }
            other_pan = vessel and label["vessel"] and label["vessel"] != vessel
            return f"S{number}" if is_step and not other_pan else None
        return None

    def ingredients_so_far(self) -> set[tuple[str, ...]]:
        found = set()
        for number, label in self.by_number.items():
            sentence = self.sentences[number]
            for item in label["items"]:
                found.add(tuple(sentence.key(p) for p in item["ingredient_words"]))
        return found

    # The rules, tried in order

    def correction(self, sentence: _Sentence) -> dict:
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
                              linked_segment=self.corrected_segment(sentence, named))

    def corrected_segment(self, sentence: _Sentence, named: list[str]) -> str | None:
        """With no ingredient named, the last amount before it. Otherwise the last
        line with that same ingredient, or None for the join pass to find."""
        for number in range(sentence.number - 1, 0, -1):
            earlier = self.sentences.get(number)
            if earlier is None or not earlier.amounts:
                continue
            if not named:
                return f"S{number}"
            for item in self.by_number.get(number, {}).get("items", []):
                if [earlier.key(p) for p in item["ingredient_words"]] == named:
                    return f"S{number}"
        return None

    def not_about_recipe(self, sentence: _Sentence) -> dict | None:
        """ "4 logon ke liye", "aaj hum matar pulao banayenge", greetings."""
        if sentence.amounts:
            return None
        people = [r for r in sentence.numbers if r.unit_kind is UnitKind.PEOPLE]
        others = [p for p in sentence.positions if sentence.classes[p] != "number"]
        servings = (
            len(people) == len(sentence.numbers) == 1
            and sentence.where_key(words.FOR)
            and all(sentence.classes[p] == "function" or sentence.is_in(p, words.FOR)
                    for p in others)
        )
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
        if servings or intro or greeting:
            return self.new_label(sentence, "not_about_recipe")
        return None

    def cue(self, sentence: _Sentence) -> dict | None:
        """ "Sunehra hone tak", "jab tak tel na chhode", "jab jeera chatakne lage", "teen seeti"."""
        found = _hone_tak(sentence) or _jab_tak_na(sentence) or _jab_lage(sentence)
        if found is None:
            whistles = [r for r in sentence.numbers if r.unit == "whistle"]
            if not whistles:
                return None
            if len(whistles) > 1:
                raise Unplaced("several_whistle_counts")
            found = list(whistles[0].positions), "sound"
        span, sense = found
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
        )
        label["linked_segment"] = self.step_before(sentence, label["vessel"])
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
        if group.kind in {"add", "take"}:
            return self.add_line(sentence, group, tense)
        if group.kind == "prep":
            return self.prep_line(sentence, group, tense)
        return self.cook_line(sentence, group, tense)

    def add_line(self, sentence: _Sentence, group: _Group, tense: str) -> dict:
        tag, tag_words = _add_time_tag(sentence, group, tense)
        items = self.items(sentence)
        taste = _taste_cue(sentence)
        has_amount = any(item["amount_words"] for item in items)
        # A promise ("baad mein daalenge") adds nothing yet
        adds = group.kind == "add" and tag != "later"
        label = self.new_label(
            sentence, "ingredient_amount" if has_amount or taste else "step",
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
        """Cooking without adding: "thodi der pakao", "ghee garam hone do", "ho gaya"."""
        if sentence.amounts:
            raise Unplaced("cooking_line_with_an_amount")
        if sentence.has("taste", "forgot", "subject"):
            raise Unplaced("cooking_line_unclear")
        if group.kind == "done" and tense == "past":
            tense = "present"  # "ho gaya" is said about now
        tag, tag_words = _now_or_later(sentence, tense)
        return self.new_label(sentence, "step", time_tag=tag, time_tag_words=tag_words,
                              action_words=sentence.action_words(group))

    def verbless_line(self, sentence: _Sentence) -> dict | None:
        """ "Namak do chammach", or "aur 35 katori paani" carrying on the add before it."""
        if sentence.groups or sentence.has("forgot", "subject", "ho", "kar"):
            return None
        items = self.items(sentence)
        taste = _taste_cue(sentence)
        continues = self.continues_add(sentence)
        if not items or not (sentence.amounts or taste or continues):
            raise Unplaced("ingredient_without_amount_or_action")
        label_type = "ingredient_amount" if sentence.amounts or taste else "step"
        if not continues:
            # She gave the amount but no action, so neither time nor pan is claimed
            return self.new_label(sentence, label_type, items=items, **taste)
        label = self.new_label(sentence, label_type, time_tag="now", vessel_event="add",
                               items=items, **taste)
        if not label["vessel_words"]:
            label["vessel"] = self.by_number[sentence.number - 1]["vessel"]
        self.actions[sentence.number] = "add"
        return label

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


def _item(ingredient: tuple[int, ...], amount: tuple[int, ...]) -> dict:
    return {"ingredient_words": list(ingredient), "amount_words": list(amount)}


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
    for first, second in zip(runs, runs[1:], strict=False):
        between = range(first[-1] + 1, second[0])
        if not between or any(sentence.classes[p] != "and" for p in between):
            raise Unplaced("ingredients_not_joined_by_aur")


def _taste_cue(sentence: _Sentence) -> dict:
    """ "Swaad anusaar", "chakh ke": a taste cue in her words."""
    taste = sentence.where("taste")
    if not taste:
        return {}
    span = list(range(taste[0], taste[-1] + 1))
    if sentence.is_in(span[-1] + 1, words.CONJUNCTIVE):
        span.append(span[-1] + 1)
    if any(sentence.classes[p] not in {"taste", "function"} for p in span):
        raise Unplaced("taste_words_split")
    return {"cue_sense": "taste", "cue_words": span}


def _later_words(sentence: _Sentence) -> list[int]:
    """ "Baad mein", "aakhir mein"."""
    for position in sentence.where_key(words.LATER_FIRST):
        if sentence.is_in(position + 1, numbers.INSIDE):
            return [position, position + 1]
    return []


def _earlier_words(sentence: _Sentence) -> list[int]:
    """ "Pehle", but not "pehle se" (done before she started)."""
    return [p for p in sentence.where_key(words.EARLIER) if not sentence.is_in(p + 1, numbers.SE)]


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
    if tense == "past_perfect":
        return "earlier", [*earlier, *was]  # "jeera pehle daala tha"
    if _overnight_words(sentence):
        raise Unplaced("overnight_with_an_add")
    if earlier and tense == "present" and not sentence.where_key(words.NOW):
        return "now", []  # "pehle jeera daalo": first of all, now
    return _now_or_later(sentence, tense)


def _hone_tak(sentence: _Sentence) -> tuple[list[int], str] | None:
    """ "Sunehra hone tak", "tel chhodne tak": the words before "-ne tak"."""
    for tak in sentence.where_key(words.TAK):
        if sentence.is_in(tak - 1, words.TAB | words.JAB):
            continue
        verb = tak - 1
        if not (sentence.key(verb) or "").endswith(("ने", "ne")):
            continue
        start = verb
        while start > 1 and sentence.classes[start - 1] in CUE_WORD_CLASSES:
            start -= 1
        span = list(range(start, tak + 1))
        return span, _sense(sentence, span)
    return None


def _jab_tak_na(sentence: _Sentence) -> tuple[list[int], str] | None:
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
        return span, _sense(sentence, span)
    return None


def _jab_lage(sentence: _Sentence) -> tuple[list[int], str] | None:
    """ "Jab jeera chatakne lage": the cue of the step before it."""
    jab = next(iter(sentence.where_key(words.JAB)), None)
    if jab is None:
        return None
    if sentence.where_key(words.TAB):
        raise Unplaced("jab_and_tab_in_one_line")  # a cue and the next step together
    following = [g for g in sentence.groups if g.positions[0] > jab]
    end = following[0].last if following else len(sentence.keys)
    span = list(range(jab, end + 1))
    return span, _sense(sentence, span)


def _sense(sentence: _Sentence, span: list[int]) -> str:
    keys = [sentence.key(p) for p in span]
    senses = {
        sense for sense, stems in words.SENSE_STEMS.items()
        for key in keys if key.startswith(stems)
    }
    if any(key in words.OIL for key in keys) and any(key.startswith(words.LEAVES) for key in keys):
        senses.add("look")  # "tel chhod de"
    if len(senses) != 1:
        raise Unplaced("cue_sense_unknown" if not senses else "cue_sense_mixed")
    return senses.pop()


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
        if start < ending[0]:
            return list(range(start, ending[0])), ending
    return None


def _texture_family(sentence: _Sentence, target: list[int]) -> str:
    """Optional. Unsure costs nothing: the card always shows her own words."""
    families = {
        family for family, stems in words.TEXTURE_FAMILIES.items()
        for position in target if sentence.key(position).startswith(stems)
    }
    return families.pop() if len(families) == 1 else "unsure"
