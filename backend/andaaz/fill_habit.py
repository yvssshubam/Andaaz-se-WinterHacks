"""Level or heaped? Her habit when she says no fill word (user's decision, 2026-12-19).

One pre-filled, non-blocking question per recipe for each kind of utensil: how she fills a
katori says nothing about her spoon. Until she answers, the full fill range stays. Counted
per cook like the katori rule: her final pick in each recipe, automatic after 3 recipes
that all agree, and a question every time once her picks have ever differed. A fill word
she says always wins, and liquids level themselves.
"""

from dataclasses import dataclass

from andaaz.contracts import Fill
from andaaz.kitchen_set import AUTOMATIC_AFTER
from andaaz.view import CheckSettings

CHOICES = ("level", "heaped")


@dataclass(frozen=True)
class FillHabit:
    fill: Fill = Fill.UNKNOWN  # used for the range; unknown until she answers
    automatic: bool = False  # still shown, "tap to change"
    last_pick: Fill | None = None  # pre-fills the question

    @property
    def needs_asking(self) -> bool:
        return self.fill is Fill.UNKNOWN


def fill_habit(settings: CheckSettings, unit: str) -> FillHabit:
    answer = settings.fill_answers.get(unit)
    if answer is not None:
        return FillHabit(Fill(answer))
    final = {}
    for pick in settings.fill_picks:  # oldest first
        if pick.unit == unit:
            final.pop(pick.recipe_id, None)
            final[pick.recipe_id] = pick.fill
    picks = list(final.values())
    if len(picks) >= AUTOMATIC_AFTER and len(set(picks)) == 1:
        return FillHabit(picks[0], automatic=True)
    return FillHabit(last_pick=picks[-1] if picks else None)
