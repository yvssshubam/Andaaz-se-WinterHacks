# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". File lists, contract field names, PART item fields, key numbers and older test results are in `docs/reference.md` (look up by section).

**Last updated:** S08 (done, deployed and live), 2026-12-19
**Current phase:** Part pipeline live in Sydney with the rule labeller. **S07 and S08 are deployed and live** (2026-12-19): their parser, labeller and per-part checker rules run on every part. The whole-recipe check (`check_recipe`: pans, moves, sensitive amounts), the grams engine and `card.py` are uploaded, but no Lambda calls them until S10. Bedrock is still blocked.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (Bedrock check only), S05 (user's Hindi review), S06 (Bedrock labeller, eval, plain page, CLAUDE.md trim left) | fix open issues 20 to 23 (from the live pulao), then S09 (Sonnet, medium) |

## S08 result (2026-12-19, Opus)

Details: `docs/reference.md`, "S08" (also "S06 live run", "S07 result").
- Pulao: 9 questions now (hing, and level or heaped for her spoon and katori), 4 blocking. Over 6: only S11 applies the limit. With test sizes the engine gives only the ghee a range (about 5 to 25 g), and the card shows no grams for it: too wide for the display rule (within 10 percent of the middle).
- No live recipe shows grams yet: utensil sizes come from S12, S15 and S17.
- **Live run** (2026-12-19, `scripts/run_part.py local/preflight.wav --yes`, recipe `1091283db90cf6c6f98e66970d8a2d31`, kept in DynamoDB as test data): `checked` in 54 s (S06: 34 s, Transcribe was slower), 26 segments, 26 labels, 0 retries, 0 not understood, 27 lines, 2 questions (S13 misheard "35 कटोरी", S15 low confidence), 2 notes (S12, S16). About $0.004 (estimate). Labels, questions and notes are the same as local. `check_recipe` and `card.py`, run locally on the live output, give the same 9 questions and no grams on any line.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

- **Transfers in the rule labeller** (S07, user's decision D5): "tadka dal mein daal do" stays unplaced until Bedrock or a later vocabulary pass. `vessels.py` handles transfer labels (tested with hand labels).
- **"Aise" picture and 2 s clip from her video** (S08): now a task in `tasks/S13.md`. Until then it is a question.
- **Video and position pan signals** (S07): interfaces return "unavailable" until S13.

## Exact next step

1. **Fix open issues 20 to 23 before S09** (servings, title, replaced lines, question wording). The user still checks the new Hindi words (open issue 8).
2. **S09** (Sonnet, medium): recording in parts and uploads.
3. **S10** must call `state.work_out` with `second_opinion.from_setting()` and store the opinions and placements; add `SECOND_OPINION` (default unsure) to `template.yaml`. It should also store the grams after `checker.grams.check_grams`.
4. **S11:** ask in `questions_by_priority` order, cap at 6 (target 3); store her answers in `CheckSettings` (`sensitive_answers`, `texture_answers`, `plain_weight_confirmed`). A skip or "nahi, badlo" confirms nothing. **S16:** amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`.
5. S06 left: Bedrock labeller (blocked), eval run, plain page in `web/`, real P8 clip, CLAUDE.md trim.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S08 deploy | 2026-12-19 | Opus | done | S07 and S08 code on all 7 Lambdas, settings unchanged, one live run passed |
| S08 | 2026-12-19 | Opus | done | Rule tables, grams engine, vessel links, size statements. No git, AWS or sam (user's instruction) |
| S07 | 2026-12-18 | Opus | done | Time tags, pans, done moments |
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
| S07 | All S07 decisions still apply | `docs/reference.md`, "Decisions S07" |
| S08 | D1: sensitive and savoury lists, drink rule from the dish name, shimla and kali mirch are not chilli. D2: heap ranges (katori replaced, see below), a spoon to 2.0. D3: lines that put nothing in a pan get no grams. D4: her gram size holds for that food only | User approved 2026-12-19 |
| S08 | D5: grams from her own statement are still a range (width replaced, see below). D6: sensitive in real units is a note. D7: a saved answer saves the question (same ingredient, dish kind and amount) but never allows grams. D8: a cup is her utensil, no standard cup | User approved 2026-12-19 |
| S08 | Corrections always block; only the order of blocking questions follows ingredient risk. Nothing is dropped before S11 | User's condition |
| S08 | Rice or dal soaked, ground or roasted earlier in the recording gets no plain-ingredient grams until she confirms; washing does not count | User approved 2026-12-19 |
| S08 | Only saved sensitive and misheard answers never allow grams. A vessel link confirmed in an earlier recipe counts (`kitchen_set.py`); the size is read from the vessel. Automatic after 3 recipes that all picked the same vessel, always shown; ever a different final pick: never automatic, always the pre-filled question. Only her final pick in a recipe counts; after a vessel of that kind is added, only newer taps do. With several katoris, 1 or 2 confirmations: pre-filled question | User's decisions, 2026-12-19 |
| S08 | New label type `size_statement`: adds nothing, code reads the size. A "sorry" after it blocks and the size is not used; a food named only there is asked about | User asked; the line was on the "We didn't understand" list |
| S08 | `RecipeView` and settings live in `andaaz/view.py` (`checker/view.py` re-exports them) | `andaaz.state` could not be imported before `andaaz.checker` |
| S08 | Estimation only: every size and gram value is a range, from every source. What she states: 30 percent each way (`SAID_WIDTH`, provisional). Interval arithmetic: number x size x fill x weight, worst cases multiplied, no narrower method. Shown outward to 10 g (5 g below 50 g), never a midpoint. A "standard" katori is never hers. CLAUDE.md rule 6 edited to match | User's decisions, 2026-12-19. Change no width without their approval |
| S08 | `card.py`: grams only when high over low is at most 1.1/0.9 (before rounding), else her words, the fill and "Weigh one katori". Replaces the wide flag. `fill_habit.py`: "Level or heaped?", optional, per cook and utensil, counted like the katori rule. Her gram size stays wide until she says "same as your 200 g katori". "ek katori 200 ml ki hoti hai" for one only | User's decisions, 2026-12-19 |
| S08 | Heaped katori 1.2 to 2.0 (no fill word 1 to 2.0), glass 1.0 to 1.2: own geometry estimate. "Weighed by her": 5 percent each way (America's Test Kitchen, under 3 percent for the same method), level katori to level line only; any other fill multiplies by the fill range | User approved 2026-12-19 |

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Assumptions to weigh in S18:** heap factors (own geometry: katori 1.2 to 2.0, glass 1.0 to 1.2, spoon 1.5 to 2.0; a cup counts as a katori), weighed width 5 percent, weight bands (powder 15, grain and soft 5, liquid 2 percent), besan (looks light), split dals (USDA weighed whole ones).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
6. **Resolved in S08:** 20 or more of a household unit ("125 katori", "23 chammach") is now a misheard-amount question.
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`. S08 added `rules/sensitive_words.py`, the mix-up lists in `number_words.py` and the food names in `rules/weight_per_ml.py`.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 needs retries, progress and patient timeouts.
12. **Orphan S04 test data:** test recipes `3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` in DynamoDB (`a6bfde90...` is the good run).
13. **First real cost:** 41.6 s of audio about $0.004; upload complete to `checked` 33 s (audio 6, Transcribe 16, rest 11).
14. **S08 limits:** size lines with an action, a hedge ("samajh lo"), or no number and no meri/hoti/aata still go to her. A "saamagri" list gives the heading itself a pan and an ingredient (S05 and S07 behaviour, seen in S08). "पाने दो कटोरी", "सादे तीन कटोरी" are unclear or unplaced, with no suggestion.
15. **S15, S17:** the doc gives AR volume 15 to 30 percent but no single figure, and no width at all for a palm-ratio size. Ask before choosing.
15. **Rule labeller limits (safe, unplaced) after the vocabulary review:** "पूरी" is read as "whole", never the bread ("पूरी तल लो" loses it); "थोड़ा" is never an amount (the line keeps her words, no amount); "निकाल लो" and transfers wait for S07; "जीरे का तड़का" is unplaced; a participle after a name ("प्याज कटा टमाटर डालो") is unplaced; bare participles cover six stems only. Earlier gaps: meaning-only forgot phrasings ("अरे ये तो रह गया था", "इसका तो ध्यान ही नहीं रहा"), verbs not in the tables ("सर्व करना"), participles before an ingredient ("पिसी चीनी"), "ढक के 5 मिनट पकाओ". The Bedrock labeller (S06) should do better; compare on the same eval.
17. **Assumed pans (S07, D2 revised):** until S13 video exists, unnamed lines with several pans open follow the thread as assumptions (`labels_two_parts`: 4 lines). A wrong thread puts an item in the wrong pan until she taps to change; grams never use it.
18. **Done-moment visits are read from unplaced lines too** ("अभी नहीं हुआ" is unplaced by the rule labeller because of the negation). Code reads her words with `kitchen_words`; the line still goes to "We didn't understand".
19. **Rule labeller and pans:** it gives no letter for "इसमें", so pan letters come only from named cookware; the thread is code's last pan used. Bedrock may add letters.
16. **Labeller prompt examples are generated** (by a script, from the rule labeller's own reading plus hand fixes) and checked by tests, but the Hindi and the choice of examples need the user's eye before Bedrock uses them.
20. **Servings (live pulao, fix before S09):** "4 लोगों के लिए" is labelled `not_about_recipe`, so the saved recipe has no base servings. `servings.py` can read the 4 from her words, but nothing calls it.
21. **Title (live pulao, fix before S09):** "आज हम मटर पुलाव बनाएंगे" is labelled `not_about_recipe` and is not used as the recipe's title.
22. **Replaced lines (live pulao, fix before S09):** the corrected salt "दो चम्मच" (S14) still gets card text next to "डेढ़ चम्मच" (S15). A learner could add the salt twice.
23. **Question wording (live pulao, fix before S09):** questions show internal names to the cook, such as "Check this word (likely_misheard_half)". They need short Hindi or Hinglish wording.

## Test results

- S08 (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1498 passed, 1 xfailed** (pictures, S13). Planted errors **132 of 132**. Labeller eval: 27 right, 0 wrong, 3 abstained, 0 invented (unchanged). `ruff check backend tests scripts` clean. Live run: "S08 result" above.
- Earlier results: `docs/reference.md`, "Earlier test results".

## Pending work

S01 remainder (Bedrock check), S05 Hindi review, S06 remainder, S09 to S18 (`tasks/`), prerequisites P1 to P8 (`TASK.md`).
