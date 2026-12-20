"""How many of her saved steps the closed English set can express at all (S12d gate 1). No model.

For every step of the saved recipes a plain sentence is put together from the facts code read, and the
checker must accept it. This is a CEILING, not a model's pass rate: it shows which steps could be said,
and how many a real model says well enough is only known from recorded answers. The other steps show
the fallback. Nothing is widened here: it only counts what is missing, for the user to decide.

    .venv/Scripts/python.exe tests/eval/translation_pass_rate.py
"""

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests" / "unit")]

from andaaz.checker.translation import check_sentence
from andaaz.draft import Draft, build_draft
from andaaz.english import StepFacts, step_facts
from andaaz.rules import english_words as table
from andaaz.saved_parts import SavedRecipe
from checker_helpers import parts_from, raw_labels

FIXTURES = ("labels_dal_tadka", "labels_part01", "labels_two_parts")


LIVE_RUN = ROOT / "tests" / "fixtures" / "live_run1" / "part-01.transcribe.json"


def saved_recipes() -> dict[str, Draft]:
    """By name. Live run 1 is her real recording, kept out of git, so a fresh clone does not count it."""
    found = {name: build_draft(SavedRecipe(parts=parts_from(name, raw_labels(name)))) for name in FIXTURES}
    if LIVE_RUN.is_file():
        from test_live_run1 import Run
        found["live_run1"] = build_draft(SavedRecipe(parts=[Run().checked.part]))
    return found


def _with_choices(facts: StepFacts, things: list[str]) -> list[str]:
    """ "1 spoon ghee or oil" as one thing, where she said "ya" between two ingredients."""
    joined: list[str] = []
    for index, thing in enumerate(things):
        offered = any(facts.lines[index].name in choice.other and facts.lines[index - 1].name in choice.one
                      for choice in facts.choices) if index else False
        joined = [*joined[:-1], f"{joined[-1]} or {thing}"] if offered else [*joined, thing]
    return joined


def plain_sentence(facts: StepFacts) -> str:
    """Every fact of the step, joined by glue words. Clumsy, but it uses the closed set only."""
    verbs = [min(sorted(table.VERB_SYNONYMS[name][0]), key=len) for name in facts.verb_names]
    things = []
    for line in facts.lines:
        name = " ".join([*(table.PARTICIPLES[verb][0] for verb in line.prep),
                         line.name if line.translated else f'"{line.name}"'])
        before = next((one.english[0] + " " for one in facts.qualifiers if line.name in one.things), "")
        amount = line.amount.text if line.amount else f'"{line.her_amount}"' if line.her_amount else ""
        things.append(f"{amount} {before}{name}".strip())
    named = {line.name for line in facts.lines}
    in_things = " ".join(things)
    words = [f"{facts.condition}," if facts.condition else "", "do not" if facts.negated else "",
             " and ".join(verbs[:1] + _with_choices(facts, things)), *(f"and {verb}" for verb in verbs[1:])]
    in_a_choice = {name for choice in facts.choices for name in (*choice.one, *choice.other)}
    words += [one.text for one in facts.qualifiers if not named & set(one.things) and not in_a_choice & set(one.things)]
    for choice in facts.choices:  # pans and cues. Two ingredients are joined above
        if not named & set(choice.one):
            sides = [next((one.text for one in facts.qualifiers if set(one.things) & set(side)), side[0])
                     for side in (choice.one, choice.other)]
            words.append(" or ".join(sides))
    words += [names[0] for names in facts.said if set(names) & table.MUST_STAY]
    words += [f"on {level} heat" if level != "off" else "off" for level in facts.heat]
    words += [f"and {measure.text}" if measure.lead else f"for {measure.text}" for measure in facts.measures]
    words += [f"and {phrase}" for phrase in facts.must_phrases]
    until = "until " if ("until", "till") in facts.said else ""
    said = " ".join(words)
    words += [until + cue for cue in facts.cue_names if cue not in said]
    words += [f'"{quote}"' for quote in facts.quotes if f'"{quote}"' not in in_things]
    return " ".join(word for word in words if word) + "."


def outcome(facts: StepFacts) -> str:
    if facts.only_her_words:
        return f"stays in her words ({facts.only_her_words})"
    if not facts.can_be_reworded:
        return "no verb of hers in the table"
    failures = check_sentence(plain_sentence(facts), facts)
    return "can be said" if not failures else "refused: " + ", ".join(sorted({f.rule for f in failures}))


def report() -> dict[str, dict]:
    """By recipe: how each step came out, and her names that the table lacks."""
    rows = {}
    for name, draft in saved_recipes().items():
        facts = [step_facts(draft.view, draft.lines, step) for step in draft.plan.steps]
        lines = [line for step in facts for line in step.lines]
        rows[name] = {
            "steps": len(facts), "outcomes": Counter(outcome(step) for step in facts),
            "names": len(lines), "untranslated": Counter(line.name for line in lines if not line.translated),
            "quoted": sum(bool(step.quotes) for step in facts if outcome(step) == "can be said"),
        }
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    rows = report()
    for name, row in rows.items():
        said = row["outcomes"]["can be said"]
        print(f"{name}: {said} of {row['steps']} steps can be said, {row['quoted']} of them with her words quoted")
        for why, count in row["outcomes"].most_common():
            if why != "can be said":
                print(f"    {count} x {why}")
        print(f"    names in the table: {row['names'] - row['untranslated'].total()} of {row['names']}",
              dict(row["untranslated"]) or "")
    steps = sum(row["steps"] for row in rows.values())
    said = sum(row["outcomes"]["can be said"] for row in rows.values())
    print(f"all: {said} of {steps} ({100 * said / steps:.0f} percent)")
