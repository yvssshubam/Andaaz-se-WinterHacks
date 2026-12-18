"""Scores a labeller on labeller_sentences.yaml. No AWS: the labeller is passed in.

Used by tests/unit/test_labeller_eval.py (rule-based labeller) and by
scripts/run_labeller_eval.py (Bedrock, run on purpose only).

A case is right when every expected field matches, abstained when the labeller
gave the sentence no label (it goes to "We didn't understand"), wrong otherwise.
Invented values must be 0: an amount pointed at that the expected label does
not have, or any checker failure that means something not in her words.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from andaaz.checker import LabelledPart, check_part, read_answer
from andaaz.contracts import Segment, Word

CASES_PATH = Path(__file__).with_name("labeller_sentences.yaml")
# Checker rules whose failure means a label claims something her words do not say
INVENTED_RULES = frozenset({
    "positions_exist", "amount_from_parser", "ingredient_in_her_words",
    "amount_by_its_ingredient", "link_exists", "label_is_complete", "label_shape",
})

Labeller = Callable[[Sequence[Segment]], dict]


@dataclass
class CaseResult:
    case_id: str
    outcome: str  # right, wrong, abstained
    wrong_fields: list[str] = field(default_factory=list)
    invented: list[str] = field(default_factory=list)


@dataclass
class Summary:
    results: list[CaseResult]

    def count(self, outcome: str) -> int:
        return sum(result.outcome == outcome for result in self.results)

    @property
    def invented_values(self) -> int:
        return sum(len(result.invented) for result in self.results)

    def report(self) -> str:
        total = len(self.results)
        lines = [(
            f"cases {total}: right {self.count('right')}, wrong {self.count('wrong')}, "
            f"abstained {self.count('abstained')}; label accuracy "
            f"{self.count('right') / total:.0%}; invented values {self.invented_values}"
        )]
        for result in self.results:
            if result.outcome != "right" or result.invented:
                detail = ", ".join(result.wrong_fields + result.invented)
                lines.append(f"  {result.case_id}: {result.outcome} {detail}".rstrip())
        return "\n".join(lines)


def load_cases(path: Path = CASES_PATH) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def segments_for(case: dict) -> list[Segment]:
    """The context sentences and the scored one, as one part with made-up times."""
    sentences = [*case.get("context", []), case["sentence"]]
    segments = []
    for number, sentence in enumerate(sentences, start=1):
        words = tuple(
            Word(word, number * 10 + n * 0.3, number * 10 + n * 0.3 + 0.3, 0.95)
            for n, word in enumerate(sentence.split())
        )
        segments.append(Segment(1, number, 1, words))
    return segments


def score_case(case: dict, labeller: Labeller) -> CaseResult:
    segments = segments_for(case)
    answer = labeller(segments)
    labels, shape_issues = read_answer(answer, 1)
    report = check_part(LabelledPart(1, tuple(segments), tuple(labels)))
    invented = [f"{issue.rule} {issue.segment_id}" for issue in (*shape_issues, *report.failures)
                if issue.rule in INVENTED_RULES]
    scored_id = f"S{len(segments)}"
    label = next((raw for raw in answer.get("labels", []) if raw.get("segment_id") == scored_id),
                 None)
    if label is None:
        return CaseResult(case["id"], "abstained", invented=invented)
    expected = case["expected"]
    invented += _amounts_not_expected(label, expected)
    wrong = [name for name, value in expected.items() if label.get(name) != value]
    return CaseResult(case["id"], "wrong" if wrong else "right", wrong, invented)


def _amounts_not_expected(label: dict, expected: dict) -> list[str]:
    """An amount the labeller pointed at that the right answer does not have."""
    if "items" not in expected:
        return []
    allowed = {tuple(item["amount_words"]) for item in expected["items"]}
    return [f"amount {item['amount_words']} not expected"
            for item in label.get("items", [])
            if item.get("amount_words") and tuple(item["amount_words"]) not in allowed]


def score(labeller: Labeller, cases: list[dict] | None = None) -> Summary:
    return Summary([score_case(case, labeller) for case in (cases or load_cases())])
