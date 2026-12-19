"""Ratios between amounts measured in the same vessel.

2 K1 rice to 4 K1 water is exactly 1:2, whatever the size of her katori.
"""

from andaaz.contracts import Line, ReadingStatus, UnitKind


def ratio_within_vessel(first: Line, second: Line) -> tuple[int, int] | None:
    """The exact ratio in whole numbers, or None when it is not certain.

    None for different or unlinked vessels, ranges, unread or replaced amounts,
    and amounts she filled differently (one heaped, one level).
    """
    if first.variable is None or first.variable != second.variable:
        return None
    for line in (first, second):
        if line.replaced_by is not None:
            return None
        amount = line.amount
        if amount is None or amount.status is not ReadingStatus.PARSED or amount.is_range:
            return None
        if amount.unit_kind is not UnitKind.VESSEL or amount.low == 0:
            return None
    if first.amount.fill is not second.amount.fill:
        return None
    ratio = first.amount.low / second.amount.low
    return ratio.numerator, ratio.denominator
