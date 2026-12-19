"""Hindi and Hinglish number parser: the only place an amount becomes a number.

read_amounts() accounts for every number word it is given. Each one ends up in
a reading that is parsed, suspect (probably misheard), unparsed (not certain)
or not_amount (grammar, such as "ek saath"). It never guesses a value.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from andaaz.contracts import AmountReading, Fill, PackSize, ReadingStatus, UnitKind
from andaaz.rules import number_words as table
from andaaz.text import match_key

QUARTER = Fraction(1, 4)
HALF = Fraction(1, 2)

DIGITS = re.compile(r"(?:\d+|\d{1,3}(?:,\d{2,3})+)(?:\.\d+)?")
SLASH_FRACTION = re.compile(r"(\d+)/(\d+)")
WHOLE_AND_VULGAR = re.compile(r"(\d*)([½¼¾])")
DIGITS_WITH_UNIT = re.compile(r"(\d+(?:\.\d+)?)([^\d.,/½¼¾\s]+)")
DASHES = re.compile("[-\u2013\u2014]")


@dataclass(frozen=True)
class _Token:
    key: str
    position: int  # 1-based position of her word; parts of "do-teen" share one


@dataclass(frozen=True)
class _Number:
    value: Fraction
    end: int  # index of the token after it


@dataclass(frozen=True)
class _Phrase:
    """One number or a range. A phrase with an error has no usable value."""

    low: Fraction | None
    high: Fraction | None
    end: int
    error: str | None = None
    numbers: tuple[Fraction, ...] = ()


@dataclass(frozen=True)
class _Unit:
    name: str
    end: int
    size: str | None = None
    fill: Fill = Fill.UNKNOWN


def read_amounts(words: Sequence[str]) -> list[AmountReading]:
    """Read every number phrase in a list of her words, in order."""
    return _Reader(_tokenize(words)).read_all()


def amount_at(words: Sequence[str], positions: Sequence[int]) -> AmountReading | None:
    """The amount at the words the labeller pointed to, read by code.

    Returns None when there is no number there. Pointing at two different
    numbers is an error in the label, so it is never resolved by picking one.
    """
    pointed = set(positions)
    found = [reading for reading in read_amounts(words) if pointed & set(reading.positions)]
    if len(found) > 1:
        return AmountReading(
            status=ReadingStatus.UNPARSED,
            positions=tuple(sorted({p for reading in found for p in reading.positions})),
            reason="several_numbers_here",
        )
    return found[0] if found else None


def is_taken_back(words: Sequence[str], reading: AmountReading) -> bool:
    """ "2.5 nahi", "dhai katori nahi, teen": she says this amount is not it. "Nahi nahi" after
    an amount opens the correction instead, and "nahi to" means "or else". A time or a
    number of people is not an amount of anything."""
    if reading.status is ReadingStatus.NOT_AMOUNT or (
        reading.status is ReadingStatus.PARSED and not reading.is_ingredient_amount
    ):
        return False
    after = [match_key(word) for word in words[reading.positions[-1]:][:2]]
    return bool(after) and after[0] in table.NAHI and \
        not set(after[1:]) & (table.NAHI | table.TO)


def is_the_amount_taken_back(amount: AmountReading, taken: AmountReading) -> bool:
    """ "Dhai katori" and then "dhai nahi": the same number, and the same unit if she says one."""
    return (amount.low, amount.high) == (taken.low, taken.high) and \
        taken.unit in {None, amount.unit}


def variable_letter(unit: str) -> str | None:
    """K for a katori, C for a spoon, P for a pinch. None for real units."""
    return table.VARIABLE_LETTERS.get(unit)


def _tokenize(words: Sequence[str]) -> list[_Token]:
    tokens = []
    for position, word in enumerate(words, start=1):
        keys = [match_key(piece) for piece in DASHES.split(word)]
        if len(keys) < 2 or not all(_looks_like_number(key) for key in keys):
            keys = [match_key(word)]
        for key in keys:
            glued = DIGITS_WITH_UNIT.fullmatch(key)
            pieces = glued.groups() if glued and glued[2] in table.UNITS else (key,)
            tokens.extend(_Token(piece, position) for piece in pieces if piece)
    return tokens


def _digit_value(key: str) -> Fraction | None:
    if DIGITS.fullmatch(key):
        return Fraction(key.replace(",", ""))
    if (slash := SLASH_FRACTION.fullmatch(key)) and int(slash[2]):
        return Fraction(int(slash[1]), int(slash[2]))
    if mixed := WHOLE_AND_VULGAR.fullmatch(key):
        return Fraction(mixed[1] or 0) + table.VULGAR_FRACTIONS[mixed[2]]
    return None


def _cardinal(key: str) -> Fraction | None:
    if key in table.CARDINALS:
        return Fraction(table.CARDINALS[key])
    return _digit_value(key)


def _looks_like_number(key: str) -> bool:
    return (
        _cardinal(key) is not None
        or key in table.MULTIPLIERS
        or key in table.WHOLE_FRACTIONS
        or key in table.PARTS_OF_ONE
        or key in table.QUARTER_LESS
        or key in table.QUARTER_MORE
        or key in table.HALF_MORE
    )


def _is_whole(value: Fraction) -> bool:
    return value.denominator == 1


def _makes_a_range(first: Fraction, second: Fraction) -> bool:
    """ "Do teen", "dedh do" and "das pandrah" are ranges. "Ek paanch" is not."""
    if not first < second <= 2 * first:
        return False
    return (_is_whole(first) and _is_whole(second)) or second - first <= 1


def _misheard_half(value: Fraction) -> tuple[Fraction, str] | None:
    """Transcribe writes "saadhe teen" (3.5) as 35: the decimal point gets lost.

    Returns the likely amount and its Hindi words, for any two-digit number
    ending in 5. They may only pre-fill a question.
    """
    if not _is_whole(value) or not 10 <= value <= 99 or value % 10 != 5:
        return None
    tens = int(value) // 10
    names = {1: "डेढ़", 2: "ढाई", 3: "साढ़े तीन", 4: "साढ़े चार", 5: "साढ़े पाँच",
             6: "साढ़े छह", 7: "साढ़े सात", 8: "साढ़े आठ", 9: "साढ़े नौ"}
    return tens + HALF, names[tens]


def _number_word(value: Fraction) -> str:
    """The Hindi word for a small whole number, for a suggestion only."""
    names = ("एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ")
    return names[int(value) - 1] if 1 <= value <= 9 else str(value)


def _misheard_large(value: Fraction) -> tuple[Fraction | None, str] | None:
    """ "Sawa" written as 125, "paune do" as 175 (the decimal point is lost), or "do
    teen" as 23. They may only pre-fill a question."""
    if not _is_whole(value) or not 10 <= value <= 999:
        return None
    whole, rest = divmod(int(value), 100)
    if whole and rest == 25:
        return whole + QUARTER, "सवा" if whole == 1 else f"सवा {_number_word(Fraction(whole))}"
    if whole and rest == 75:
        return whole + 1 - QUARTER, f"पौने {_number_word(Fraction(whole + 1))}"
    tens, ones = divmod(int(value), 10)
    if ones == tens + 1 and value < 100:
        return None, f"{_number_word(Fraction(tens))} {_number_word(Fraction(ones))}"
    return None


class _Reader:
    def __init__(self, tokens: list[_Token]):
        self.tokens = tokens

    def key(self, index: int) -> str | None:
        return self.tokens[index].key if 0 <= index < len(self.tokens) else None

    def is_in(self, index: int, words: frozenset[str]) -> bool:
        return self.key(index) in words

    def positions(self, start: int, end: int) -> tuple[int, ...]:
        return tuple(sorted({token.position for token in self.tokens[start:end]}))

    def without_value(self, status: ReadingStatus, reason: str, start: int, end: int, **extra):
        reading = AmountReading(
            status=status, positions=self.positions(start, end), reason=reason, **extra
        )
        return reading, end

    def unparsed(self, reason: str, start: int, end: int):
        return self.without_value(ReadingStatus.UNPARSED, reason, start, end)

    def not_amount(self, reason: str, start: int, end: int):
        return self.without_value(ReadingStatus.NOT_AMOUNT, reason, start, end)

    def read_all(self) -> list[AmountReading]:
        readings = []
        index = 0
        while index < len(self.tokens):
            found = self.read_at(index)
            if found is None:
                index += 1
                continue
            reading, index = found
            readings.append(reading)
        return readings

    def read_at(self, start: int) -> tuple[AmountReading, int] | None:
        """One reading beginning at this token and the index after it, if there is one."""
        if self.is_in(start, table.DER):
            return self.read_der(start)
        if unit_full := self.read_unit_bhar(start):
            return unit_full
        if mixed_up := self.read_mixed_up(start) or self.read_lost_number(start):
            return mixed_up
        if not self.starts_number(start):
            if self.is_in(start, table.PAAV):
                return self.read_bare_paav(start)
            if self.is_in(start, table.HALF):
                return self.unparsed("half_without_number", start, start + 1)
            if any(letter.isdigit() for letter in self.key(start) or ""):
                return self.unparsed("unreadable_number", start, start + 1)
            return None
        if grammar := self.read_grammar(start):
            return grammar
        if packets := self.read_packets(start):
            return packets
        return self.read_number_and_unit(start)

    # Words that only look like numbers

    def read_der(self, start: int) -> tuple[AmountReading, int] | None:
        """ "Der katori" is probably "dedh katori". "Thodi der" is only time."""
        if self.is_in(start - 1, table.BEFORE_DER):
            return None
        unit = self.read_unit(start + 1)
        if unit is None or unit.name not in table.HOUSEHOLD_UNITS:
            return None
        if self.is_in(unit.end, table.INSIDE) or self.is_in(unit.end, table.SE):
            return None
        return self.without_value(
            ReadingStatus.SUSPECT, "likely_misheard_dedh", start, unit.end,
            unit=unit.name, unit_kind=self.kind_of(unit), unit_size=unit.size,
            suggested=Fraction(3, 2), suggested_words="डेढ़",
        )

    def read_mixed_up(self, start: int) -> tuple[AmountReading, int] | None:
        """ "Dahi katori chawal" is probably dhai, "pune do katori" paune do. "Dahi do
        katori" and "dahi katori mein" are dahi."""
        key = self.key(start)
        if key in table.MIXED_UP_BEFORE_UNIT:
            unit = self.read_unit(start + 1)
            if not self.measures_a_thing(unit):
                return None
            likely = table.MIXED_UP_BEFORE_UNIT[key]
            return self.misheard("likely_misheard_fraction", start, unit,
                                 table.MIXED_UP_VALUES[likely], likely)
        if key in table.MIXED_UP_PAUNE:
            whole = _cardinal(self.key(start + 1) or "")
            unit = self.read_unit(start + 2)
            if whole is None or not _is_whole(whole) or whole < 2 or unit is None or \
                    unit.name not in table.HOUSEHOLD_UNITS:
                return None
            return self.misheard("likely_misheard_paune", start, unit, whole - QUARTER,
                                 f"पौने {_number_word(whole)}")
        return None

    def read_lost_number(self, start: int) -> tuple[AmountReading, int] | None:
        """ "Katori chawal daalo": a unit with no number before it. The number may have
        been lost, so it is asked about. "Chammach se", "katori mein" name a tool."""
        if self.key(start) not in table.UNITS and self.key(start) not in table.UNIT_SIZES:
            return None
        if self.is_in(start - 1, table.BEFORE_UNIT_WITHOUT_NUMBER | table.KA | table.BHARI
                      | table.HUI):
            return None  # "aadhi bhari katori" is already a reading of its own
        unit = self.read_unit(start)
        if not self.measures_a_thing(unit):
            return None
        return self.misheard("unit_without_number", start, unit)

    def measures_a_thing(self, unit: _Unit | None) -> bool:
        """A household unit, then what it measures, then nothing or a verb that puts it
        in. "Chammach lagataar chalao" only stirs."""
        if unit is None or unit.name not in table.HOUSEHOLD_UNITS:
            return False
        index = unit.end
        while index < len(self.tokens) and self.names_a_thing(index) and \
                not self.starts_number(index) and self.key(index) not in table.UNITS:
            index += 1
        if not 1 <= index - unit.end <= 4:
            return False
        after = self.key(index)
        return after is None or after.startswith(tuple(table.PUTS_IN_STEMS))

    def misheard(self, reason: str, start: int, unit: _Unit, suggested: Fraction | None = None,
                 suggested_words: str | None = None) -> tuple[AmountReading, int]:
        return self.without_value(
            ReadingStatus.SUSPECT, reason, start, unit.end, unit=unit.name,
            unit_kind=self.kind_of(unit), unit_size=unit.size, suggested=suggested,
            suggested_words=suggested_words,
        )

    def read_unit_bhar(self, start: int) -> tuple[AmountReading, int] | None:
        """ "Mutthi bhar dhaniya" is one handful. "Katori bhar ke" gives no count."""
        unit = table.UNITS.get(self.key(start) or "")
        if unit not in table.HOUSEHOLD_UNITS and unit != "paav":
            return None
        if not self.is_in(start + 1, table.BHAR) or self.is_in(start + 2, table.KE_AFTER_BHAR):
            return None
        after = self.key(start + 2)
        if after is None or after in table.PARTICLES or after in table.VERBS or after[-1:] == "ो":
            return None
        return self.parsed(Fraction(1), Fraction(1), _Unit(unit, start + 2), start)

    def read_bare_paav(self, start: int) -> tuple[AmountReading, int]:
        if self.is_in(start + 1, table.BREAD_AFTER_PAAV):
            return self.not_amount("bread", start, start + 1)
        return self.unparsed("paav_weight_or_bread", start, start + 1)

    def read_grammar(self, start: int) -> tuple[AmountReading, int] | None:
        if self.cardinal_is(start, 1):
            if self.cardinal_is(start + 1, 1):
                if self.written_as_digit_and_word(start) and self.read_household(start + 2):
                    # "Ek 1 chammach tel": a word was lost between them ("ek bada chammach")
                    return self.unparsed("numbers_do_not_combine", start,
                                         self.end_with_unit(start + 2))
                return self.not_amount("one_by_one", start, start + 2)
            if self.is_in(start + 1, table.AFTER_IDIOM_EK):
                return self.not_amount("idiom", start, start + 2)
        if self.is_in(start, table.HALF) and self.is_in(start + 1, table.AFTER_STATE_HALF):
            return self.not_amount("half_cooked", start, start + 2)
        if self.is_in(start, table.DO_IS_A_WORD):
            return self.read_do(start)
        return None

    def written_as_digit_and_word(self, start: int) -> bool:
        return (self.key(start) == "1") != (self.key(start + 1) == "1")

    def read_household(self, start: int) -> _Unit | None:
        unit = self.read_unit(start)
        return unit if unit and unit.name in table.HOUSEHOLD_UNITS else None

    def read_do(self, start: int) -> tuple[AmountReading, int] | None:
        """Decide if "do" is 2 or "give / let". None means it is the number."""
        before = self.key(start - 1) or ""
        after = start + 1
        unit = self.read_unit(after)
        after_number = self.starts_number(after)
        ends_like_verb = before.endswith(("ने", "ne")) and before not in table.NOT_VERBS_IN_NE
        if before in table.VERB_STEMS or ends_like_verb:
            container = unit and (
                self.is_in(unit.end, table.INSIDE) or self.is_in(unit.end, table.SE)
            )
            phrase = self.read_phrase(start)
            could_be_two = (unit and not container) or (after_number and phrase.error is None)
            if not could_be_two:
                return self.not_amount("do_means_give", start, after)
            end = self.end_with_unit(phrase.end)
            return self.unparsed("do_give_or_two", start, end)
        if unit or after_number:
            return None
        if before in table.GIVEN_THINGS:
            return self.not_amount("do_means_give", start, after)
        if self.is_in(after, table.SE | table.YA) and self.starts_number(after + 1):
            return None
        if self.key(after) is None or self.is_in(after, table.PARTICLES):
            return self.unparsed("do_give_or_two", start, after)
        return None

    def cardinal_is(self, index: int, value: int) -> bool:
        key = self.key(index)
        return key is not None and _cardinal(key) == value

    # Numbers

    def starts_number(self, index: int) -> bool:
        key = self.key(index)
        if key is None:
            return False
        if key in table.HALF and self.is_in(index + 1, table.BHARI | table.BHAR):
            return False  # "aadhi bhari" says how full, not how many
        if key in table.PAAV:
            return self.paav_is_quarter(index)
        return _looks_like_number(key)

    def paav_is_quarter(self, index: int) -> bool:
        """ "Paav kilo", "paav chammach": a quarter of the unit that follows."""
        unit = self.read_unit(index + 1)
        return unit is not None and unit.name != "paav"

    def read_number(self, start: int) -> _Number | str:
        """One number, or the reason it could not be read."""
        key = self.key(start)
        following = self.key(start + 1) or ""
        following_whole = _cardinal(following)
        if following_whole is not None and not _is_whole(following_whole):
            following_whole = None

        if key in table.QUARTER_LESS:
            if following in table.MULTIPLIERS:
                return self.scale(1 - QUARTER, start + 1)
            if not following_whole:
                return "number_missing_after_paune"
            return self.scale(following_whole - QUARTER, start + 2)
        if key in table.QUARTER_MORE:
            if following_whole:
                return self.scale(following_whole + QUARTER, start + 2)
            return self.scale(1 + QUARTER, start + 1)
        if key in table.HALF_MORE:
            # "Saadhe ek" and "saadhe do" are not said: those are dedh and dhai.
            if not following_whole or following_whole < 3:
                return "number_missing_after_saadhe"
            return self.scale(following_whole + HALF, start + 2)
        if key in table.PAAV:
            return _Number(QUARTER, start + 1)
        if key in table.WHOLE_FRACTIONS:
            return self.scale(table.WHOLE_FRACTIONS[key], start + 1)
        if key in table.PARTS_OF_ONE:
            return _Number(table.PARTS_OF_ONE[key], start + 1)
        if key in table.MULTIPLIERS:
            return self.scale(Fraction(1), start)

        value = _cardinal(key)
        if following in table.PARTS_OF_ONE:
            return _Number(value * table.PARTS_OF_ONE[following], start + 2)
        if (
            _is_whole(value)
            and SLASH_FRACTION.fullmatch(following)
            and _digit_value(following) is not None
            and _digit_value(following) < 1
        ):
            return _Number(value + _digit_value(following), start + 2)  # "1 1/2"
        return self.scale(value, start + 1)

    def scale(self, value: Fraction, end: int) -> _Number:
        """Apply sau and hazaar, then what is left over: "do sau pachaas"."""
        while self.key(end) in table.MULTIPLIERS:
            multiplier = table.MULTIPLIERS[self.key(end)]
            value, end = value * multiplier, end + 1
            if _is_whole(value) and self.starts_number(end):
                rest = self.read_number(end)
                if isinstance(rest, _Number) and _is_whole(rest.value) and rest.value < multiplier:
                    return _Number(value + rest.value, rest.end)
        return _Number(value, end)

    def read_phrase(self, start: int) -> _Phrase:
        """One number, or a range: "do teen", "do se teen", "do ya teen"."""
        first = self.read_number(start)
        if isinstance(first, str):
            return _Phrase(None, None, start + 1, error=first)

        second_start = first.end
        joined = self.is_in(first.end, table.SE | table.YA) and self.starts_number(first.end + 1)
        if joined:
            second_start += 1
        if not self.starts_number(second_start):
            return _Phrase(first.value, first.value, first.end, numbers=(first.value,))

        second = self.read_number(second_start)
        if isinstance(second, str):
            return _Phrase(None, None, second_start + 1, error=second)
        end = second.end
        if self.starts_number(end):
            while self.starts_number(end):
                following = self.read_number(end)
                end = following.end if isinstance(following, _Number) else end + 1
            return _Phrase(None, None, end, error="numbers_do_not_combine")
        is_range = (
            first.value < second.value if joined else _makes_a_range(first.value, second.value)
        )
        if not is_range:
            return _Phrase(None, None, end, error="numbers_do_not_combine")
        return _Phrase(first.value, second.value, end, numbers=(first.value, second.value))

    # Units

    def read_unit(self, start: int) -> _Unit | None:
        """The unit at this point, past words like "bade", "chai ke" and "bhari hui"."""
        index = start
        size = None
        fill = Fill.UNKNOWN
        while (key := self.key(index)) is not None:
            if key in table.SERVING and self.key(index + 1) is not None and \
                    not self.is_in(index + 1, table.AFTER_SERVING):
                return None
            if key in table.UNITS:
                return _Unit(table.UNITS[key], index + 1, size, fill)
            if key in table.UNIT_SIZES:
                size = table.UNIT_SIZES[key]
                index += 1
            elif key in table.SIZE_BEFORE_KA and self.is_in(index + 1, table.KA):
                size = table.SIZE_BEFORE_KA[key]
                index += 2
            elif key in table.HALF and self.is_in(index + 1, table.BHARI):
                fill = Fill.HALF
                index += 2
            elif key in table.BHARI or key in table.HUI:
                index += 1
            elif key in table.LEVEL:
                fill = Fill.LEVEL
                index += 1
            elif key in table.HEAPED:
                fill = Fill.HEAPED
                index += 1
            else:
                return None
        return None

    def end_with_unit(self, index: int) -> int:
        unit = self.read_unit(index)
        return unit.end if unit else index

    def read_fill_after(self, unit: _Unit) -> _Unit:
        """Fill words said after the unit: "do chammach bhar ke"."""
        index = unit.end
        fill = Fill.HEAPED
        if self.is_in(index, table.HALF) and self.is_in(index + 1, table.BHARI | table.BHAR):
            fill = Fill.HALF
            index += 1
            if self.is_in(index, table.BHARI):
                return _Unit(unit.name, index + 1, unit.size, fill)
        if self.is_in(index, table.BHAR_KE):
            return _Unit(unit.name, index + 1, unit.size, fill)
        if self.is_in(index, table.BHAR) and self.is_in(index + 1, table.KE_AFTER_BHAR):
            return _Unit(unit.name, index + 2, unit.size, fill)
        if self.is_in(index, table.LEVEL):
            return _Unit(unit.name, index + 1, unit.size, Fill.LEVEL)
        if self.is_in(index, table.BHAR):
            return _Unit(unit.name, index + 1, unit.size, unit.fill)
        return unit

    @staticmethod
    def kind_of(unit: _Unit) -> UnitKind:
        return UnitKind(table.UNIT_KINDS[unit.name])

    def parsed(self, low, high, unit: _Unit, start: int, **extra) -> tuple[AmountReading, int]:
        reading = AmountReading(
            status=ReadingStatus.PARSED, positions=self.positions(start, unit.end),
            low=low, high=high, unit=unit.name, unit_kind=self.kind_of(unit),
            unit_size=unit.size, fill=unit.fill, **extra,
        )
        return reading, unit.end

    # Whole phrases

    def read_packets(self, start: int) -> tuple[AmountReading, int] | None:
        """ "Ek 200 gram ka packet": one packet, with its printed weight."""
        count = self.read_number(start)
        if isinstance(count, str) or not _is_whole(count.value):
            return None
        if not self.starts_number(count.end):
            return None
        weight = self.read_number(count.end)
        if isinstance(weight, str):
            return None
        unit = self.read_unit(weight.end)
        if unit is None or self.kind_of(unit) is not UnitKind.REAL:
            return None
        end = unit.end + 1 if self.is_in(unit.end, table.KA) else unit.end
        if table.UNITS.get(self.key(end) or "") != "packet":
            return None
        return self.parsed(
            count.value, count.value, _Unit("packet", end + 1), start,
            pack_size=PackSize(weight.value, unit.name),
        )

    def read_number_and_unit(self, start: int) -> tuple[AmountReading, int]:
        phrase = self.read_phrase(start)
        if phrase.error:
            return self.unparsed(phrase.error, start, self.end_with_unit(phrase.end))
        unit = self.read_unit(phrase.end)
        if unit is None:
            if self.is_in(phrase.end, table.MIXED_UP_CHUTKI) and self.names_a_thing(phrase.end + 1):
                return self.misheard("likely_misheard_chutki", start,
                                     _Unit("pinch", phrase.end + 1), suggested_words="चुटकी")
            return self.read_without_unit(phrase, start)

        if unit.name in table.HOUSEHOLD_UNITS:
            if any(_misheard_half(number) for number in phrase.numbers):
                return self.likely_misheard(phrase, unit, start)
            unit = self.read_fill_after(unit)
            if container := self.read_container(phrase, unit, start):
                return container
            if phrase.high >= table.LARGE_HOUSEHOLD_COUNT:
                suggested = _misheard_large(phrase.low) if len(phrase.numbers) == 1 else None
                return self.misheard("likely_misheard_large", start, unit, *(suggested or ()))
        if unit.name == "paav":
            return self.read_paav(phrase, unit, start)
        packets_follow = self.is_in(unit.end, table.KE_PLURAL) and (
            table.UNITS.get(self.key(unit.end + 1) or "") == "packet"
        )
        if self.kind_of(unit) is UnitKind.REAL and packets_follow:
            return self.unparsed("number_of_packets_missing", start, unit.end + 2)
        if compound := self.read_compound(phrase, unit, start):
            return compound
        return self.parsed(phrase.low, phrase.high, unit, start)

    def likely_misheard(self, phrase: _Phrase, unit: _Unit, start: int):
        suggested, suggested_words = None, None
        if len(phrase.numbers) == 1:
            suggested, suggested_words = _misheard_half(phrase.low)
        return self.without_value(
            ReadingStatus.SUSPECT, "likely_misheard_half", start, unit.end,
            unit=unit.name, unit_kind=self.kind_of(unit), unit_size=unit.size,
            suggested=suggested, suggested_words=suggested_words,
        )

    def read_container(self, phrase: _Phrase, unit: _Unit, start: int):
        """ "Ek katori mein dahi lo" names a bowl. It is not one katori of dahi."""
        after = unit.end + 1
        if self.is_in(after, table.A_LITTLE):
            after += 1  # "se thoda zyada"
        is_limit = self.is_in(after, table.MORE_OR_LESS)
        if self.is_in(unit.end, table.INSIDE) and not self.is_in(unit.end + 1, table.SE):
            reason = "container"
        elif self.is_in(unit.end, table.SE) and not is_limit:
            reason = "tool"
        elif self.is_in(unit.end, table.INSIDE | table.SE):
            return self.unparsed("part_or_limit", start, after + 1)
        else:
            return None
        if phrase.low == phrase.high and _is_whole(phrase.low):
            return self.not_amount(reason, start, unit.end)
        return self.unparsed(reason, start, unit.end)

    def read_paav(self, phrase: _Phrase, unit: _Unit, start: int):
        """A paav is a weight ("ek paav aloo") but also a bread ("do paav")."""
        is_weight = self.names_a_thing(unit.end) and (
            phrase.high <= 1 or not _is_whole(phrase.low) or self.is_in(unit.end, table.BHAR)
        )
        if not is_weight:
            return self.unparsed("paav_weight_or_bread", start, unit.end)
        return self.parsed(phrase.low, phrase.high, unit, start)

    def read_compound(self, phrase: _Phrase, unit: _Unit, start: int):
        """ "Ek kilo do sau gram" is one amount: 1200 gram."""
        if phrase.low != phrase.high or not self.starts_number(unit.end):
            return None
        rest = self.read_number(unit.end)
        if isinstance(rest, str):
            return None
        smaller = self.read_unit(rest.end)
        size = table.COMPOUND_UNITS.get((unit.name, smaller.name)) if smaller else None
        if size is None or rest.value >= size:
            return None
        total = phrase.low * size + rest.value
        return self.parsed(total, total, smaller, start)

    def read_without_unit(self, phrase: _Phrase, start: int):
        end = phrase.end
        if self.is_in(end, table.DIVISIONS):
            return self.not_amount("division", start, end + 1)
        one_and = phrase.high == 1 and self.key(end + 1) is not None  # "ek aur pyaaz"
        if self.is_in(end, table.AND) and (
            one_and or self.read_unit(end + 1) or self.is_verb(end + 1)
        ):
            return self.unparsed("one_more", start, self.end_with_unit(end + 1))
        thing = end
        while self.is_in(thing, frozenset(table.UNIT_SIZES)):
            thing += 1
        if self.is_in(thing, table.COOKWARE) and _is_whole(phrase.low):
            return self.not_amount("cookware", start, end)
        kind = UnitKind.COUNT if self.names_a_thing(end) else UnitKind.NOT_STATED
        reading = AmountReading(
            status=ReadingStatus.PARSED, positions=self.positions(start, end),
            low=phrase.low, high=phrase.high, unit_kind=kind,
        )
        return reading, end

    def is_verb(self, index: int) -> bool:
        key = self.key(index) or ""
        return key in table.VERBS or key.endswith(("ो", "ओ"))

    def names_a_thing(self, index: int) -> bool:
        key = self.key(index)
        return key is not None and key not in table.PARTICLES and not self.is_verb(index)
