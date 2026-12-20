# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details, file lists and older results are in `docs/reference.md`.

**Last updated:** S11 gate 2, 2026-12-20 (built locally, waits for review). S17 is paused at gate 1 until the P7 results. The deploy runbook also waits for review.
**Current phase:** S10 built locally, not deployed (page tested against a fake server only). S09 is live (runs 1 and 2 passed). The model provider is Groq, off by default.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (deploy), S05 (user's Hindi review), S06 (eval with a model, plain page, CLAUDE.md trim), S09 (split test, P5 phone checks), S10 (built locally, nothing deployed), S11 (built, not deployed) | **S11 (Opus, medium)**, current. S17 paused, waits for P7 |

## Exact next step

1. **S11 (Opus, medium): gate 2 waits for the user's review** (`tasks/S11.md`, "Added in gate 2"). Built: the limits, the number check, agent Lambda, `Agent` and `AgentModel`, `POST /recipes/{id}/answers`. Nothing deployed, no model call made. Then the user decides issue 47 (notice wording) and runs the runbook; the next build session is S17 gate 2 (Opus, high) if P7 is in, otherwise S12a (Sonnet, medium).
2. **Not yet reviewed or run:** `docs/deploy-runbook.md` (steps 0 to 11).
3. **User, next:** review `docs/deploy-runbook.md`, then run steps 0 to 4 (free; add `AlertEmail` to `samconfig.toml` first), then P7 on the phone (`docs/p7-checklist.md`) and send the results. Steps 5 to 10 spend money or use Groq and each waits for the user's "go".
4. **S17 (Opus, high) is at gate 1:** the geometry core is in `web/setup/ar/` (`measure.js` runs it all), tested on made-up katoris only. After the user's review **and** the P7 results: gate 2, the WebXR page, using `readFrame`, `measure` and `CaptureGuide` as they are. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
5. "Needs AWS" items 1 to 6 and the user's commit.
6. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`; show `Line.only_if` next to the add.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. `sam validate --lint`, `sam build`, deploy. First `scripts/fetch_strands_layer.py`. New: 4 Lambdas, the Strands layer, the finish state machine, 7 parameters (the model settings, `Agent`, `AgentModel`). The template was checked only by `test_part_state_machine.py`.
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
| S11 | 2026-12-20 | Opus 5.5 | review | Gate 1: prompts, tools, answers, Strands layer. Gate 2: guardrails, order, agent Lambda, answer route. No git, no AWS, no model calls |
| S17 gate 1 | 2026-12-19 | Opus 5.5 | review | AR geometry core and tests. P7 results not received. No phone, no git, no AWS |
| Earlier | 2026-12-16 to 19 | Opus, Sonnet | | Runbook, S10, live runs 1 and 2, S00 to S09: `docs/reference.md`, "Live checks, session log" |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos, P7 AR phone tests (`docs/p7-checklist.md`; **results not received**: the S17 opening message of 2026-12-19 had every P7 field blank, so neither a pass nor a fail is recorded. S17 gate 1 needs no phone; gate 2, the live capture, waits for them), P8 real clips and demo recipe. P2 (Nova) is not needed while Groq is used.

## Decisions already fixed

Settled. Do not reopen them without the user.

- $200 credits, $20 monthly limit that pauses the project, working ceiling $10. Transcribe is the main cost (a 10 minute recipe about $0.07). Sydney only; recordings are stored in Australia.
- Finish race guard: one conditional update `recording` to `processing`. The join only adds links. Answers at review change data only. 60 minute cap.
- No size or range from a typical hand. Fill unknown: level to heaped, solids and powders only. Servings scale only from a stated base. "Thodi der" is never a misheard amount.
- AR keeps its half-day cap, and its fallback is photo setup plus her hand plus one answer. S17 follows P7 (build order: `TASK.md`), and AR is never dropped.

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
| S10 | **Groq replaces Bedrock** (user, 2026-12-19), one client, provider and model by setting. Off by default: `Labeller=rules`, `Joiner=rules`, `SecondOpinion=unsure`. `bedrock` settings still raise "not built". The rules are never overruled: the model sees only lines they left, and a suggestion that fails a check becomes a question. No model, or a limit reached: rules only, the recipe goes on |
| Runbook | Deploy parameters live in `samconfig.toml` (gitignored, no secrets, `parameter_overrides`; `AlertEmail` is added by the user); never use `--parameter-overrides` on the command line | User, 2026-12-19 |
| S10 page, runbook | Page API fields, DEV BUILD banner, the answer key file, Remove, tapped servings, unplaced lines: in the reference, "Moved from PROJECT_CONTEXT, 2026-12-20" |
| S11 | **The agent is off by default** (`Agent=rules`); on, the privacy notice shows too. Code chooses first, the model may only replace the whole choice. At most 6 questions: extra ones are treated as skipped. The model never gets `publish`, only her tap. Own small Strands model class over `model_client.py`; Strands in its own layer, checked for Linux files (user, 2026-12-20) |
| S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest; unclear amounts may fill up to 6. The model's plan is refused over 6, or without a must-ask question. 20 tool calls a run, 6 agent requests a recipe |
| S11 | **Agent model is its own setting, `AgentModel`, default `openai/gpt-oss-120b`** (user, 2026-12-20). The labeller's placeholder is now `qwen/qwen3.8-27b`, so the two do not share a limit; if `model_compare.py` picks gpt-oss-120b for the labeller, they do again. The vision tools raise "not built yet" until S13 and S15. S11 runs before S17 and S12a |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

## Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: all word tables in `backend/andaaz/rules/`, `vocabulary_cases.yaml`, `labeller_sentences.yaml` (30 unchecked), the labeller prompts and their examples (now also `place_lines.md`). "मात्रा" to be tried with real users.
- 15. **AR error width, provisional:** 5 percent each way on width (`TRACKING_ERROR`, the narrow end of the design), 5 percent on shape, plus the wall (up to 1.5 mm steel, 5 mm cup, an assumption). Consequence: high over low is about 2 to 3, at best 1.7, and the card needs 1.22, so **an AR size alone never shows grams**. The user to decide. Palm ratio still has no figure: ask before S15.
- 45. **S17 core limits:** wide shallow vessels (plate, flared bowl) and round bowls above about 40 degrees hide their wall: refused (`wall_hidden`). Spoons: range about 6 times wide. Assumed, to check on the phone: AR's level within 1.1 degrees, focus from 15 cm. About 40 ms a frame on the laptop, so the phone needs a worker.
- 36. CLAUDE.md: two stale remarks about the agent's model (section 3 "model decided in S11", section 4 "Frame comparison and the agent"). For the S12b trim, with the user's agreement.
- 37. **Privacy:** with the model on, her transcribed lines leave AWS Sydney for Groq. Audio never does. The notice is built on the pages (shown unless `off`), not deployed.
- 38. **Which Groq model is better is not known.** No recorded answers exist. `ModelName` defaults to `qwen/qwen3.8-27b` only as a placeholder. The answer key (`tests/eval/live_run1_key.json`) was written by Claude and needs the user's eye.

**Limits and risks**
- 2, 5, 12, 13, 18, 24: small, still open, only in the reference.
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands; the 15 percent katori threshold is a guess (P6, S15).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured; resuming needs the same phone and browser.
- 14, 15b, 19, 33. Rule labeller limits: 107 of 156 lines of live run 1 unplaced; no pan letter for "इसमें"; some size lines, participles and forgot phrasings.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/` is deleted after 7 days: S13 must cut clips into `clips/` before that.
- 31. Transcribe turns some fractions into whole numbers. A wrong number that looks normal is still unseen.
- 35. S10 step 1 fixes not run live. A run with a failed piece ends green: look at the `PART#` item.
- 39. **Several dishes in one recording:** the same cooker used for rice, dal and chana stays one pan and one phase, because she never says it was emptied (live run 1). Order and amounts are right, the split is not.
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules** (a part with `model_partly` still counts as `on`). A model second opinion that fails is not recorded, so it never shows as `rules_only`.
- 44. **The frame-comparison model must be decided with the user before S13** (agent part closed 2026-12-20, see the decision log). Groq has not been checked for a vision model. Nothing in S13 may assume Nova.
- 42. **The Hindi of the finish screens is mine, not approved (review skipped by the user for now):** the approved wording was not in the repository (`web/js/strings.js`, "After Finish" and `modelNotice`). The user to read it. `watchAudioCheck` in `web/js/watch.js` is no longer used by the page (kept with its tests).
- 46. **S11:** how well the real model chooses is not known (hand-written answers only). Strands has not run on Lambda. `prep_never_added` and `promise_kept` answers stay a note and do not move the ingredient.
- 47. **Privacy notice and typed answers:** with `Agent=model`, what she types on the review page, her utensil names and dictionary words may go to Groq. The notice names only spoken words. New wording needs the user's approval; until then keep `Agent=rules`.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 34 (Finish not sent; S10 step 2 now moves the status).

## Test results

- **S11 gate 2, 2026-12-20:** the pytest command below: **2580 passed, 6 xfailed**. `ruff`: clean. Strands layer check: 41 packages, Linux x86_64, no problems. No web file changed. `sam validate` not run (the user's step).
- **S17 gate 1, 2026-12-19:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2367 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **117 of 117** (34 new in `ar.test.mjs`). `ruff`: clean.

## Pending work

S05 Hindi review, S06 remainder (model eval, real P8 clip, CLAUDE.md trim in S12b), S09 checks, S10 live run, S17, S12a, S11, S12b, S13 to S16, S18 (`tasks/`), prerequisites (`TASK.md`).
