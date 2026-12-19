# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". File lists, contract field names, PART item fields, key numbers and older test results are in `docs/reference.md` (look up by section).

**Last updated:** S10 build step 1 (S09 fixes A to E) built locally, 2026-12-19. Waiting for the user to deploy it and run the 12 minute split test
**Current phase:** S09 is deployed, and live runs 1 and 2 passed (user, 2026-12-19). The part pipeline runs in Sydney with the rule labeller. S10 is being built in six steps; only step 1 exists, and it is not deployed. The whole-recipe check, grams engine, `card.py` and `recipe_info.py` have no Lambda calling them until S10 step 5. Bedrock is still blocked.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (Bedrock check only), S05 (user's Hindi review), S06 (Bedrock labeller, eval, plain page, CLAUDE.md trim left), S09 (deployed, live runs 1 and 2 passed; the P5 phone checks left), S10 (step 1 of 6) | user deploys step 1 and runs the split test, then S10 steps 2 to 5 |

## Live pulao, with issues 20 to 23 fixed (2026-12-19, local rerun)

Recipe `1091283db90cf6c6f98e66970d8a2d31` (kept in DynamoDB as test data), its saved segments relabelled locally. Title "मटर पुलाव", servings 4, salt once ("डेढ़ चम्मच"), no failures, 9 questions in Hindi (4 blocking; only S11 applies the limit of 6). No line shows grams: utensil sizes come from S12, S15 and S17. The stored copy still has the old labels. How it works: `docs/reference.md`, "Issues 20 to 23"; the live run itself: "S08 live run".

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

- **Transfers in the rule labeller** (S07, user's decision D5): "tadka dal mein daal do" stays unplaced until Bedrock or a later vocabulary pass. `vessels.py` handles transfer labels (tested with hand labels).
- **"Aise" picture and 2 s clip from her video** (S08): now a task in `tasks/S13.md`. Until then it is a question.
- **Video and position pan signals** (S07): interfaces return "unavailable" until S13.

## Exact next step

0. **User: deploy S10 step 1 and the site, then upload about 12 minutes as one file** and tap ख़त्म only after the split (about $0.07 of Transcribe). Expect: 2 `PART#` items, both `checked` and with `upload_complete`, `finish_requested` true, and `status` still `recording` (nothing moves it until step 2).
1. **Then S10 steps 2 to 5** (finish trigger, join, phases and steps, build and save), and **stop again before step 6** (the page). The approved plan is in `tasks/S10.md`, "Approved plan".
2. Phone checks left from S09: "Needs AWS", item 4.
3. **S10** must call `state.work_out` with `second_opinion.from_setting()` and store the opinions and placements; add `SECOND_OPINION` (default unsure) to `template.yaml`. It also stores the grams after `checker.grams.check_grams`, and the title and servings as separate fields (`tasks/S10.md`). **S10 also owns the finish transition:** `POST /recipes/{id}/finish` only sets `finish_requested`; S10 adds the conditional `recording` to `processing` update that both the API and the last part's end use, and starts the finish run. It must read `META.edited` (no durations when true), `META.servings_answer` (her own answer, only for a base number of people), and each part's `offset_seconds` and `overlap_before` (pieces of a whole upload share one clock).
4. **S11:** ask in `questions_by_priority` order, cap at 6 (target 3); store her answers in `CheckSettings` (`sensitive_answers`, `texture_answers`, `plain_weight_confirmed`, `title_answer`, `servings_answer`). A skip or "nahi, badlo" confirms nothing. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`.
5. S06 left: Bedrock labeller (blocked), eval run, plain page in `web/`, real P8 clip, CLAUDE.md trim.

**Deploy failure found 2026-12-19:** Step Functions rejected the machine with DUPLICATE_STATE_NAME (names must be unique across Map insides too). The states inside the Map are now `MarkPieceFailed` and (since S10) `PieceMarkedFailed`; `test_part_state_machine.py` walks nested Map and Parallel states and checks names, reachability and Next/End rules. Deployed since with S09.

## Needs AWS (Claude runs none of it, on the user's instruction)

0. S10 step 1: "Exact next step", item 0. Items 1 and 4 below were deployed by the user with S09; item 3 is this same split test. Items 2 and the phone checks in 4 are not recorded as done.

1. `sam build` and deploy: new API permissions and methods, audio function (900 s, 10 GB temp), state machine with a Map state, new `raw/` extensions.
2. One live run of a recorded 2-part recipe: the `complete` route creates the object, the pipeline starts, `DELETE .../parts/last` and `DELETE /recipes/{id}` leave nothing in S3 or DynamoDB.
3. One live run of a whole upload of about 12 minutes (about 12 min of Transcribe, $0.07): the Map state runs 2 pieces, the overlap words are dropped, `offset_seconds` is right. The Map state definition has only been checked by `tests/unit/test_part_state_machine.py`, never run.
4. Build the site with `python scripts/build_web.py --api-url <ApiUrl>` (asks the user first, it is a `scripts/` file), upload `dist/web` to the site bucket, set `SiteOrigin` to the CloudFront URL. Phone checks: wake lock, screen lock and background mid-upload, a 10 minute part, a slow uplink, airplane mode in the middle of a chunk and a reload, picking the same file again. P5 (10 minute recording, screen on), the browser PUT from CloudFront to S3 reads the `ETag` header (S3 CORS exposes it; set `SiteOrigin` to the CloudFront URL).

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S10 step 1 | 2026-12-19 | Opus 5.5 | review | S09 fixes A to E with tests, stopped at the user's gate. No git, no AWS |
| Live run 2 | 2026-12-19 | user | done | The same 6 minute whole upload after the live run 1 fixes: `finish_requested` true, the cumin came back suspect with no stored amount, conditions saved as `only_if` |
| Live run 1 fixes | 2026-12-19 | Opus | review | Fixes 1 to 8 with tests. No git, no AWS |
| Live run 1 analysis | 2026-12-19 | Opus | review | Six minute upload, rule labeller. Breakdown, causes and fixes proposed; fixture and `test_live_run1.py` added. No code changed, no git |
| S09 | 2026-12-19 | Sonnet | partial | API routes, whole upload split and Map state, resume route, `web/` (gate, questions, record, upload, resume, failure handling), `scripts/build_web.py`. No git (not even read-only), AWS or sam |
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
| S09 | A whole upload is one part at first. The audio step cuts it into 5 to 10 minute pieces (a pause between 8 and 10 minutes, else 10) and each piece becomes its own part (`PART#01` to `PART#0k`, at most 9) for the Map state. Pieces start 3 s early; words that end inside that overlap are dropped from the later piece. A recorded part or an upload in parts is never cut. No piece is ever shorter than 5 minutes unless the whole is under 10 | Keeps the one-part-one-pipeline shape and the `part * 1000` line numbers |
| S09 | The server numbers parts, and "older than part N" is a warning in the response (from the file's last-modified time), never a refusal. Discard last part refuses while the part is being processed (`part_still_processing`). Discarding everything is refused while `processing` or `published` | Never race the pipeline |
| S09 | Failed uploads never trap her (user's rules a to h): parts go up one at a time in order; the local copy (IndexedDB slices, or the file she picks again, checked by name, size and lastModified) is deleted only after `/complete`; a retry resumes from S3's own part list (`/parts/{n}/resume`); 3 retries with 1, 3, 8 s waits, then [फिर से भेजें] and [हटाएँ]; 4xx answers are not retried; discard deletes only the unsent part (server route only if it reached the server); the tab hidden pauses tries instead of spending them; low space is warned before recording | User's decision |
| S09 | The kitchen-set gate is a hard block. The only way past it is a development build (`VITE_DEV_SKIP_KITCHEN=1 python scripts/build_web.py`); a normal build removes `web/dev/`, the marked blocks and the string. The page reads nothing from its address (a test checks) | User's decision |
| S09 | Whole uploads stay capped at **60 minutes** (user confirmed 2026-12-19). The browser refuses only a length it can read and that is over 60. An unreadable length is allowed: the browser tells the server all the room left, and the audio step fails the part with `failure_code` over_60_minutes and `failure_minutes`, which the page shows with the same Hindi message | User's decision |
| S09 | A recorded part is cut over to the next one by itself at 14.5 minutes (the server refuses over 15), with the line "हिस्सा N शुरू हुआ". Before that she is only asked to stop (9 min cue, 12 min softer cue). Approved by the user | Never a failed upload for a long tadka |
| S09 | `GET /cooks/{id}/kitchen-set` returns only a count of utensils; the cook id is not a secret strong enough for sizes or names. Resume uses the recipe id and edit token kept in the browser | No cook-level login exists |
| S08 | All S08 decisions still apply. Most used: every size and gram value is a range (her stated size 30 percent each way, weighed 5 percent); grams only when high over low is at most 1.1/0.9; change no width without the user. Corrections always block. Nothing is dropped before S11. A saved answer never allows grams | `docs/reference.md`, "Decisions S08" |
| Issues 20 to 23 | Label type `recipe_info`. Title and servings are her words only, separate, optional, never blocking. No title: empty, she may type one, never a general name like "My Recipe" | User approved 2026-12-19 |
| Issues 20 to 23 | 20 or more people is asked, never refused; a possible misheard range shows both readings ("3-4", "34"). Ranges and hedges stay and pre-fill. Negation gives no count. Several dishes: none is picked | User's conditions |
| Issues 20 to 23 | Questions in everyday Hindi by default, Hinglish stored too, the reason only in `log_detail`. No type without approved wording (a test checks) | User approved 2026-12-19 |
| Wording | No wording may make her feel she made a mistake. "Nahi, kuchh aur kaha tha" always leads to the real amount: never a line with no amount and no open question. "Yahin theek hai" only for a step's place. No pan name or number is ever made up. "Naya" stays in a title. Open issue numbers are never reused | User, 2026-12-19 |
| Issue 22 | A replaced amount never reaches the card. The old line stays, marked `replaced_by`. A "sorry" with no clear target keeps both, behind a blocking question | User's decision |

| Live run 1 | More than 4 spoons of a spice or of salt is a blocking safety question with no stored value. Never for oil or ghee. A question only, no value is ever filled in (`rules/spice_words.py`, `doubted.py`) | User approved 2026-12-19 |
| Live run 1 | The digit "1" before one of her own units is a blocking question ("एक" is not). One false alarm on the jaggery is accepted. If the cap of 6 is reached, safety questions come first | User approved 2026-12-19 |
| Live run 1 | An amount followed by "नहीं" is taken back: never a value, never asked as "did you say this?". The next line gives the new amount if it names the same thing or nothing; otherwise a blocking question (`numbers.is_taken_back`) | User approved 2026-12-19 |
| Live run 1 | A condition cut off by a pause stays on the line as `Line.only_if`, in her words. **S16 must show it next to the add.** Drops (`UnitKind.DROP`) never give grams or a fraction | User asked for fixes 5 and 8 |
| Live run 1 | The Finish tap is remembered in the browser until the server has it, is sent even from a hidden tab, and is sent again on the next visit. Continuing the recording takes it back | User asked for fix 7 |
| S10 | Retry a failed part at most 2 times; "go on without it" and [हटाएँ] are there the whole time. A failed part is never left out silently. Rule-based join for two link types only (a cue and a correction at the start of a part); anything unsure is a question. New names: status `finish_failed`, items `PHASE#` and `STEP#`, kept private prefix `drafts/`. The Hindi of the finish screens is approved; "the draft screen is not built" is temporary until S12 | User approved 2026-12-19 |
| S10 | The save step must survive DynamoDB throttling (5 write units): retries with backoff, and a test that throttles partway | User, 2026-12-19 |
| S10 | The edit token stays in the browser after Finish. Finished recipes move to `andaaz.earlier` when she starts a new one. A repeated Finish is a 200 with the status; going on recording (`DELETE /recipes/{id}/finish`) or adding a part takes Finish back on the server | Without the token she could never answer a question on her draft |

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Assumptions to weigh in S18:** heap factors (own geometry: katori 1.2 to 2.0, glass 1.0 to 1.2, spoon 1.5 to 2.0; a cup counts as a katori), weighed width 5 percent, weight bands (powder 15, grain and soft 5, liquid 2 percent), besan (looks light), split dals (USDA weighed whole ones).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`. S08 added `rules/sensitive_words.py`, the mix-up lists in `number_words.py` and the food names in `rules/weight_per_ml.py`. Issues 20 to 23 added `rules/question_words.py`, `rules/title_words.py` and the people words in `number_words.py`. "मात्रा" is to be tried with real users. Live run 1 fixes added `rules/spice_words.py`, the "बूँद" unit, "फेट", and the squeeze, water and hand words in `labeller_words.py`, plus the page text `tapFinish`.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 built retries, progress and a 5 minute chunk timeout; not tried on a real slow link.
30. **S09 limits:** a file whose length the browser cannot read is claimed as all the remaining minutes until the audio step measures it, then `total_seconds` takes the real length. "इसी के साथ ख़त्म करें" with an unsent part tells her to resend or delete it first. Resume of a recording needs the same phone and browser (the edit token and the saved copy live there). No picture step exists in S09 (utensil photos are S12 and S17), so nothing optional needed a skip.
28. **Minutes are the browser's claim until measured.** The audio step now replaces a part's claimed seconds with the real ones in `META.total_seconds` (once per part). Her daily count is corrected the same way (limit is 120 minutes a day, `DailyMinutesPerCook`). Also fixed in S09: a single request larger than the daily limit used to pass when the cook had no usage yet.
29. **`raw/` is deleted after 7 days** by the lifecycle rule, but "Watch how she did it" (S13) plays her original clip. S13 must cut the clips into `clips/` (kept) before then.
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
31. **Transcribe writes some fractions as whole numbers (live run 1). Now asked, not solved:** "सवा चम्मच" became 12 and "पाव" became "1", at confidences that do not separate right from wrong ("3.5" was right at 0.20). Still unseen by any rule: a wrong number that looks normal, such as 3 spoons of a spice, or 12 of something that is not a spice.
32. **Fixed 2026-12-19 (live run 1):** "2.5 नहीं", "एक 1 चम्मच तेल", the cut-off "अगर", squeezing water out, and "हल्के हाथ", "फेट", "बूँद तेल" as names. Limits: the oil question is not blocking (oil is no risky ingredient); "अगर ... / add" without "तो" is not linked; "फेट लीजिए" and "हल्के हाथ से धोना है" go to "We didn't understand".
33. **Rule labeller coverage (live run 1):** 103 of 156 segments unplaced (107 after the fixes: wrong labels became unplaced). By hand, for the 103: 15 hold an amount, 23 a step, 5 a condition, 4 say which utensil, 1 the servings, 31 tips or reasons, 24 talk.
34. **Finish was never sent (live run 1), fixed and confirmed in live run 2** (`finish_requested` true). `status` stays `recording` until S10 step 2.
35. **Found in S10, fixed locally, not run live:** after a whole upload was split, Finish was refused (`part_not_uploaded`) and the page offered a delete that removed the whole recording; one failed piece stopped the other pieces for ever; the page threw away the edit token. A part run whose piece failed now ends green in Step Functions: look at the `PART#` item, not at the run's colour.
27. **An amount she types gives no grams yet**, and "आपका यह गिलास?" has no question type until S11 or S12.

## Test results

- S10 step 1 (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **2073 passed, 6 xfailed**. Node tests 52 of 52. `ruff check backend tests scripts` clean. The new tests failed on the old code first. Not run live.
- Live run 1 fixes (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **2063 passed, 6 xfailed** (5 in `test_live_run1.py`, 1 pictures). Planted errors **172 of 172**. Eval 27 right, 0 wrong, 3 abstained, 0 invented. Node tests 41 of 41. `ruff check backend tests scripts` clean. Not run live.
- Live run 1 fixture (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1955 passed, 9 xfailed** (8 new strict xfails in `test_live_run1.py`, each with its reason). Planted errors and eval unchanged.
- S09 (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1947 passed, 1 xfailed** (87 in `test_uploads.py`, 19 in `test_web.py` which also runs the 33 node tests in `tests/web/`). Planted errors 172 of 172. Labeller eval: 0 wrong, 0 invented. `ruff check backend tests scripts` clean. Not run live.
- Wording decisions (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1833 passed, 1 xfailed** (pictures, S13). Planted errors **171 of 171**. Labeller eval (rules, all 30): 27 right, 0 wrong, 3 abstained, 0 invented (unchanged). `ruff check backend tests scripts` clean. Not run live. Before it, issues 20 to 23: 1724 passed, planted 158 of 158.
- Earlier results: `docs/reference.md`, "Earlier test results".

## Pending work

S01 remainder (Bedrock check), S05 Hindi review, S06 remainder, S09 to S18 (`tasks/`), prerequisites P1 to P8 (`TASK.md`).
