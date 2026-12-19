"""Pans (S07): identity, contents and role."""

import dataclasses

from andaaz.checker import check_recipe
from andaaz.checker.report import recipe_state_issues
from andaaz.checker.vessels import check_kitchen
from andaaz.checker.view import RecipeView
from andaaz.contracts import VesselRole
from andaaz.lines import build_lines
from andaaz.state import work_out
from andaaz.vessels import Assignment, Pan, _Tracker, as_vessels
from checker_helpers import labelled_recipe, part_of, parts_from, raw_labels


class Pans:
    """A fake video or position signal: a fixed answer per line."""

    def __init__(self, answers):
        self.answers = answers

    def which_pan(self, segment_id, candidates):
        return self.answers.get(segment_id)


def dal(video=None, position=None):
    parts = parts_from("labels_dal_tadka", raw_labels("labels_dal_tadka"))
    return parts, work_out(RecipeView(parts), video=Pans(video or {}),
                           position=Pans(position or {}))


def contents(state, letter):
    return state.kitchen.contents(letter)


def item(words, **fields):
    return {"ingredient_words": list(words), "amount_words": [], "prep_words": [], **fields}


def step(words, event="add", items=(), **fields):
    return (words, {"type": "step", "time_tag": "now", "vessel_event": event,
                    "items": [item(i) if isinstance(i, (list, tuple)) else i for i in items],
                    **fields})


def kinds(findings):
    return {(f.kind, f.segment_id) for f in findings if f.level == "question"}


# Dal, tadka and cashew garnish (the doc's table)

def test_dal_tadka_and_garnish_follow_the_doc_table():
    parts, state = dal(video={"P1S5": "B"})
    kitchen = state.kitchen
    cooker, kadhai, tawa = (kitchen.pans[letter] for letter in "ABC")
    assert (cooker.her_words, kadhai.her_words, tawa.her_words) == ("cooker", "chhoti kadhai",
                                                                    "tawa")
    by_line = [(event.segment_id, event.kind, event.pan, event.source,
                [i.her_words for i in event.items]) for event in kitchen.events]
    assert by_line == [
        ("P1S1", "add", "A", None, ["dal"]), ("P1S1", "add", "A", None, ["paani"]),
        ("P1S1", "add", "A", None, ["haldi"]), ("P1S1", "add", "A", None, ["namak"]),
        ("P1S3", "add", "B", None, ["ghee"]), ("P1S3", "add", "B", None, ["jeera"]),
        ("P1S4", "add", "C", None, ["kaju"]),
        ("P1S5", "add", "B", None, ["lehsun"]),
        ("P1S7", "transfer", "A", "B", ["ghee", "jeera", "lehsun"]),  # tadka into the dal
        ("P1S8", "transfer", "A", "C", ["kaju"]),  # on top when serving
    ]
    assert contents(state, "A") == ["dal", "paani", "haldi", "namak", "ghee", "jeera", "lehsun",
                                    "kaju"]
    assert contents(state, "B") == contents(state, "C") == []
    assert (cooker.role, kadhai.role, tawa.role) == (VesselRole.MAIN, VesselRole.TADKA,
                                                     VesselRole.GARNISH)
    assert (kadhai.role_from, tawa.role_from) == ("contents", "words")  # "garnish ke liye"
    assert kitchen.main == "A"
    assert check_kitchen(RecipeView(parts), kitchen) == []
    assert kinds(state.findings) == set()


def test_dal_whistles_are_not_closed_by_the_other_pans():
    _, state = dal(video={"P1S5": "B"})
    whistles, garlic = sorted(state.done_moments, key=lambda m: m.cue_segment)
    assert (whistles.cue_segment, whistles.pan, whistles.done_segment, whistles.how) == (
        "P1S2", "A", "P1S7", "next_action")  # the tadka goes in; S3 to S6 are other pans
    assert (garlic.cue_segment, garlic.pan, garlic.done_segment) == ("P1S6", "B", "P1S7")


def test_dal_vessel_items_carry_line_numbers_and_signals():
    parts, state = dal(video={"P1S5": "B"})
    vessels = {v.letter: v for v in as_vessels(state.kitchen, build_lines(parts))}
    assert vessels["A"].role is VesselRole.MAIN
    assert vessels["A"].contents == (1001, 1002, 1003, 1004, 1006, 1007, 1008, 1009)
    assert vessels["B"].contents == ()
    assert set(vessels["B"].deciding_signals) == {"words", "thread", "video", "linked_step"}


def test_a_pan_holds_the_corrected_amount_once():
    parts = labelled_recipe("कुकर में नमक दो चम्मच डालो", "सॉरी नहीं नहीं डेढ़ चम्मच")
    (pan,) = as_vessels(work_out(RecipeView(parts)).kitchen, build_lines(parts))
    assert pan.contents == (1002,)


def test_without_video_isme_follows_the_thread_as_an_assumption():
    """D2 (revised): the thread alone assigns, "assumed, tap to change", no question."""
    _, state = dal()
    assignment = state.kitchen.assignments["P1S5"]
    assert (assignment.pan, assignment.signals, assignment.review, assignment.assumed) == (
        "B", ("thread",), True, True)
    assert state.questions() == []
    assert [(f.kind, f.segment_id, f.blocking) for f in state.findings] == [
        ("pan_assumed", "P1S5", False)]
    assert state.kitchen.confirmed_pan("P1S5") is None  # never used for grams
    assert state.kitchen.confirmed_pan("P1S3") == "B"
    assert contents(state, "A")[-4:] == ["ghee", "jeera", "lehsun", "kaju"]


# Swapped pans: words and thread and video, never position alone

def test_swapped_pans_thread_and_video_outvote_position():
    _, state = dal(video={"P1S5": "B"}, position={"P1S5": "C"})
    assignment = state.kitchen.assignments["P1S5"]
    assert (assignment.pan, assignment.signals, assignment.review) == ("B", ("thread", "video"),
                                                                       True)


def test_swapped_pans_thread_and_video_disagree_so_she_is_asked():
    _, state = dal(video={"P1S5": "C"}, position={"P1S5": "C"})
    assert state.kitchen.assignments["P1S5"].pan is None
    (question,) = [q for q in state.questions() if q.segment_id == "P1S5"]
    assert set(question.choices) == {"B", "C"}
    assert question.prefilled == "C"  # position only breaks the tie, as a guess


def test_position_alone_never_assigns():
    parts = [part_of(
        step("kadhai mein tel daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
        step("tawa pe kaju daalo", items=[[3]], vessel="B", vessel_words=[1, 2]),
        step("jeera daalo", items=[[1]]),
    )]
    state = work_out(RecipeView(parts), position=Pans({"P1S3": "A"}))
    assignment = state.kitchen.assignments["P1S3"]
    assert (assignment.pan, assignment.assumed) == ("B", True)  # the thread, not position
    assert ("which_pan", "P1S3") not in kinds(state.findings)
    planted = dataclasses.replace(state.kitchen.assignments["P1S3"], pan="A",
                                  signals=("position",))
    state.kitchen.assignments["P1S3"] = planted
    (failure,) = check_kitchen(RecipeView(parts), state.kitchen)
    assert (failure.rule, failure.segment_id) == ("assignment_has_evidence", "P1S3")
    assert "position alone" in failure.message


def test_a_named_pan_is_kept_even_when_the_thread_was_elsewhere():
    parts = [part_of(
        step("kadhai mein tel daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
        step("tawa pe kaju daalo", items=[[3]], vessel="B", vessel_words=[1, 2]),
        step("kadhai mein jeera daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
    )]
    kitchen = work_out(RecipeView(parts)).kitchen
    assert kitchen.assignments["P1S3"].pan == "A"
    assert kitchen.assignments["P1S3"].signals[0] == "words"  # the last pan used was the tawa
    assert kitchen.contents("A") == ["tel", "jeera"]


def test_dusri_kadhai_is_a_new_pan():
    parts = [part_of(
        step("kadhai mein tel daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
        step("dusri kadhai mein ghee daalo", items=[[4]], vessel="B", vessel_words=[1, 2, 3]),
    )]
    kitchen = work_out(RecipeView(parts)).kitchen
    assert list(kitchen.pans) == ["A", "B"]
    assert kitchen.contents("B") == ["ghee"]


# Dough and filling are vessels too

DOUGH = (
    step("bowl mein aata daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
    step("thoda paani daalo", items=[[2]]),
    step("aata gundh lo", event="none", items=[[1]], action_words=[2, 3]),
    step("kadhai mein tel garam karo", event="none", items=[[3]], vessel="B",
         vessel_words=[1, 2], action_words=[4, 5]),
    step("kadhai mein aloo aur masala daalo", items=[[3], [5]], vessel="B",
         vessel_words=[1, 2]),
    step("aloo masala bowl mein bharo", event="transfer", items=[[1, 2]], vessel="A",
         vessel_words=[3, 4], action_words=[5]),
)


def test_dough_and_filling_the_filling_moves_into_the_dough():
    parts = [part_of(*DOUGH)]
    state = work_out(RecipeView(parts))
    kitchen = state.kitchen
    assert kitchen.contents("A") == ["aata", "paani", "tel", "aloo", "masala"]
    assert kitchen.contents("B") == []
    assert kitchen.pans["B"].role is VesselRole.UNLABELLED  # kneading is not cooking: no tadka
    assert kitchen.main == "A"
    assert check_kitchen(RecipeView(parts), kitchen) == []
    assert kinds(state.findings) == set()
    assert check_recipe(parts).failures == ()


# Split transfer

SPLIT = (
    step("kadhai mein dal daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
    step("aadhi dal bowl mein daalo", event="transfer", items=[item([2], amount_words=[1])],
         vessel="B", vessel_words=[3, 4]),
    step("baaki aadhi dal patila mein daalo", event="transfer",
         items=[item([3], amount_words=[2])], vessel="C", vessel_words=[4, 5]),
)


def test_split_transfer_records_both_parts():
    parts = [part_of(*SPLIT)]
    kitchen = work_out(RecipeView(parts)).kitchen
    halves = [event for event in kitchen.events if event.kind == "transfer"]
    assert [(e.source, e.pan, str(e.portion)) for e in halves] == [("A", "B", "1/2"),
                                                                    ("A", "C", "1/2")]
    assert kitchen.contents("A") == []
    assert kitchen.contents("B") == kitchen.contents("C") == ["dal"]
    assert check_kitchen(RecipeView(parts), kitchen) == []


def test_split_transfer_with_one_half_left_is_asked_about():
    state = work_out(RecipeView([part_of(*SPLIT[:2])]))
    assert state.kitchen.contents("A") == ["dal"]
    assert [q.kind for q in state.questions()] == ["pan_left_over"]


# One-pan sabzi is unchanged

SABZI = (
    step("kadhai mein do chammach tel daalo", items=[item([5], amount_words=[3, 4])],
         vessel="A", vessel_words=[1, 2], action_words=[6]),
    step("jeera daalo", items=[[1]], action_words=[2]),
    step("pyaaz daalo", items=[[1]], action_words=[2]),
    ("sunehra hone tak bhuno", {"type": "done_when_cue", "cue_sense": "look",
                                "cue_words": [1, 2, 3], "action_words": [4],
                                "linked_segment": "S3"}),
    step("aloo aur namak daalo", items=[[1], [3]], action_words=[4]),
    step("das minute pakao", event="none", action_words=[3]),
)


def test_one_pan_sabzi_is_unchanged():
    parts = [part_of(*SABZI)]
    state = work_out(RecipeView(parts))
    assert [p.place.value for p in state.timeline.placements] == [
        "step", "step", "step", "none", "step", "step", "none"]
    assert list(state.kitchen.pans) == ["A"]
    assert state.kitchen.contents("A") == ["tel", "jeera", "pyaaz", "aloo", "namak"]
    assert all(a.pan == "A" for a in state.kitchen.assignments.values())
    assert state.findings == []
    (moment,) = state.done_moments
    assert (moment.done_segment, moment.how, moment.duration) == ("P1S5", "next_action", 20.0)
    assert check_recipe(parts).failures == check_recipe(parts).questions == ()


def test_a_sabzi_that_never_names_its_pan_gets_pan_a():
    parts = [part_of(*(row for row in SABZI[1:3]))]
    kitchen = work_out(RecipeView(parts)).kitchen
    assert kitchen.pans["A"].her_words is None
    assert kitchen.assignments["P1S1"].signals == ("only_pan",)


# Leftovers and limits

def test_a_pan_left_holding_food_is_asked_about():
    parts = parts_from("labels_two_parts", raw_labels("labels_two_parts"))
    state = work_out(RecipeView(parts))
    assert kinds(state.findings) == {("pan_left_over", "P1S7")}  # the kaju on the tawa
    assert state.kitchen.main == "A"
    assert state.kitchen.contents("B") == ["kaju"]
    assumed = [a.segment_id for a in state.kitchen.assignments.values() if a.assumed]
    assert assumed == ["P1S8", "P2S4", "P2S5", "P2S6"]  # unnamed lines after the tawa started


def test_disagreeing_signals_still_ask():
    _, state = dal(video={"P1S5": "C"})
    assert state.kitchen.assignments["P1S5"].pan is None
    assert [(q.kind, q.segment_id, q.blocking) for q in state.questions()] == [
        ("which_pan", "P1S5", False)]


def test_salt_in_two_pans_is_two_adds_not_a_move():
    parts = [part_of(
        step("cooker mein dal aur namak daalo", items=[[3], [5]], vessel="A",
             vessel_words=[1, 2]),
        step("kadhai mein ghee aur namak daalo", items=[[3], [5]], vessel="B",
             vessel_words=[1, 2]),
    )]
    kitchen = work_out(RecipeView(parts)).kitchen
    assert kitchen.contents("A") == ["dal", "namak"]
    assert kitchen.contents("B") == ["ghee", "namak"]
    assert check_kitchen(RecipeView(parts), kitchen) == []


def test_garnish_poured_in_mid_cooking_is_asked_about():
    parts = [part_of(
        step("cooker mein dal daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
        step("tawa pe kaju bhoon lo garnish ke liye", items=[[3]], vessel="B",
             vessel_words=[1, 2], action_words=[4, 5]),
        step("kaju dal mein daal do", event="transfer", items=[[1]], vessel="A",
             vessel_words=[2, 3]),
        step("dal ko das minute pakao", event="none", items=[[1]], action_words=[5]),
    )]
    state = work_out(RecipeView(parts))
    assert state.kitchen.pans["B"].role is VesselRole.GARNISH
    assert ("role_mismatch", "P1S3") in kinds(state.findings)


def test_more_than_two_pans_besides_the_main_one_go_to_review():
    parts = [part_of(
        step("cooker mein dal daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
        step("kadhai mein ghee daalo", items=[[3]], vessel="B", vessel_words=[1, 2]),
        step("tawa pe kaju daalo", items=[[3]], vessel="C", vessel_words=[1, 2]),
        step("patila mein doodh daalo", items=[[3]], vessel="D", vessel_words=[1, 2]),
    )]
    assert ("too_many_pans", "P1S4") in kinds(work_out(RecipeView(parts)).findings)


def test_an_ingredient_added_twice_without_a_transfer_is_caught():
    parts, state = dal(video={"P1S5": "B"})
    kitchen = state.kitchen
    first = kitchen.events[0]
    kitchen.events.append(dataclasses.replace(first, pan="B", segment_id="P1S3"))
    kitchen.pans["B"].contents.append(first.items[0])
    (failure,) = check_kitchen(RecipeView(parts), kitchen)
    assert (failure.rule, failure.segment_id) == ("one_pan_at_a_time", "P1S3")


# The pan count is shown only when every pan is named in her words

COUNT = "इस रेसिपी में 4 बर्तन हैं। क्या हर स्टेप सही बर्तन में है?"
NO_COUNT = "क्या हर स्टेप सही बर्तन में है?"


def count_question(*steps):
    view = RecipeView([part_of(*steps)])
    (issue,) = [i for i in recipe_state_issues(view, work_out(view))
                if i.rule == "too_many_pans"]
    return issue


FOUR_NAMED = (
    step("cooker mein dal daalo", items=[[3]], vessel="A", vessel_words=[1, 2]),
    step("kadhai mein ghee daalo", items=[[3]], vessel="B", vessel_words=[1, 2]),
    step("tawa pe kaju daalo", items=[[3]], vessel="C", vessel_words=[1, 2]),
    step("patila mein doodh daalo", items=[[3]], vessel="D", vessel_words=[1, 2]),
)


def test_every_pan_named_shows_the_count():
    question = count_question(*FOUR_NAMED)
    assert question.message == COUNT


def test_one_unnamed_pan_shows_no_count():
    question = count_question(step("kaju daalo", items=[[1]]), *FOUR_NAMED[:3])
    assert (question.message, question.hinglish) == (
        NO_COUNT, "Kya har step sahi bartan mein hai?")
    assert not any(ch.isdigit() for ch in question.message + question.hinglish)


def test_an_assumed_pan_identity_shows_no_count():
    question = count_question(*FOUR_NAMED, step("namak daalo", items=[[1]]))
    assert question.message == NO_COUNT


def test_a_pan_still_waiting_for_her_answer_shows_no_count():
    view = RecipeView([part_of(*FOUR_NAMED)])
    tracker = _Tracker(view, None, None, None)
    for letter, text in zip("ABCD", ("cooker", "kadhai", "tawa", "patila")):
        tracker.pans[letter] = Pan(letter, text, None)
    assert tracker._pans_all_certain()
    tracker.state.assignments["P1S1"] = Assignment("P1S1", None, ())
    assert not tracker._pans_all_certain()


def test_several_unnamed_pans_show_no_count():
    view = RecipeView([part_of(*FOUR_NAMED)])
    tracker = _Tracker(view, None, None, None)
    for letter in "ABCD":
        tracker.pans[letter] = Pan(letter, None if letter in "AB" else "tawa", None)
    assert not tracker._pans_all_certain()
    tracker.pans["A"].her_words = tracker.pans["B"].her_words = "kadhai"
    assert tracker._pans_all_certain()
