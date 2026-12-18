"""The labeller, as the pipeline sees it: one setting picks which one answers.

LABELLER (environment variable, set in template.yaml) is one of:
- rules: the rule-based labeller (default). Bedrock is blocked on this account.
- stub: returns no labels at all, so every segment goes to "We didn't understand".
- bedrock: Nova Micro through the Converse API. NOT BUILT YET (S06): it raises.

Every labeller returns the same raw answer: {"labeller", "labeller_status", "labels"}.
The answer is never trusted here; the checker reads it.
"""

import os
from collections.abc import Sequence

from andaaz import labeller_rules
from andaaz.contracts import Segment

SETTING = "LABELLER"
DEFAULT = "rules"
CHOICES = ("rules", "stub", "bedrock")

STUB_NAME = "stub"
STUB_STATUS = "not_wired"


def chosen() -> str:
    choice = os.environ.get(SETTING, DEFAULT).strip().lower()
    if choice not in CHOICES:
        raise ValueError(f"{SETTING} is {choice!r}; it must be one of {', '.join(CHOICES)}")
    return choice


def label_segments(segments: Sequence[Segment], error_text: str | None = None) -> dict:
    """The labeller's raw answer for one part. error_text is set on the one retry."""
    choice = chosen()
    if choice == "rules":
        return labeller_rules.label_segments(segments, error_text)
    if choice == "stub":
        return label_nothing(segments, error_text)
    raise NotImplementedError("the Bedrock labeller is not built yet (S06); set LABELLER=rules")


def label_nothing(segments: Sequence[Segment], error_text: str | None = None) -> dict:
    """No labels, and it says so. It never invents any."""
    return {"labeller": STUB_NAME, "labeller_status": STUB_STATUS, "labels": []}
