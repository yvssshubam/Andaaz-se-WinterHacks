# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". File lists, contract field names, PART item fields, key numbers and older test results are in `docs/reference.md` (look up by section).

**Last updated:** the user's nine decisions on the question wording built locally, 2026-12-19 (waiting for their review)
**Current phase:** Part pipeline live in Sydney with the rule labeller (S07 and S08 code, deployed 2026-12-19). **The fixes for issues 20 to 23 are local only: not deployed, not committed.** The whole-recipe check, grams engine, `card.py` and `recipe_info.py` have no Lambda calling them until S10. Bedrock is still blocked.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (Bedrock check only), S05 (user's Hindi review), S06 (Bedrock labeller, eval, plain page, CLAUDE.md trim left) | user reviews the wording decisions, then S09 (Sonnet, medium) |

## Live pulao, with issues 20 to 23 fixed (2026-12-19, local rerun)

Recipe `1091283db90cf6c6f98e66970d8a2d31` (kept in DynamoDB as test data), its saved segments relabelled locally. Title "मटर पुलाव", servings 4, salt once ("डेढ़ चम्मच"), no failures, 9 questions in Hindi (4 blocking; only S11 applies the limit of 6). No line shows grams: utensil sizes come from S12, S15 and S17. The stored copy still has the old labels. How it works: `docs/reference.md`, "Issues 20 to 23"; the live run itself: "S08 live run".

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

- **Transfers in the rule labeller** (S07, user's decision D5): "tadka dal mein daal do" stays unplaced until Bedrock or a later vocabulary pass. `vessels.py` handles transfer labels (tested with hand labels).
- **"Aise" picture and 2 s clip from her video** (S08): now a task in `tasks/S13.md`. Until then it is a question.
- **Video and position pan signals** (S07): interfaces return "unavailable" until S13.

## Exact next step

1. **User reviews the updated wording and approves the final report.** Then commit, and deploy with the user's OK.
2. **S09** (Sonnet, medium): recording in parts and uploads.
3. **S10** must call `state.work_out` with `second_opinion.from_setting()` and store the opinions and placements; add `SECOND_OPINION` (default unsure) to `template.yaml`. It also stores the grams after `checker.grams.check_grams`, and the title and servings as separate fields (`tasks/S10.md`).
4. **S11:** ask in `questions_by_priority` order, cap at 6 (target 3); store her answers in `CheckSettings` (`sensitive_answers`, `texture_answers`, `plain_weight_confirmed`, `title_answer`, `servings_answer`). A skip or "nahi, badlo" confirms nothing. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`.
5. S06 left: Bedrock labeller (blocked), eval run, plain page in `web/`, real P8 clip, CLAUDE.md trim.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| Wording decisions | 2026-12-19 | Opus | review | "Nahi" leads to the real amount, pans by her sentence, utensil grammar, third title shape. No git, AWS or sam |
| Issues 20 to 23 | 2026-12-19 | Opus | review | Title, servings, replaced lines, question wording. No git, AWS or sam (user's instruction) |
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
| S08 | All S08 decisions still apply. Most used: every size and gram value is a range (her stated size 30 percent each way, weighed 5 percent); grams only when high over low is at most 1.1/0.9; change no width without the user. Corrections always block. Nothing is dropped before S11. A saved answer never allows grams | `docs/reference.md`, "Decisions S08" |
| Issues 20 to 23 | Label type `recipe_info`. Title and servings are her words only, separate, optional, never blocking. No title: empty, she may type one, never a general name like "My Recipe" | User approved 2026-12-19 |
| Issues 20 to 23 | 20 or more people is asked, never refused; a possible misheard range shows both readings ("3-4", "34"). Ranges and hedges stay and pre-fill. Negation gives no count. Several dishes: none is picked | User's conditions |
| Issues 20 to 23 | Questions in everyday Hindi by default, Hinglish stored too, the reason only in `log_detail`. No type without approved wording (a test checks) | User approved 2026-12-19 |
| Wording | No wording may make her feel she made a mistake. "Nahi, kuchh aur kaha tha" always leads to the real amount: never a line with no amount and no open question. "Yahin theek hai" only for a step's place. No pan name or number is ever made up. "Naya" stays in a title. Open issue numbers are never reused | User, 2026-12-19 |
| Issue 22 | A replaced amount never reaches the card. The old line stays, marked `replaced_by`. A "sorry" with no clear target keeps both, behind a blocking question | User's decision |

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Assumptions to weigh in S18:** heap factors (own geometry: katori 1.2 to 2.0, glass 1.0 to 1.2, spoon 1.5 to 2.0; a cup counts as a katori), weighed width 5 percent, weight bands (powder 15, grain and soft 5, liquid 2 percent), besan (looks light), split dals (USDA weighed whole ones).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`. S08 added `rules/sensitive_words.py`, the mix-up lists in `number_words.py` and the food names in `rules/weight_per_ml.py`. Issues 20 to 23 added `rules/question_words.py`, `rules/title_words.py` and the people words in `number_words.py`. "मात्रा" is to be tried with real users.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 needs retries, progress and patient timeouts.
12. **Orphan S04 test data:** test recipes `3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` in DynamoDB (`a6bfde90...` is the good run).
13. **First real cost:** 41.6 s of audio about $0.004; upload complete to `checked` 33 s (audio 6, Transcribe 16, rest 11).
14. **S08 limits:** size lines with an action, a hedge ("samajh lo"), or no number and no meri/hoti/aata still go to her. A "saamagri" list gives the heading itself a pan and an ingredient (S05 and S07 behaviour, seen in S08). "पाने दो कटोरी", "सादे तीन कटोरी" are unclear or unplaced, with no suggestion.
15. **S15, S17:** the doc gives AR volume 15 to 30 percent but no single figure, and no width at all for a palm-ratio size. Ask before choosing.
15b. **Rule labeller limits (safe, unplaced):** "पूरी" the bread, "थोड़ा" as an amount, transfers, "जीरे का तड़का", some participles and verbs, meaning-only forgot phrasings. Full list: `docs/reference.md`, "How the rule-based labeller works". Compare Bedrock on the same eval.
17. **Assumed pans (S07, D2 revised):** until S13 video exists, unnamed lines with several pans open follow the thread as assumptions (`labels_two_parts`: 4 lines). A wrong thread puts an item in the wrong pan until she taps to change; grams never use it.
18. **Done-moment visits are read from unplaced lines too** ("अभी नहीं हुआ" is unplaced by the rule labeller because of the negation). Code reads her words with `kitchen_words`; the line still goes to "We didn't understand".
19. **Rule labeller and pans:** it gives no letter for "इसमें", so pan letters come only from named cookware; the thread is code's last pan used. Bedrock may add letters.
16. **Labeller prompt examples are generated** (by a script, from the rule labeller's own reading plus hand fixes) and checked by tests, but the Hindi and the choice of examples need the user's eye before Bedrock uses them.
20 to 23. **Fixed 2026-12-19, numbers not reused:** 20 servings, 21 title, 22 replaced amounts on the card, 23 question wording (`docs/reference.md`, "Issues 20 to 23").
24. **Title and servings limits (safe, asked or left empty):** a title split by a pause over two segments; "चिकन दो प्याज़ा" and "दो कप के लिए" stay unplaced, but the question or reader still sees them; "आज की रेसिपी पोहा है" (one word) is asked, pre-filled; "आज की रेसिपी का नाम ... है" is not read. A phrase of two or more words that is no dish and is in no table ("आज की रेसिपी माँ की याद है") would be set as the title.
    **Known limitation, accepted by the user 2026-12-19:** "आज की रेसिपी माँ की याद है" is set as the title "माँ की याद", because code cannot tell it from a dish. No extra title filtering is to be added. A one-word title is never set, only pre-filled for confirmation.
25. **Wording (approved 2026-12-19):** the unnamed pan left over, the same-fill question, the sensitive and unsure question (names her amount and ingredient; with no ingredient it falls back to `low_confidence_amount`) and the pan count. `too_many_pans` shows a count only when every pan is named in her words and no line's pan is assumed or open; otherwise it asks only "क्या हर स्टेप सही बर्तन में है?".
26. **Texture buttons (decided 2026-12-19):** नरम = soft, मुलायम (बिना गाँठ) = smooth. Her spoken मुलायम is still read as soft (speech parser unchanged).
27. **An amount she types gives no grams yet**, and "आपका यह गिलास?" has no question type until S11 or S12.

## Test results

- Wording decisions (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1833 passed, 1 xfailed** (pictures, S13). Planted errors **171 of 171**. Labeller eval (rules, all 30): 27 right, 0 wrong, 3 abstained, 0 invented (unchanged). `ruff check backend tests scripts` clean. Not run live. Before it, issues 20 to 23: 1724 passed, planted 158 of 158.
- Earlier results: `docs/reference.md`, "Earlier test results".

## Pending work

S01 remainder (Bedrock check), S05 Hindi review, S06 remainder, S09 to S18 (`tasks/`), prerequisites P1 to P8 (`TASK.md`).
