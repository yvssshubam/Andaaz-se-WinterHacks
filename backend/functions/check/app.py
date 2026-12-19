"""Check step: runs the checker on the labeller's answer and saves the verdict.

Labels that fail are retried once through the labeller with the exact errors, then held
back on the "We didn't understand" list with her words and the video moment. Only labels
that passed are in the saved "labels". The lines built from them are checked against her
words once more, then saved as LINE# items. A line that fails that check stops the part
(it never reaches the recipe unchecked). The retry goes to the labeller chosen by LABELLER,
the same one the label step used.
"""

import os

import boto3
from andaaz import labeller, linestate, partstate, stages, store
from andaaz.checker import label_and_check
from andaaz.checker.lines import check_lines
from andaaz.checker.view import CheckSettings, Level, RecipeView
from andaaz.contracts import to_plain
from andaaz.lines import build_lines
from andaaz.saved_parts import LABELS_VERSION


class LinesFailedTheirCheck(RuntimeError):
    pass


class Checking:
    def __init__(self, table, s3, bucket: str, ask=labeller.label_segments):
        self.table, self.s3, self.bucket, self.ask = table, s3, bucket, ask

    def run(self, event: dict) -> dict:
        part, segment_info, label_info = event["part"], event["segment"], event["label"]
        recipe_id, part_number = part["recipe_id"], part["part_number"]
        segments = stages.segments_from_saved(
            stages.read_json(self.s3, self.bucket, segment_info["segments_key"])
        )
        first_answer = stages.read_json(self.s3, self.bucket, label_info["labels_key"])
        verdict, lines = self._check(segments, first_answer)
        verdict["labeller_status"] = first_answer.get("labeller_status", "ok")
        key = store.stage_key(recipe_id, part_number, "checked")
        stages.write_json(self.s3, self.bucket, key, verdict)
        counts = {
            "line_count": linestate.save_lines(self.table, recipe_id, part_number, lines),
            "label_count": len(verdict["labels"]),
            "not_understood_count": len(verdict["not_understood"]),
            "question_count": len(verdict["questions"]),
        }
        partstate.set_part(self.table, recipe_id, part_number, "checked", checked_key=key,
                           no_speech=bool(verdict["no_speech"]), **counts)
        return {"checked_key": key, **counts}

    def _check(self, segments, first_answer: dict) -> tuple[dict, list]:
        if not segments:  # no speech found: nothing to label, nothing dropped
            return {"part_number": None, "labels_version": LABELS_VERSION, "retried": False, "labels": [], "not_understood": [],
                    "questions": [], "notes": [], "not_checked": [], "no_speech": True}, []

        def ask(error_text):
            return first_answer if error_text is None else self.ask(segments, error_text)

        # Lines neither the rules nor the model could place, and that may matter: she is asked
        ask_about = [f"P{segments[0].part_number}{segment_id}"
                     for segment_id in first_answer.get("ask_about", [])]
        settings = CheckSettings(ask_about=frozenset(ask_about))
        checked = label_and_check(segments, ask, settings)
        lines = build_lines([checked.part])
        held_back = [row.segment_id for row in checked.not_understood]
        failures = [issue for issue in check_lines(RecipeView([checked.part]), lines, held_back)
                    if issue.level is Level.FAILED]
        if failures:
            raise LinesFailedTheirCheck("; ".join(f"{i.segment_id} [{i.rule}] {i.message}" for i in failures))
        return {
            "part_number": checked.part.part_number,
            "labels_version": LABELS_VERSION,
            "ask_about": ask_about,
            "placed_by_model": first_answer.get("placed_by_model", []),
            "retried": checked.retried,
            "no_speech": False,
            "labels": to_plain(checked.part.labels),
            "not_understood": to_plain(checked.not_understood),
            "questions": to_plain(checked.questions),
            "notes": to_plain(checked.notes),
            "not_checked": list(checked.not_checked),
        }, lines


_checking = None


def handler(event, context):
    global _checking
    if _checking is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _checking = Checking(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _checking.run(event)
