"""The labeller, as the pipeline sees it.

NOT BUILT YET (S05 writes the prompt, S06 wires Bedrock). Bedrock is blocked on
this account, so this returns no labels at all. It never invents any: with no
labels the checker puts every segment on the "We didn't understand" list, which
is the true state of a part nobody has labelled.
"""

from collections.abc import Sequence

from andaaz.contracts import Segment

LABELLER_NAME = "stub"
STATUS = "not_wired"


def label_segments(segments: Sequence[Segment], error_text: str | None = None) -> dict:
    """The labeller's raw answer for one part. error_text is set on the one retry."""
    return {"labeller": LABELLER_NAME, "labeller_status": STATUS, "labels": []}
