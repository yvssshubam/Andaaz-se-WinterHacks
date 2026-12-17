"""Reads the labeller's answer, retries once, and holds back what still fails.

The labeller is passed in as a function, so this works the same with Bedrock,
the rule-based labeller, or a fake one in tests.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from andaaz.checker.report import Report, check_part
from andaaz.checker.view import CheckSettings, Issue, LabelledPart, Level
from andaaz.contracts import Label, Segment, from_plain

# Called with None the first time, then with the exact error text
AskLabeller = Callable[[str | None], object]


@dataclass(frozen=True)
class NotUnderstood:
    """One entry of the "We didn't understand" list: her words and the moment."""

    segment_id: str
    her_words: str
    start: float
    end: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class CheckedPart:
    part: LabelledPart  # only labels that passed
    questions: tuple[Issue, ...]
    notes: tuple[Issue, ...]
    not_understood: tuple[NotUnderstood, ...]
    not_checked: tuple[str, ...]
    retried: bool


def read_answer(answer: object, part_number: int) -> tuple[list[Label], list[Issue]]:
    """Labels from the labeller's JSON. A label that does not fit becomes an issue."""
    raw_labels = answer.get("labels") if isinstance(answer, dict) else None
    if not isinstance(raw_labels, list):
        return [], [Issue("label_shape", Level.FAILED, 'the answer has no "labels" list.')]
    labels, issues = [], []
    for raw in raw_labels:
        try:
            labels.append(from_plain(Label, raw))
        except ValueError as error:
            segment_id = raw.get("segment_id") if isinstance(raw, dict) else None
            full_id = f"P{part_number}{segment_id}" if isinstance(segment_id, str) else None
            issues.append(Issue("label_shape", Level.FAILED, f"{error}.", full_id))
    return labels, issues


def label_and_check(
    segments: Sequence[Segment], ask_labeller: AskLabeller, settings: CheckSettings | None = None
) -> CheckedPart:
    """Label one part. A failure is retried once with the exact errors. A segment
    that still fails is held back and goes to review. It never passes unchecked."""
    if not segments:
        raise ValueError("a part with no words has nothing to label")
    part, report = _ask(segments, ask_labeller, None, settings)
    retried = False
    error_text = retry_text(report)
    if error_text:
        retried = True
        second_part, second_report = _ask(segments, ask_labeller, error_text, settings)
        if len(_failed_segments(second_report)) <= len(_failed_segments(report)):
            part, report = second_part, second_report
    return _hold_back_failures(part, report, retried)


def retry_text(report: Report) -> str | None:
    """The exact errors, for the labeller. None when there is nothing to retry."""
    if not report.failures:
        return None
    lines = ["These labels failed the checks. Return the full answer again with them fixed."]
    for issue in report.failures:
        lines.append(f"{issue.segment_id or 'answer'} [{issue.rule}]: {issue.message}")
    return "\n".join(lines)


def _ask(segments, ask_labeller, error_text, settings) -> tuple[LabelledPart, Report]:
    part_number = segments[0].part_number
    labels, shape_issues = read_answer(ask_labeller(error_text), part_number)
    part = LabelledPart(part_number, tuple(segments), tuple(labels))
    checked = check_part(part, settings)
    return part, Report((*shape_issues, *checked.issues), checked.not_checked)


def _failed_segments(report: Report) -> set[str | None]:
    return {issue.segment_id for issue in report.failures}


def _hold_back_failures(part: LabelledPart, report: Report, retried: bool) -> CheckedPart:
    failed = _failed_segments(report)
    segment_ids = {segment.full_id for segment in part.segments}
    labels = tuple(label for label in part.labels
                   if part.full_id(label.segment_id) in segment_ids - failed)
    not_understood = tuple(
        NotUnderstood(
            segment_id=segment.full_id, her_words=segment.text,
            start=segment.start, end=segment.end,
            reasons=tuple(issue.rule for issue in report.failures
                          if issue.segment_id == segment.full_id),
        )
        for segment in part.segments
        if segment.full_id in failed
    )
    return CheckedPart(
        part=LabelledPart(part.part_number, part.segments, labels),
        questions=report.questions, notes=report.notes, not_understood=not_understood,
        not_checked=report.not_checked, retried=retried,
    )
