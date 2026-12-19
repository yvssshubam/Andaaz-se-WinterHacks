# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details, file lists and older results are in `docs/reference.md` (look up by section, never end to end).

**Last updated:** S10 step 6 (the page) and its API fields built locally, 2026-12-19. Not deployed (no git changes, no AWS). Next: the user's review of the AR plan
**Current phase:** S10 step 6 renders against a fake server (`tests/web/preview/`), the user reviews it next. Earlier: stopped at the gate before step 6. S09 is live (runs 1 and 2 passed). On disk: after Finish the parts are joined, checked, shaped into phases and steps, and saved as a draft. Bedrock is not used: the model provider is Groq, and it is off by default.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (deploy), S05 (user's Hindi review), S06 (eval with a model, plain page, CLAUDE.md trim), S09 (split test, P5 phone checks), S10 (all 6 steps built locally; the page calls the real API with the two new fields but has never run against the deployed stack; nothing deployed) | user does P7 (`docs/p7-checklist.md`, including the tilt and distance bands in `two_tap_measure.html`), then S17 (new Opus session) |

## Exact next step

1. **Done:** `two_tap_measure.html` allows Mark point only at tilt 30 to 45 degrees and distance 20 to 30 cm, and records both with each reading. Built and tested with a fake WebXR session; not yet tried on a phone.
2. **Claude, next:** write `docs/deploy-runbook.md` for the user's review (deploy, `Needs AWS` items in the order that closes most per deploy, the 12 minute split run, wiring the site with `scripts/build_web.py --api-url`). No deploy by Claude.
3. **User:** deploy, then do P7 on the phone (`tests/p7/phone_check.html` and `two_tap_measure.html`, over localhost with `chrome://inspect` port forwarding) and send the results.
4. **S17, a new Opus session, high effort**, once P7 is done (pass or fail). If P7 fails, S17 builds and tests the geometry core on synthetic ellipses, records the failure and the phone model here, and stops to ask about the live part. Build order: S10, S17, S12a, S11, S12b, S13 to S16, S18 (`TASK.md`). Decide the frame-comparison and agent model (issue 44) before S11 and S13.
5. Then "Needs AWS" items 1 to 6, the user's commit, and S11.
6. **S11:** replace `AgentNotBuiltYet` in `finish.asl.json`. `QUESTION#` items are saved in the order to ask; cap at 6 (target 3), safety first. Store her answers in `CheckSettings` (`sensitive_answers`, `texture_answers`, `plain_weight_confirmed`, `title_answer`, `servings_answer`) and run `draft.build_draft` again. A skip or "nahi, badlo" confirms nothing. The model is open (issue 44).
7. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`; show `Line.only_if` next to the add.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. `sam validate --lint`, `sam build`, deploy. New: 3 Lambdas, the finish state machine, 5 parameters (`Labeller`, `Joiner`, `SecondOpinion`, `ModelProvider`, `ModelName`). The template was checked only by `test_part_state_machine.py`.
2. `/andaaz-se/groq-api-key` must use the default `aws/ssm` key. With a customer key the Lambdas also need `kms:Decrypt`.
3. **Model comparison:** `python scripts/record_model_answers.py --yes`, then `python tests/eval/model_compare.py` (offline). 12 Groq requests; her words of live run 1 go to Groq. Then set `ModelName`, and try `Labeller=rules_plus_model`.
4. Split test: about 12 minutes as one file, ख़त्म after the split (about $0.07). Expect 2 `PART#` items, both `checked`, then `status` `processing` and after it `review`, with `PHASE#`, `STEP#`, `QUESTION#` items and `drafts/<recipe>/draft.json`.
5. A 2-part recording, and a failing one (a non-audio file): retry, go on without it, Finish. `DELETE /recipes/{id}` must leave nothing in S3 or DynamoDB.
6. Site and phone checks from S09: build with `scripts/build_web.py --api-url <ApiUrl>`, upload `dist/web`, set `SiteOrigin`. Wake lock, screen lock and background mid-upload, a 10 minute part (P5), slow uplink, airplane mode mid-chunk and a reload, picking the same file again, `ETag` readable from CloudFront.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Deferred features

Never deleted: each stays listed until it is built.

- **Visual design of the website** (user, 2026-12-19): deferred. The pages are unstyled on purpose; only the privacy notice, the status card and the flows must work. Never delete the notice.
- **Transfers in the rule labeller** (S07, D5): "tadka dal mein daal do" stays unplaced. `vessels.py` handles transfer labels; the model may not suggest them yet.
- **"Aise" picture and 2 s clip from her video** (S08): a task in `tasks/S13.md`. Until then a question.
- **Video and position pan signals** (S07): "unavailable" until S13.
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored; the line stays a question.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| Order change | 2026-12-19 | Sonnet 5.5 | review | S17 moved up, S12 split into S12a and S12b (`TASK.md`, `tasks/S12.md`, `tasks/S17.md`), P7 checklist, failed-part Remove fix. No git changes, no AWS |
| S10 step 6 | 2026-12-19 | Sonnet 5.5 | review | The page after Finish, the Groq notice, preview. Backend untouched, no git changes, no AWS |
| S10 steps 2 to 5 | 2026-12-19 | Opus 5.5 | review | Finish trigger, join, phases and steps, build and save, Groq client. Stopped at the gate. No git, no AWS, no model calls |
| Earlier | 2026-12-16 to 19 | Opus, Sonnet | | S10 steps 1 to 5, live runs 1 and 2, S00 to S09: `docs/reference.md`, "Live checks, session log" |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos, P7 AR phone tests (`docs/p7-checklist.md`; S17 follows it), P8 real clips and demo recipe. P2 (Nova) is not needed while Groq is used.

## Decisions already fixed

Settled. Do not reopen them without the user.

- $200 credits, $20 monthly limit that pauses the project, working ceiling $10. Transcribe is the main cost (a 10 minute recipe about $0.07). Sydney only; recordings are stored in Australia.
- Finish race guard: one conditional update `recording` to `processing`. The join only adds links. Answers at review change data only. 60 minute cap.
- No size or range from a typical hand. Fill unknown: level to heaped, solids and powders only. Servings scale only from a stated base. "Thodi der" is never a misheard amount.
- AR keeps its half-day cap, and its fallback is photo setup plus her hand plus one answer. **Build order changed 2026-12-19 (user): S17 runs right after S10, before S12a.** It follows P7 (`docs/p7-checklist.md`) and AR is never dropped.

## Decision log

In full, with reasons: `docs/reference.md`, the "Decisions ..." sections. All still apply. Read the row before changing that area.

| Session | Decision in short |
| --- | --- |
| S00 | No subagents, Sonnet default, costly commands ask, Claude never pushes. This file stays under 15 KB |
| S06 | Line numbers are `part * 1000 + n`, never renumbered after the join |
| S08 | Every size and gram value is a range; grams only when high over low is at most 1.1/0.9; change no width without the user. Corrections always block |
| S09 | A whole upload is cut into 5 to 10 minute pieces, each its own part. Failed uploads never trap her. The kitchen-set gate is a hard block. Recorded parts cut over at 14.5 minutes |
| Issues 20 to 23 | Title and servings are her words only, separate, never blocking; no general name. A replaced amount never reaches the card. No question type without approved wording |
| Wording | Never makes her feel she made a mistake. "Nahi" always leads to the real amount. Issue numbers are never reused |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions with no stored value. "2.5 नहीं" is taken back. Conditions stay on the line |
| S10 | Retry a part at most 2 times, "go on without it" always there, never left out silently. Saving survives throttling. The edit token stays in the browser |
| Page API | `GET /recipes/{id}` gives `model` (`off`, `on`, `rules_only`) and per-part `no_speech`; `GET /cooks/{id}/kitchen-set` gives `model_setting`. Notice shown unless `off`. Never run on the deployed stack |
| Remove | A failed part has no Remove of its own (the server cannot remove one sent part); the whole-recording button says "पूरी रिकॉर्डिंग हटाएँ" and asks first; an unsent local part is removed alone |
| Order | AR (S17) first after S10; S12 split in S12a (setup, storage, API) and S12b (review, publish, CLAUDE.md trim). S17 sends nothing to the API until S12a | User, 2026-12-19 |
| S10 | **Groq replaces Bedrock** (user, 2026-12-19), one client, provider and model by setting. Off by default: `Labeller=rules`, `Joiner=rules`, `SecondOpinion=unsure`. `bedrock` settings still raise "not built". The rules are never overruled: the model sees only lines they left, and a suggestion that fails a check becomes a question. No model, or a limit reached: rules only, the recipe goes on |
| S10 | Unplaced lines become questions only with `rules_plus_model`, and only if refused by a check or if they may hold an ingredient; plain talk stays on "We didn't understand" |
| S10 | Servings she tapped that differ from her words: nothing saved, she is asked (both choices, none pre-filled) |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

## Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: all word tables in `backend/andaaz/rules/`, `vocabulary_cases.yaml`, `labeller_sentences.yaml` (30 unchecked), the labeller prompts and their examples (now also `place_lines.md`). "मात्रा" to be tried with real users.
- 15. AR has no single width figure, and palm-ratio sizes have none. Ask before S15 and S17.
- 36. **CLAUDE.md still says Bedrock, Nova Micro and Nova Lite** (sections 3 and 4). It needs the user's agreement to change.
- 37. **Privacy:** with the model on, her transcribed lines leave AWS Sydney for Groq. Audio never does. The site does not tell her yet.
- 38. **Which Groq model is better is not known.** No recorded answers exist. `ModelName` defaults to `openai/gpt-oss-120b` only as a placeholder. The answer key (`tests/eval/live_run1_key.json`) was written by Claude and needs the user's eye.

**Limits and risks**
- 2. "(A)" in the measuring doc is read as "Assumption".
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands; the 15 percent katori threshold is a guess (P6, S15).
- 5. Nova Micro has no structured outputs (only matters if Bedrock returns).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured; resuming needs the same phone and browser.
- 12. Orphan S04 test recipes in DynamoDB. 13. First real cost: 41.6 s about $0.004.
- 14, 15b, 19, 33. Rule labeller limits: 107 of 156 lines of live run 1 unplaced; no pan letter for "इसमें"; some size lines, participles and forgot phrasings.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 18. Done-moment visits are read from unplaced lines too.
- 24. "माँ की याद" as a title: accepted by the user, no extra filter. Other title limits are safe.
- 27. An amount she types gives no grams yet; "आपका यह गिलास?" has no question type until S11 or S12.
- 29. `raw/` is deleted after 7 days: S13 must cut clips into `clips/` before that.
- 31. Transcribe turns some fractions into whole numbers. A wrong number that looks normal is still unseen.
- 35. S10 step 1 fixes not run live. A run with a failed piece ends green: look at the `PART#` item.
- 39. **Several dishes in one recording:** the same cooker used for rice, dal and chana stays one pan and one phase, because she never says it was emptied (live run 1). Order and amounts are right, the split is not.
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules** (a part with `model_partly` still counts as `on`). A model second opinion that fails is not recorded, so it never shows as `rules_only`.
- 44. **The frame-comparison and agent model must be decided with the user before S11 and S13.** `compare_frames` and the agent were written for Nova Lite on Bedrock, which is gone. Groq has not been checked for a vision model or for the free limits (10 requests a minute, 100 a day). Nothing in S11 or S13 may assume Nova.
- 42. **The Hindi of the finish screens is mine, not approved (review skipped by the user for now):** the approved wording was not in the repository (`web/js/strings.js`, "After Finish" and `modelNotice`). The user to read it. `watchAudioCheck` in `web/js/watch.js` is no longer used by the page (kept with its tests).
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 34 (Finish not sent; S10 step 2 now moves the status).

## Test results

- **End of 2026-12-19:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2351 passed, 6 xfailed** (5 live-run-1 rule gaps, 1 pictures test for S13). `node --test tests/web/*.test.mjs`: **83 of 83**. Planted errors 189 of 189. Rules eval: 27 right, 0 wrong, 0 invented. `ruff check backend tests scripts`: clean. P7 pages: desktop Chrome with a fake WebXR session only. Earlier: `docs/reference.md`.

## Pending work

S05 Hindi review, S06 remainder (model eval, real P8 clip, CLAUDE.md trim in S12b), S09 checks, S10 live run, S17, S12a, S11, S12b, S13 to S16, S18 (`tasks/`), prerequisites (`TASK.md`).
