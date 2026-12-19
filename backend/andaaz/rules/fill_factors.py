"""How much of the utensil her fill words mean (S08, heap ranges approved 2026-12-19).

ESTIMATES, ALWAYS RANGES. 1 is the utensil's own volume, filled level: the reference, not
an estimate. SOURCE of every heap figure: OWN GEOMETRY ESTIMATE, TO CHECK WITH WEIGHING IN
S18. It is a cone of food on the rim, at published slopes of 28 degrees (wheat) to 45 (wheat
flour) from the Engineering ToolBox. The depth of the utensil is our assumption:
- katori: 1.27 times level on a deep half sphere, up to 2.0 on a shallow one
- glass: tall and narrow, so a heap adds little
- spoon: shallow, up to the design doc's "about double"
A cup counts as a katori, the wider range, until the user decides otherwise.

Fill unknown runs from level to heaped and never quietly assumes level. Liquids level
themselves, so only "aadhi bhari" (half full) changes them.
"""

from fractions import Fraction

from andaaz.contracts import Fill

BOWL, GLASS, SPOON = "bowl", "glass", "spoon"
SHAPE_OF_UNIT = {"katori": BOWL, "katora": BOWL, "glass": GLASS, "cup": BOWL,
                 "spoon": SPOON, "ladle": SPOON}
LEVEL = (Fraction(1), Fraction(1))
HALF = (Fraction(4, 10), Fraction(6, 10))
HEAPED = {  # own geometry estimate, to check with weighing in S18
    BOWL: (Fraction(12, 10), Fraction(2)),
    GLASS: (Fraction(1), Fraction(12, 10)),
    SPOON: (Fraction(15, 10), Fraction(2)),
}


def fill_range(unit: str, fill: Fill, liquid: bool) -> tuple[Fraction, Fraction]:
    if fill is Fill.HALF:
        return HALF
    if liquid or fill is Fill.LEVEL:
        return LEVEL
    heaped = HEAPED[SHAPE_OF_UNIT[unit]]
    return heaped if fill is Fill.HEAPED else (LEVEL[0], heaped[1])
