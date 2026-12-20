"""The S07 state of a recipe: placements by time tag, pans and done moments.

One call works out all three in order, because pans follow the placements and done
moments follow the pans. Second opinions already given come from
CheckSettings.second_opinions; any move without one is asked about.
"""

from dataclasses import dataclass, field

from andaaz import done_moment, timeline, vessels
from andaaz.findings import Finding
from andaaz.second_opinion import SecondOpinion
from andaaz.view import RecipeView


@dataclass
class RecipeState:
    timeline: timeline.Timeline
    kitchen: vessels.Kitchen
    done_moments: list[done_moment.DoneMoment]
    done_findings: list[Finding] = field(default_factory=list)

    @property
    def findings(self) -> list[Finding]:
        return [*self.timeline.findings, *self.kitchen.findings, *self.done_findings]

    def questions(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.level == "question"]


def work_out(
    view: RecipeView,
    second_opinion: SecondOpinion | None = None,
    video: vessels.PanSignal | None = None,
    position: vessels.PanSignal | None = None,
) -> RecipeState:
    placed = timeline.place(view, second_opinion, dict(view.settings.second_opinions))
    video = video or (vessels.VideoVotes(view.settings.pan_votes) if view.settings.pan_votes else None)
    kitchen = vessels.track(view, placed, video, position)
    moments, findings = done_moment.find(view, placed, kitchen)
    return RecipeState(placed, kitchen, moments, findings)
