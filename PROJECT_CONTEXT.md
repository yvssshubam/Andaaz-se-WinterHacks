# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details, file lists and older results are in `docs/reference.md`.

**Last updated:** end of S12c, 2026-12-20: the site and every question and button are English (`docs/english-plan.md`); CLAUDE.md sections 2 and 8 edited. S12a is still partial (a phone run and the AR button remain). The English recipe (tables, translation) is S12d.
**Current phase:** S10 and S11 built locally, not deployed (page tested against a fake server only). S09 is live (runs 1 and 2 passed). The model provider is Groq, off by default.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (deploy), S05 (user's Hindi review), S06 (eval with a model, plain page, CLAUDE.md trim), S09 (split test, P5 phone checks), S10 (built locally, nothing deployed), S11 (live runs), S17 (gate 1 of 3, paused until P7), S15 (gates 1 to 3 built, waits for P6), S12a (built; phone run and AR button left) | **S12d (Opus high, then Sonnet)**, then S12b. User: P6, deploy, P7 |

## Exact next step

0. **Next: S12d** (`tasks/S12d.md`, gate 1 Opus high, gate 2 Sonnet), then S12b, S13, **S16**, S14, S18. **User: P6** (`docs/p6-checklist.md`), send `local/p6/report.txt`; a short Opus session then closes S15.
1. **User: deploy**, `docs/deploy-runbook.md` steps 0 to 4 (free; nothing in it has been run yet). Add `AlertEmail` to `samconfig.toml` first. Step 2 begins with `scripts/fetch_strands_layer.py`, which must print `good: ... Linux x86_64`. Keep `Agent=rules`.
2. **User: P7** on the phone (`docs/p7-checklist.md`), and send the results.
3. **S17 (Opus, high) is paused at gate 1 until P7.** Then gate 2, the WebXR page, on the geometry core in `web/setup/ar/`. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
4. Later, each on the user's "go" (money or Groq): runbook steps 5 to 10. 6b closes S11's answer flow; 9 turns the models on, the agent only when the user decides.
5. **S16:** which functions the card must go through: in the reference.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. `sam validate --lint`, `sam build`, deploy. First `scripts/fetch_strands_layer.py`. New: 4 Lambdas, the Strands layer, the finish state machine, 7 parameters (the model settings, `Agent`, `AgentModel`). The template was checked only by `test_part_state_machine.py`.
2. `/andaaz-se/groq-api-key` must use the default `aws/ssm` key. With a customer key the Lambdas also need `kms:Decrypt`.
3. **Model comparison:** `python scripts/record_model_answers.py --yes`, then `python tests/eval/model_compare.py` (offline). 12 Groq requests; her words of live run 1 go to Groq. Then set `ModelName`, and try `Labeller=rules_plus_model`.
4. Split test: about 12 minutes as one file (about $0.07). What to expect: in the reference.
5. A 2-part recording, a failing one, and `DELETE`: in the reference.
6. Site and phone checks from S09 (build with `scripts/build_web.py --api-url <ApiUrl>`, upload `dist/web`, set `SiteOrigin`): the list is in the reference.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Deferred features

Never deleted: each stays listed until it is built.

- **Visual design of the website** (user, 2026-12-19): deferred. The pages are unstyled on purpose; only the privacy notice, the status card and the flows must work. Never delete the notice.
- **Transfers in the rule labeller** (S07, D5): "tadka dal mein daal do" stays unplaced. `vessels.py` handles transfer labels; the model may not suggest them yet.
- **"Aise" picture and 2 s clip from her video** (S08): a task in `tasks/S13.md`. Until then a question.
- **Video and position pan signals** (S07): "unavailable" until S13.
- **Limits of `look_at_frame` and `compare_frames`** (S11): come with the tools, S13. Details in `tasks/S11.md`.
- **Narrow her palm ratio over time** (user, 2026-12-20): combine sightings of a katori from more of her videos, so identification improves.
- **English recipe text** (user, 2026-12-20): the site and questions are English (S12c, done). The recipe in English (ingredient tables, `{thing}` as "hing (हींग)", translation step) is S12d.
- **Recover her cook token** (user, 2026-12-20): losing it (cleared browser storage, a new phone) loses her kitchen set, because only the hash is kept and a second claim is refused. A way back is not built.
- **Guess the utensil type from her photo** (S12a): the setup page pre-selects "katori" as a plain first pick, with no look at the picture. A real guess needs a vision model (decided with the user before S13).
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored; the line stays a question.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S12c | 2026-12-20 | Sonnet 5.5 | done | CLAUDE.md sections 2 and 8; `strings.js` English; `question_words.py` one `text`; `Button`, `Question`, `Issue` lose the Hindi and Hinglish pair; old saved questions readable; Devanagari tests. No AWS, no Groq |
| S12a gates 1 and 2 | 2026-12-20 | Sonnet 5.5 | approved, partial | Cook-token API (`kitchen_api.py`), utensils, AR result route, weighing of any measure, pictures, dictionary; setup page `web/setup/`, real gate. Then the English plan (no code). No AWS, no Groq, no phone |
| S15 gates 1 to 3 | 2026-12-20 | Opus 5.5 | approved, partial | Palm geometry; matching and the agent tool; P6 checklist and harness. No photos, no AWS, no model calls |
| Earlier | 2026-12-16 to 20 | Opus, Sonnet | | S11 and S17 gate 1 (approved), S15 test results, runbook, S10, live runs 1 and 2, S00 to S09: `docs/reference.md`, "Live checks, session log" and "Moved from PROJECT_CONTEXT, S12a" |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos (`docs/p6-checklist.md`), P7 AR phone tests (`docs/p7-checklist.md`, **results not received**, S17 gate 2 waits for them), P8 real clips and demo recipe. P2 (Nova) is not needed while Groq is used.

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
| S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest. At most 6; 20 tool calls a run, 6 agent requests a recipe. In the reference |
| S11 | **Agent model is its own setting, `AgentModel`, default `openai/gpt-oss-120b`** (user, 2026-12-20). The labeller's placeholder is now `qwen/qwen3.8-27b`, so the two do not share a limit; if `model_compare.py` picks gpt-oss-120b for the labeller, they do again. The vision tools raise "not built yet" until S13 and S14. |
| S12a | **Cook token** (user, 2026-12-20): her kitchen and dictionary routes need a token of her own, handed out once at `POST /cooks/{id}/claim`, only its hash kept; the cook id alone gives a count. Any measure (katori, spoon, glass, cup, ladle) may be weighed, level only. A kind changes only while it has no size. An AR range under a 1.2 spread is refused |
| Language | **English site and recipe** (user, 2026-12-20): only the recording is Hindi or Hinglish. Decisions A to F in `docs/english-plan.md` section 5: Translator on by default once S12d is tested; strict closed word set, pass rate reported before widening; unknown ingredient = her word plus a text box, the model may only point; title in her words plus an optional English one; privacy notice sentence fixed; **order S12c, S12d, S12b, S13, S16, S14, S18** (S16 needs S13, not S14). Recognition tables stay Hindi |
| S15 | **Palm decisions** (shape from flattest frames, provisional allowances, a sure match links but never gives grams, MediaPipe 0.10.21): all still apply, in the reference, "Moved from PROJECT_CONTEXT, S12a" |
| S15 | **Order** (user, 2026-12-20): S15 now, then S12a, S12b, S13, S14, S16, S18; S17 gate 2 waits for P7. The katori is identified by palm ratio; she is asked, with context, only to confirm when it is not sure |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

## Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check, now only for what recognises her speech: the word tables in `backend/andaaz/rules/`, `vocabulary_cases.yaml`, `labeller_sentences.yaml` (30 unchecked), the labeller prompts and their examples (now also `place_lines.md`). "मात्रा" to be tried with real users.
- 15. **AR error width, provisional:** 5 percent each way on width (`TRACKING_ERROR`, the narrow end of the design), 5 percent on shape, plus the wall (up to 1.5 mm steel, 5 mm cup, an assumption). Consequence: high over low is about 2 to 3, at best 1.7, and the card needs 1.22, so **an AR size alone never shows grams**. The user to decide.
- 48. **Palm ratio:** a width from the palm has high over low of about 1.5, so a volume of about 3.5: **it never shows grams**. P6 tests the allowances.
- 49. **A katori she never set up, about as wide as one she did, is taken for that one** (64 to 68 percent of made-up cases within 5 percent of its width). The ratio cannot see it, so such a link gives no grams. Looks (S13) may help.
- 50. **MediaPipe 0.10.21 in the Lambda container** (S14) is not tried: it needs Python 3.12 or older and numpy below 2.
- 45. **S17 core limits** (hidden walls refused, wide spoon ranges, a phone needs a worker): in the reference.
- 36. CLAUDE.md: two stale remarks about the agent's model (section 3 "model decided in S11", section 4 "Frame comparison and the agent"). For the S12b trim, with the user's agreement.
- 37. **Privacy:** with a model on, her spoken and typed words leave AWS Sydney for Groq, never audio or video. The notice says so (wording approved 2026-12-20; shown unless `off`), not deployed. S12b shows it on the review page too.
- 38. **Which Groq model is better is not known.** No recorded answers exist. `ModelName` defaults to `qwen/qwen3.8-27b` only as a placeholder. The answer key (`tests/eval/live_run1_key.json`) was written by Claude and needs the user's eye.

**Limits and risks**
- 2, 5, 12, 13, 18, 24: small, still open, only in the reference.
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands. The 15 percent katori threshold is gone: each reading has its own range (S15).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured.
- 14, 15b, 19, 33. Rule labeller limits (107 of 156 lines of live run 1 unplaced): in the reference.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/` is deleted after 7 days: S13 must cut clips into `clips/` before that.
- 31. Transcribe turns some fractions into whole numbers: a wrong but normal number is still unseen.
- 35. S10 step 1 fixes not run live.
- 39. **Several dishes in one recording** share one cooker, so one pan and one phase: order and amounts are right, the split is not. In the reference.
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules.** Limits in the reference.
- 44. **The frame-comparison model must be decided with the user before S13** (agent part closed 2026-12-20, see the decision log). Groq has not been checked for a vision model. Nothing in S13 may assume Nova.
- 51. The English of `questionPeople` ("How many people is it for?") was not in the approved table; the user to read it.
- 46. **S11:** how well the real model chooses is not known; Strands has not run on Lambda. Rest in the reference.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 42 (English wording approved, built by S12c), 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 47 (notice names typed words), 34 (Finish not sent; S10 step 2 now moves the status).

## Test results

- **S12c, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2816 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **135 of 135**. `ruff`: clean.
- **S12a gate 2, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2807 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **133 of 133** (16 new in `setup.test.mjs`). `ruff`: clean. Gate 1 alone: 2797 passed (89 in `test_kitchen_api.py` after the weighing change).

## Pending work

S05 Hindi review, S06 remainder (model eval, real P8 clip, CLAUDE.md trim in S12b), S09 checks, S10 and S11 live runs, S15 after P6, S17, S12a, S12d, S12b, S13, S14, S16, S18 (`tasks/`), prerequisites (`TASK.md`).
