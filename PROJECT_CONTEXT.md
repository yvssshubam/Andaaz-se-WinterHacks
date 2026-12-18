# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". File lists, contract field names, PART item fields, key numbers and older test results are in `docs/reference.md` (look up by section).

**Last updated:** S07 (done), 2026-12-18
**Current phase:** Part pipeline live in Sydney with the rule labeller. S07 state logic (time tags, pans, done moments) is built and runs inside `check_recipe`; not deployed (nothing in the part pipeline changed). Bedrock is still blocked.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07 | S01 (Bedrock check only), S05 (user's Hindi review), S06 (Bedrock labeller, eval, plain page, CLAUDE.md trim left) | user reviews S07 and commits; then S08 (Sonnet, medium) |

## S06 live run

Line builder, `LINE#` writer, deploy with `Labeller=rules`, live run 34 s, 27 lines, about $0.004. Details: `docs/reference.md`, "S06 live run".

## S07 result (2026-12-18, Opus, rules approved by the user)

Modules `timeline.py`, `vessels.py`, `done_moment.py`, `second_opinion.py`, `state.py`, `findings.py`, `rules/kitchen_words.py`; checker `time_tags.py` and `vessels.py` replace the S03 stubs. File list, question kinds and rule names: `docs/reference.md`, "S07". Pulao (real Transcribe words, rule labeller and hand labels both tested):
- With a recorded second opinion of yes: जीरा moves after S5 "घी गरम होने दो"; S10 is the same jeera "added late" (note). With no, unsure or an error: a blocking question, prefilled S5.
- Final questions (yes recorded): S13 misheard "35 कटोरी पानी" (blocking), S15 correction low confidence (blocking), S8 टमाटर prepped never added (non-blocking), S19 धनिया promise (non-blocking), S26 मटर recap only (non-blocking). Live default (D1 unsure) adds S9 जीरा move (blocking): 6 in all, 3 blocking.
- Recap adds nothing; S3 soaked चावल under Before you start, counted once at S12. One pan (कुकर), no pan questions. S7 cue done at S10 (next action, 8.1 s); S18 whistles done at S20 (confirmation within 30 s: no duration).
- Doc worked example: exactly two questions. Dal, tadka and cashew: contents match the doc table, roles tadka and garnish.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

- **Transfers in the rule labeller** (S07, user's decision D5): "tadka dal mein daal do" stays unplaced until Bedrock or a later vocabulary pass. `vessels.py` handles transfer labels (tested with hand labels).
- **Video and position pan signals** (S07): interfaces return "unavailable" until S13.

## Exact next step

1. **The user:** review S07 and commit (suggested message in the session report). Earlier items still open: Hindi check (open issue 8, now also `rules/kitchen_words.py`), S05/S06 commits if not done.
2. **S08** (Sonnet, medium): rule tables and grams engine. Use `findings.is_risky` and `CheckSettings.careful_segments`; sensitive amounts and two-meaning words must set `blocking`. Grams must use `Kitchen.confirmed_pan`, never an assumed pan. Keep `MAX_CORRECTION_QUESTIONS` (6, target 3) for S11. S16: the card shows amounts through `lines.amount_for_card`.
3. **S10** must call `state.work_out` with `second_opinion.from_setting()` and store the opinions and placements; add `SECOND_OPINION` (default unsure) to `template.yaml`.
4. S06 left: Bedrock labeller (blocked), eval run, plain page in `web/`, real P8 clip, CLAUDE.md trim.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S07 | 2026-12-18 | Opus | done | Time tags, pans, done moments, second opinion interface, checker rules, 27 planted errors added (109 of 109). User's two changes applied (misheard always blocks; thread-only pan assumed). No git, no AWS (user's instruction) |
| S06 | 2026-12-18 | Sonnet | partial | Line builder, `LINE#` writer, deploy with Labeller=rules, live run 34 s, 27 lines. Not committed |
| Earlier | 2026-12-16 to 18 | Opus, Sonnet | | S00 to S05 and the vocabulary review: `docs/reference.md` and `TASK.md` |

## User prerequisites status

| Item | Status | Result |
| --- | --- | --- |
| P1 AWS account, CLI, SAM CLI, `python3` with `pytest` | not done | |
| P2 In-Region Nova Micro and Nova Lite in Sydney, plus prices | not done | Bedrock blocked until AWS verifies the account |
| P3 Lambda concurrency limit | done 2026-12-17 | Limit 10, so no reserved concurrency. More than 10 parallel Lambdas needs an increase request |
| P4 `hi-IN` Transcribe batch job | done 2026-12-17 | `local/preflight.wav` (TTS, 41.6 s): 105 words, mean confidence 0.853, saved as `tests/fixtures/transcribe_part01.json`. About $0.004. "35 कटोरी" is a real misheard-amount case |
| P5 10-minute Chrome recording, screen on | not done | |
| P6 Palm-ratio photos | not done | |
| P7 AR phone tests (gates S17) | not done | |
| P8 Real recipe clips and demo recipe | not done | |

## Decisions already fixed (from the corrected design docs)

Settled. Do not reopen them without the user.

- Budget: $200 credits, $20 monthly limit that pauses the project, working ceiling $10. Transcribe (about $0.006 a minute) is the main cost: a 10-minute recipe about $0.07 to $0.08 (estimate).
- Region `ap-southeast-2` (Sydney), changed from Mumbai on 2026-12-17. Recordings are stored in Australia. Doc prices are US East; measure Sydney on a bill.
- Uploads go S3 → EventBridge → Step Functions. One labeller call per part plus one join call after Finish; the join only adds links. Finish race guard: conditional update `recording` to `processing` by both the API and the last part.
- Answers at review start a short agent run; data only, nothing re-cut. `LINE#` items hold segment types; numeric sort keys zero-padded. 60-minute cap.
- Nova Micro price ($0.035 in, $0.14 out per million tokens) is **unverified**. Check in S06.
- No size or range from a typical hand; a typical palm may only pre-fill the last-option question, as a guess. Fill unknown: level to heaped, solids and powders only. Servings scale only from a stated base. "Thodi der" is never a misheard amount.
- AR is built last, half-day cap; fallback is photo setup plus her hand in the video plus one answer.

## Decision log (changes made during the build)

S01 to S04 decisions are in `docs/reference.md`, "Decisions S01 to S04"; S05 and vocabulary review decisions (labeller rules, flags, prep_words, optional) in "Decisions S05 and vocabulary review". They all still apply.

| Session | Decision | Reason |
| --- | --- | --- |
| S00 | No subagents; Sonnet default, Opus by `/model opus`; costly or destructive AWS commands always ask; Claude never pushes | User's rules, Claude Pro usage, budget |
| S00 | $200 credits, $20 pause limit, no cross-Region features, Sydney not Mumbai (design docs overridden through `CLAUDE.md`) | Project AWS setup, user's choice |
| S00 | CLAUDE.md trimmed in S06, S12, S18; this file condensed at 15 KB | CLAUDE.md is sent with every message |
| S06 | Line numbers are `part * 1000 + n` (`LINE#1001`), so parts running in parallel never collide; raises above part 9 or 999 lines per part. S10 may renumber after the join | User approved 2026-12-18 |
| S07 | S07 rules as proposed (time tags, pan signals, contents, roles, done moments, checker rules; list in `docs/reference.md`, "S07") | User approved 2026-12-18 |
| S07 | D1: live second opinion is "unsure" (every move asks) until Bedrock; `RuleOpinion` only for tests and demos | Rule-based opinion shares tables with the rule labeller, so it is not independent |
| S07 | D2 (revised by the user before the commit): the thread alone assigns the pan as "assumed, tap to change" (note `pan_assumed`, non-blocking) and is never used for grams (`Kitchen.confirmed_pan` leaves it out). Only disagreeing signals, or none at all, ask. Video alone is not decided yet (S13) | Fewer questions; grams only from confirmed evidence |
| S07 | A suspected misheard amount ("35 कटोरी") is always a blocking question. Skipped, the card shows "amount unclear" with her clip, never the misheard number (`lines.amount_for_card`, S16 must use it) | User's rule |
| S07 | An add moves an item out of another pan only with "ऊपर से" or serve words and the exact name (cashew garnish); otherwise it is a new add (salt into dal and into tadka). "One pan at a time" compares each added item, not names | Found while applying D2: "hari mirch daalo" was read as moving the earlier mirch |
| S07 | D3: prepped and never added is a non-blocking question. D4: recap matches exact or a unique partial name; adds missing from the recap are notes. D5: no transfers in the rule labeller yet | User's decisions |
| S07 | Blocking: moves, forgot and earlier placement, corrections always; hing, salt, chilli lines when risky; everything else skippable. S08 adds sensitive amounts and two-meaning words | User's rule |
| S07 | A cue linked to a step is part of that step ("पहले" skips it); only cook verbs or cues mark a pan as cooking (kneading does not); the 30 s explained-after rule and durations only within one part | Found while testing the pulao and dough cases |

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Fill heaped ≈ 2× level** is an assumption to verify (S18).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
6. **Implausible amounts read as said** (S08): "23 chammach" (maybe "do teen"), "125 katori" (maybe sawa).
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 needs retries, progress and patient timeouts.
12. **Orphan S04 test data:** test recipes `3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` in DynamoDB (`a6bfde90...` is the good run).
13. **First real cost:** 41.6 s of audio about $0.004; upload complete to `checked` 33 s (audio 6, Transcribe 16, rest 11).
14. **Fixture notes for S08:** "35 कटोरी" after "और", "4 लोगों" as a digit.
15. **Rule labeller limits (safe, unplaced) after the vocabulary review:** "पूरी" is read as "whole", never the bread ("पूरी तल लो" loses it); "थोड़ा" is never an amount (the line keeps her words, no amount); "निकाल लो" and transfers wait for S07; "जीरे का तड़का" is unplaced; a participle after a name ("प्याज कटा टमाटर डालो") is unplaced; bare participles cover six stems only. Earlier gaps: meaning-only forgot phrasings ("अरे ये तो रह गया था", "इसका तो ध्यान ही नहीं रहा"), verbs not in the tables ("सर्व करना"), participles before an ingredient ("पिसी चीनी"), "ढक के 5 मिनट पकाओ". The Bedrock labeller (S06) should do better; compare on the same eval.
17. **Assumed pans (S07, D2 revised):** until S13 video exists, unnamed lines with several pans open follow the thread as assumptions (`labels_two_parts`: 4 lines). A wrong thread puts an item in the wrong pan until she taps to change; grams never use it.
18. **Done-moment visits are read from unplaced lines too** ("अभी नहीं हुआ" is unplaced by the rule labeller because of the negation). Code reads her words with `kitchen_words`; the line still goes to "We didn't understand".
19. **Rule labeller and pans:** it gives no letter for "इसमें", so pan letters come only from named cookware; the thread is code's last pan used. Bedrock may add letters.
16. **Labeller prompt examples are generated** (by a script, from the rule labeller's own reading plus hand fixes) and checked by tests, but the Hindi and the choice of examples need the user's eye before Bedrock uses them.

## Test results

- S07 (2026-12-18, after the user's two changes): `.venv/Scripts/python.exe -m pytest tests/unit`: **911 passed, 3 xfailed** (was 788 and 5; the vessels and time_tags stubs are built). New `test_timeline.py`, `test_vessels.py`, `test_done_moment.py`, `test_second_opinion.py`. Planted errors **109 of 109** (82 old, 6 new label cases, 21 new state cases in `state.json`). `scripts/run_labeller_eval.py --labeller rules`: 27 right, 0 wrong, 3 abstained, 0 invented (unchanged). `ruff check backend tests scripts` clean. No sam, no deploy.
- S06 (2026-12-18): 788 passed, 5 xfailed; planted 82 of 82; `sam build` ok; live run passed.
- Earlier results: `docs/reference.md`, "Earlier test results".

## Pending work

S01 remainder (Bedrock check), S05 Hindi review, S06 remainder, S08 to S18 (`tasks/`), prerequisites P1 to P8 (`TASK.md`).
