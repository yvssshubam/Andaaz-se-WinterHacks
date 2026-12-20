# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details, file lists and older results are in `docs/reference.md`.

**Last updated:** S15 gate 1, 2026-12-20: palm-ratio maths built on made-up hands, **waiting for the user's review**.
**Current phase:** S10 and S11 built locally, not deployed (page tested against a fake server only). S09 is live (runs 1 and 2 passed). The model provider is Groq, off by default.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (deploy), S05 (user's Hindi review), S06 (eval with a model, plain page, CLAUDE.md trim), S09 (split test, P5 phone checks), S10 (built locally, nothing deployed), S11 (live runs), S17 (gate 1 of 3, paused until P7), S15 (gate 1 of 3) | **S15 gate 2 (Opus, high)** after the review. User: deploy, P7 |

## Exact next step

0. **S15 gate 2**, once the user has reviewed gate 1: matching against her kitchen set (`kitchen_set.py`), the palm-ratio branch of `compare_to_kitchen_set` in `agent/tools.py`, and what she sees when it is sure, unsure, or nothing matches. Use `palm.read_clip`, `learn_shape`, `width_from_known` as they are. Then stop; gate 3 is in `tasks/S15.md`. Then S12a, S12b, S13, S14, S16, S18.
1. **User: deploy**, `docs/deploy-runbook.md` steps 0 to 4 (free; nothing in it has been run yet). Add `AlertEmail` to `samconfig.toml` first. Step 2 begins with `scripts/fetch_strands_layer.py`, which must print `good: ... Linux x86_64`. Keep `Agent=rules`.
2. **User: P7** on the phone (`docs/p7-checklist.md`), and send the results.
3. **S17 (Opus, high) is paused at gate 1 until P7:** the geometry core is in `web/setup/ar/` (`measure.js` runs it all), tested on made-up katoris only. After the P7 results: gate 2, the WebXR page, using `readFrame`, `measure` and `CaptureGuide` as they are. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
4. Later, each on the user's "go" (money or Groq): runbook steps 5 to 10. 6b closes S11's answer flow; 9 turns the models on, the agent only when the user decides.
5. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`; show `Line.only_if` next to the add.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. `sam validate --lint`, `sam build`, deploy. First `scripts/fetch_strands_layer.py`. New: 4 Lambdas, the Strands layer, the finish state machine, 7 parameters (the model settings, `Agent`, `AgentModel`). The template was checked only by `test_part_state_machine.py`.
2. `/andaaz-se/groq-api-key` must use the default `aws/ssm` key. With a customer key the Lambdas also need `kms:Decrypt`.
3. **Model comparison:** `python scripts/record_model_answers.py --yes`, then `python tests/eval/model_compare.py` (offline). 12 Groq requests; her words of live run 1 go to Groq. Then set `ModelName`, and try `Labeller=rules_plus_model`.
4. Split test: about 12 minutes as one file, ख़त्म after the split (about $0.07). Expect 2 `PART#` items, both `checked`, then `status` `processing` and after it `review`, with `PHASE#`, `STEP#`, `QUESTION#` items and `drafts/<recipe>/draft.json`.
5. A 2-part recording, and a failing one (a non-audio file): retry, go on without it, Finish. `DELETE /recipes/{id}` must leave nothing in S3 or DynamoDB.
6. Site and phone checks from S09 (build with `scripts/build_web.py --api-url <ApiUrl>`, upload `dist/web`, set `SiteOrigin`): the list is in the reference.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Deferred features

Never deleted: each stays listed until it is built.

- **Visual design of the website** (user, 2026-12-19): deferred. The pages are unstyled on purpose; only the privacy notice, the status card and the flows must work. Never delete the notice.
- **Transfers in the rule labeller** (S07, D5): "tadka dal mein daal do" stays unplaced. `vessels.py` handles transfer labels; the model may not suggest them yet.
- **"Aise" picture and 2 s clip from her video** (S08): a task in `tasks/S13.md`. Until then a question.
- **Video and position pan signals** (S07): "unavailable" until S13.
- **Limits of `look_at_frame` and `compare_frames`** (S11): come with the tools, S13 and S15. Details in `tasks/S11.md`.
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored; the line stays a question.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S15 gate 1 | 2026-12-20 | Opus 5.5 | review | Palm geometry, contract for S14, made-up hands. No photos, no git, no AWS, no model calls |
| S11 | 2026-12-20 | Opus 5.5 | approved | Gate 1: prompts, tools, answers, Strands layer. Gate 2: guardrails, order, agent Lambda, answer route. No git, no AWS, no model calls |
| S17 gate 1 | 2026-12-19 | Opus 5.5 | review | AR geometry core and tests. P7 results not received. No phone, no git, no AWS |
| Earlier | 2026-12-16 to 19 | Opus, Sonnet | | Runbook, S10, live runs 1 and 2, S00 to S09: `docs/reference.md`, "Live checks, session log" |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos (checklist comes in S15 gate 3), P7 AR phone tests (`docs/p7-checklist.md`, **results not received**, S17 gate 2 waits for them), P8 real clips and demo recipe. P2 (Nova) is not needed while Groq is used.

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
| S11 | **Agent model is its own setting, `AgentModel`, default `openai/gpt-oss-120b`** (user, 2026-12-20). The labeller's placeholder is now `qwen/qwen3.8-27b`, so the two do not share a limit; if `model_compare.py` picks gpt-oss-120b for the labeller, they do again. The vision tools raise "not built yet" until S13 and S15. |
| S15 | **Order** (user, 2026-12-20): S15 now, then S12a, S12b, S13, S14, S16, S18; S17 gate 2 waits for P7. The katori is identified by palm ratio; she is asked, with context, only to confirm when it is not sure |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

## Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: all word tables in `backend/andaaz/rules/`, `vocabulary_cases.yaml`, `labeller_sentences.yaml` (30 unchecked), the labeller prompts and their examples (now also `place_lines.md`). "मात्रा" to be tried with real users.
- 15. **AR error width, provisional:** 5 percent each way on width (`TRACKING_ERROR`, the narrow end of the design), 5 percent on shape, plus the wall (up to 1.5 mm steel, 5 mm cup, an assumption). Consequence: high over low is about 2 to 3, at best 1.7, and the card needs 1.22, so **an AR size alone never shows grams**. The user to decide.
- 48. **Palm-ratio allowances, provisional** (top of `palm.py`, reasons in the reference, "S15 gate 1"): the user to approve, the P6 photos to test. A width from the palm has high over low of about 1.5, so a volume of about 3.5: **it never shows grams**. A hand tipped over 25 degrees is skipped as the design says, though the maths handles it on made-up hands: decide after P6.
- 45. **S17 core limits** (hidden walls refused, wide spoon ranges, a phone needs a worker): in the reference.
- 36. CLAUDE.md: two stale remarks about the agent's model (section 3 "model decided in S11", section 4 "Frame comparison and the agent"). For the S12b trim, with the user's agreement.
- 37. **Privacy:** with a model on, her spoken and typed words leave AWS Sydney for Groq, never audio or video. The notice says so (wording approved 2026-12-20; shown unless `off`), not deployed. S12b shows it on the review page too.
- 38. **Which Groq model is better is not known.** No recorded answers exist. `ModelName` defaults to `qwen/qwen3.8-27b` only as a placeholder. The answer key (`tests/eval/live_run1_key.json`) was written by Claude and needs the user's eye.

**Limits and risks**
- 2, 5, 12, 13, 18, 24: small, still open, only in the reference.
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands; the 15 percent katori threshold is a guess (P6, S15).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured; resuming needs the same phone and browser.
- 14, 15b, 19, 33. Rule labeller limits (107 of 156 lines of live run 1 unplaced): in the reference.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/` is deleted after 7 days: S13 must cut clips into `clips/` before that.
- 31. Transcribe turns some fractions into whole numbers. A wrong number that looks normal is still unseen.
- 35. S10 step 1 fixes not run live. A run with a failed piece ends green: look at the `PART#` item.
- 39. **Several dishes in one recording** share one cooker, so one pan and one phase: order and amounts are right, the split is not. In the reference.
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules.** Limits in the reference.
- 44. **The frame-comparison model must be decided with the user before S13** (agent part closed 2026-12-20, see the decision log). Groq has not been checked for a vision model. Nothing in S13 may assume Nova.
- 42. **The Hindi of the finish screens is mine, not approved (review skipped by the user for now):** the approved wording was not in the repository (`web/js/strings.js`, "After Finish"; `modelNotice` is approved). The user to read it. `watchAudioCheck` in `web/js/watch.js` is no longer used by the page (kept with its tests).
- 46. **S11:** how well the real model chooses is not known; Strands has not run on Lambda. Rest in the reference.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 47 (notice names typed words), 34 (Finish not sent; S10 step 2 now moves the status).

## Test results

- **S11 gate 2, 2026-12-20:** the pytest command below: **2580 passed, 6 xfailed**. `ruff`: clean. Strands layer check: 41 packages, Linux x86_64, no problems. `node --test`: 117 of 117. `sam validate` not run (the user's step).
- **S15 gate 1, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2660 passed, 6 xfailed** (80 new). `ruff`: clean. `python tests/eval/palm_synthetic_run.py 400` (made-up hands only): 3600 cases, 980 sized, 2620 refused, **0 ranges missed**.

## Pending work

S05 Hindi review, S06 remainder (model eval, real P8 clip, CLAUDE.md trim in S12b), S09 checks, S10 and S11 live runs, S15 gates 2 and 3, S17, S12a, S12b, S13, S14, S16, S18 (`tasks/`), prerequisites (`TASK.md`).
