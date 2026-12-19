"""Grams about to be shown are worked out again here. Anything that differs fails."""

from collections.abc import Iterable, Mapping

from andaaz.card import CardAmount, card_amount
from andaaz.checker.view import Issue, Level
from andaaz.contracts import Line
from andaaz.grams import GramRange, GramsEngine, NoGrams
from andaaz.sizes import UtensilLink


def check_grams(
    engine: GramsEngine,
    lines: Iterable[Line],
    shown: Mapping[int, GramRange],
    links: Mapping[int, UtensilLink] | None = None,
) -> list[Issue]:
    """shown: grams by line number, as they were stored or are about to be published."""
    links = links or {}
    by_number = {line.line_number: line for line in lines}
    issues = []
    for number, grams in shown.items():
        line = by_number.get(number)
        if line is None:
            issues.append(Issue("grams_have_a_line", Level.FAILED,
                                f"grams for line {number}, which does not exist."))
            continue
        expected = engine.for_line(line, links.get(number))
        if isinstance(expected, NoGrams):
            message = f"line {number} may not show grams: {expected.reason.value}."
        elif expected != grams:
            message = f"line {number} shows {grams.text}, but it works out to {expected.text}."
        else:
            continue
        issues.append(engine.view.issue("grams_are_backed", Level.FAILED, line.segment_id, message))
    return issues


def check_cards(
    engine: GramsEngine,
    lines: Iterable[Line],
    cards: Mapping[int, CardAmount],
    links: Mapping[int, UtensilLink] | None = None,
) -> list[Issue]:
    """What the card shows is worked out again: grams on a range that is too wide, a middle
    value or a narrowed range all fail. So does any card for a line she corrected."""
    links = links or {}
    on_card = [line for line in lines if line.line_number in cards]
    replaced = [line for line in on_card if engine.is_replaced(line)]
    issues = [engine.view.issue("replaced_line_on_card", Level.FAILED, line.segment_id,
                                f"line {line.line_number} was corrected: the card shows her "
                                "final amount only.")
              for line in replaced]
    return issues + [engine.view.issue("card_shows_what_is_known", Level.FAILED, line.segment_id,
                              f"line {line.line_number} should show {expected}.")
            for line in on_card if line not in replaced
            for expected in [card_amount(engine, line,
                                         engine.for_line(line, links.get(line.line_number)))]
            if cards[line.line_number] != expected]
