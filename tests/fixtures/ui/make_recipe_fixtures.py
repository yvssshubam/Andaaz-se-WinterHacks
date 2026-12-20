"""Write web/fixtures/recipe-video.json and recipe-audio.json: the mockup's dal tadka as a published card.

    .venv/Scripts/python.exe tests/fixtures/ui/make_recipe_fixtures.py

The shape is the published card (backend/andaaz/published.py, version 1) plus the optional fields SUI
added (docs/design/ui-spec.md section 4). Amounts, English amounts, scaling and gram ranges come from
the backend's own functions (numbers, english, servings, grams), so the fixture says only what the
pipeline would say. Her words are written in Devanagari as Transcribe gives them: NATIVE CHECK NEEDED.
tests/unit/test_ui.py checks the files on disk equal this script's output.
"""

import copy
import json
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from andaaz import published
from andaaz.english import english_amount
from andaaz.grams import GramRange
from andaaz.numbers import read_amounts
from andaaz.servings import ADD_SLOWLY

OUT = ROOT / "web" / "fixtures"
RECIPE_ID = "demo-dal-tadka"
HER_BASE = 4
FACTORS = [str(Fraction(people, HER_BASE)) for people in sorted({*range(1, 13), HER_BASE, 2 * HER_BASE})]
CLIPS = "clips/demo/"


def segment(n: int) -> str:
    return f"1:S{n}"


SEGMENTS = {
    1: "आज मैं दाल तड़का बना रही हूं, चार लोगों के लिए",
    2: "दाल को आधा घंटा पहले भिगो देना",
    3: "एक बड़ी कटोरी तूर दाल धो के कुकर में डालो",
    4: "तीन बड़ी कटोरी पानी डालो",
    5: "आधा छोटा चम्मच हल्दी",
    6: "एक छोटा चम्मच नमक",
    7: "कुकर बंद करो और तीन सीटी आने तक पकाओ",
    8: "तीसरी सीटी आ गई, बस गैस बंद कर दो",
    9: "छोटी कढ़ाई में दो बड़े चम्मच घी गरम करो",
    10: "एक छोटा चम्मच जीरा डालो",
    11: "देखो, जीरा चटक रहा है, अब लहसुन डालेंगे",
    12: "छह कली लहसुन कूट के डालो",
    13: "बस इतना सुनहरा, इससे ज़्यादा नहीं, वरना कड़वा हो जाएगा",
    14: "एक चुटकी हींग",
    15: "दो सूखी लाल मिर्च तोड़ के डालो",
    16: "पूरा तड़का दाल में डाल दो और मिला दो",
    17: "एक मुट्ठी काजू तवे पे भून लो",
    18: "हल्का सा भूरा हो गया, अब ऊपर डाल दो",
    19: "इसको थोड़ा सा ऊपर से",
}


def amount_of(words: str):
    (reading,) = read_amounts(words.split())
    return reading


def english_of(reading) -> str | None:
    fact = english_amount(reading)
    return None if fact is None else fact.text


def grams_dict(grams: GramRange | None) -> dict | None:
    return None if grams is None else published._grams(grams)


def line(number, seg, english_name, her_name, amount_words, *, prep=(), her_prep=None, grams=None,
         utensil=None, sensitive_reason=None, clip=None, unconfirmed=False, read_from=None):
    reading = amount_of(read_from or amount_words)  # a bare number needs the counted thing after it
    is_sensitive = sensitive_reason is not None
    # The publish step's own scaling, so the fixture scales exactly as a published card does
    scaled_rows = {factor: published._scaled(reading, amount_words, Fraction(factor), grams, is_sensitive)
                   for factor in FACTORS}
    return {
        "number": number,
        "segment_id": segment(seg),
        "her_words": SEGMENTS[seg],
        "ingredient": {"english": english_name, "translated": True, "her_words": her_name},
        "prep": {"english": list(prep), "her_words": her_prep},
        "amount": {
            "english": english_of(reading), "her_words": amount_words, "with_fill": None,
            "grams": grams_dict(grams), "hint": None,
            "unit_kind": reading.unit_kind.value,  # SUI addition
        },
        "utensil": utensil,
        "sensitive": None if not is_sensitive else {"reason": sensitive_reason, "note": ADD_SLOWLY, "her_answer": None},
        "her_clip": clip,
        "only_if": None,
        "optional": False,
        "unconfirmed": unconfirmed,
        "scaled": scaled_rows,
    }


def cue(seg, sense, *, target=None, family=None, seconds=None, evidence="words_only", card_words="No picture",
        start=None, visits=(), done=None, watch=None, glossary=None):
    return {
        "segment_id": segment(seg), "sense": sense, "her_words": SEGMENTS[seg], "target": target,
        "target_family": family, "seconds_in_her_recording": seconds, "evidence": evidence,
        "card_words": card_words, "start_frame": start, "visit_frames": list(visits), "done_frame": done,
        "watch_clip": watch,
        "glossary": glossary,  # SUI addition
    }


def step(number, phase, title, text, segs, line_numbers, lines, *, cues=(), meanwhile=False):
    return {
        "number": number, "phase": phase, "meanwhile": meanwhile, "pan_unsure": False,
        "title": title,  # SUI addition
        "text": text, "text_by": "rules",
        "amounts_in_text": any(lines[str(n)]["amount"]["her_words"] for n in line_numbers),
        "segment_ids": [segment(s) for s in segs], "her_words": [SEGMENTS[s] for s in segs],
        "line_numbers": list(line_numbers), "cues": list(cues),
    }


def video_card() -> dict:
    katori = {"her_name": "बड़ी कटोरी", "unit": "katori", "photo": "utensils/demo/badi-katori.jpg"}
    spoon = {"her_name": "छोटा चम्मच", "unit": "spoon", "photo": "utensils/demo/chhota-chammach.jpg"}
    measured = "her big katori, measured at setup"
    rows = [
        line(1001, 3, "toor dal", "तूर दाल", "एक बड़ी कटोरी", prep=["washed"], her_prep="धो के",
             grams=GramRange(Fraction(172), Fraction(188), measured), utensil=katori),
        line(1002, 4, "water", "पानी", "तीन बड़ी कटोरी",
             grams=GramRange(Fraction(570), Fraction(625), measured), utensil=katori),
        line(1003, 5, "turmeric", "हल्दी", "आधा छोटा चम्मच", utensil=spoon),
        line(1004, 6, "salt", "नमक", "एक छोटा चम्मच", utensil=spoon, sensitive_reason="salt",
             clip=CLIPS + "salt.webm"),
        line(1005, 9, "ghee", "घी", "दो बड़े चम्मच"),
        line(1006, 10, "cumin seeds", "जीरा", "एक छोटा चम्मच", utensil=spoon),
        line(1007, 12, "garlic cloves", "लहसुन", "छह कली", prep=["crushed"], her_prep="कूट के",
             read_from="छह कली लहसुन"),
        line(1008, 14, "asafoetida (hing)", "हींग", "एक चुटकी", sensitive_reason="hing", clip=CLIPS + "hing.webm"),
        line(1009, 15, "dried red chillies", "सूखी लाल मिर्च", "दो", prep=["broken"], her_prep="तोड़ के",
             unconfirmed=True, read_from="दो सूखी लाल मिर्च"),
        line(1010, 17, "cashews", "काजू", "एक मुट्ठी"),
    ]
    lines = {str(row["number"]): row for row in rows}
    steps = [
        step(1, 1, "Dal into the cooker", "Put the washed toor dal, water, turmeric and salt in the pressure cooker.",
             [3, 4, 5, 6], [1001, 1002, 1003, 1004], lines),
        step(2, 1, "Cook to three whistles", "Close the cooker and cook until 3 whistles.", [7], [], lines,
             cues=[cue(8, "sound", seconds=540, evidence="her_clip", card_words="Her pan, clip with sound",
                       done=CLIPS + "whistle-done.jpg", watch=CLIPS + "watch-whistle.webm",
                       glossary="A whistle is the cooker letting out steam with a loud hiss. Count each one.")]),
        step(3, 2, "Heat the ghee", "Meanwhile, heat the ghee in the small kadhai.", [9], [1005], lines,
             meanwhile=True),
        step(4, 2, "Add cumin", "Add the cumin seeds and let them crackle.", [10], [1006], lines,
             cues=[cue(11, "sound", seconds=40, evidence="her_frames", card_words="Her pan",
                       start=CLIPS + "jeera-start.jpg", visits=[CLIPS + "jeera-visit.jpg"],
                       done=CLIPS + "jeera-done.jpg", watch=CLIPS + "watch-jeera.webm",
                       glossary="Crackle (chatakna): the seeds pop and jump in the hot ghee.")]),
        step(5, 2, "Add garlic", "Add the crushed garlic and fry until golden.", [12], [1007], lines,
             cues=[cue(13, "look", target="golden", family="colour", seconds=45, evidence="her_frames",
                       card_words="Her pan", start=CLIPS + "garlic-start.jpg", done=CLIPS + "garlic-done.jpg",
                       watch=CLIPS + "watch-garlic.webm")]),
        step(6, 2, "Add hing and chillies", "Add the asafoetida and the broken dried red chillies.", [14, 15],
             [1008, 1009], lines),
        step(7, 3, "Tadka into the dal", "Pour the whole tadka into the dal and mix.", [16], [], lines),
        step(8, 3, "Roast the cashews", "Roast the cashews on the tawa until light brown, then put them on top.",
             [17], [1010], lines,
             cues=[cue(18, "look", target="light brown", family="colour", seconds=40, evidence="her_photo",
                       card_words="Her pan, added later", done=CLIPS + "kaju-done.jpg",
                       watch=CLIPS + "watch-kaju.webm")]),
    ]
    phases = [
        {"number": 1, "kind": "cooking", "role": "main", "pan_words": "कुकर", "pan_english": "pressure cooker",
         "meanwhile_with": None, "boundary_unclear": False, "loop": CLIPS + "loop-1.webm",
         "line_numbers": [1001, 1002, 1003, 1004], "step_numbers": [1, 2]},
        {"number": 2, "kind": "cooking", "role": "tadka", "pan_words": "छोटी कढ़ाई", "pan_english": "small kadhai",
         "meanwhile_with": 1, "boundary_unclear": False, "loop": CLIPS + "loop-2.webm",
         "line_numbers": [1005, 1006, 1007, 1008, 1009], "step_numbers": [3, 4, 5, 6]},
        {"number": 3, "kind": "cooking", "role": "finish", "pan_words": "तवा", "pan_english": "tawa",
         "meanwhile_with": None, "boundary_unclear": False, "loop": CLIPS + "loop-3.webm",
         "line_numbers": [1010], "step_numbers": [7, 8]},
    ]
    options = [{"factor": factor, "servings": int(Fraction(factor) * HER_BASE), "unit": "people"} for factor in FACTORS]
    return {
        "version": 1, "recipe_id": RECIPE_ID, "published_at": "2026-12-20T00:00:00+00:00",
        "title": {"her_words": "दाल तड़का", "english": "Dal tadka"},
        "media": {"type": "video", "edited": False},  # SUI addition
        "recorded_seconds": 18 * 60,  # SUI addition
        "servings": {"base": {"low": "4", "high": "4", "unit": "people", "her_words": "चार लोगों के लिए"},
                     "options": options},
        "before_you_start": [{"segment_id": segment(2), "her_words": SEGMENTS[2]}],
        "phases": phases,
        "lines": lines,
        "steps": steps,
        "waiting": [],
        "not_understood": [{"segment_id": segment(19), "her_words": SEGMENTS[19], "start": 1012.4, "end": 1014.1}],
        "missing_parts": [],
        "cooks_tips": [{"kind": "tip_how_long", "about": "garlic", "step_number": 5,
                        "her_words": "आंच धीमी रखना, लहसुन जल्दी जलता है"}],
        "unconfirmed": [{"key": "amount|1:S15", "kind": "amount_unclear", "segment_id": segment(15),
                         "about": "dried red chillies"}],
    }


def audio_card() -> dict:
    """The same recipe from a voice note: no loops, clips, frames or pictures."""
    card = copy.deepcopy(video_card())
    card["media"] = {"type": "audio", "edited": False}
    for phase in card["phases"]:
        phase["loop"] = None
    for row in card["lines"].values():
        row["her_clip"] = None
        if row["utensil"]:
            row["utensil"]["photo"] = None
    for one in card["steps"]:
        for found in one["cues"]:
            found.update(evidence="words_only", card_words="No picture", start_frame=None, visit_frames=[],
                         done_frame=None, watch_clip=None)
    return card


def write() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, card in (("recipe-video.json", video_card()), ("recipe-audio.json", audio_card())):
        (OUT / name).write_text(json.dumps(card, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write()
    print("wrote", OUT / "recipe-video.json", OUT / "recipe-audio.json")
