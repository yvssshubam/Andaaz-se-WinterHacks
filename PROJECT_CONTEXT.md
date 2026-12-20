# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details: `docs/reference.md`.

**Last updated:** S18 (partial), 2026-12-20: test plan results (`docs/test-results.md`), demo script (`docs/demo.md`), write-up (`docs/write-up.md`), proposed CLAUDE.md trim (`docs/claude-md-trim.diff`, not applied), budget alerts fixed to ignore credits. Local only.
**Current phase:** S09 is live (runs 1 and 2 passed). S10 to S14, S16 and SUI are built locally, not deployed. The model provider is Groq, off by default.

## Deploy of 2026-12-20 (read first; newer than the sections below)

- Stack `UPDATE_COMPLETE` with `Agent=model`, `Labeller=rules_plus_model`. Development build (DEV BUILD banner, kitchen skip) is on the site: **swap back `dist/web` after testing** (runbook 4c).
- Smoke test (API, `local/preflight.wav`, recipe 563fda34c8ae22ca76e9496d3867449d): upload, Finish, `review`; 0 questions, 1 tip. Agent ran on Lambda (status ok, 1 Groq request). Labeller `ok`, nothing unplaced, so it asked the model nothing.
- AR: **user-reported** earlier real-device test measured a katori's **width** correctly. Height, depth and volume are **not** validated. The new live capture (`web/setup/ar/capture.js`, `run.js`, `edges.js`; `scripts/fetch_opencv.py` before a build) has never run on a phone.
- Deploy with `--image-repository <palm ECR repo>`, not `--resolve-image-repos` (its helper stack failed with S3 Access Denied). One update rolled back with "security token invalid"; a fresh change set then worked.
- Tests: 3290 passed, 5 xfailed; node web tests pass.
- S12b review screen and Publish button built (`web/js/review.js`), uploaded; **live run passed** (publish refused with required questions open, published after answering; test data deleted). Left: her clips on questions, which-utensil and context cards, `Draft.utensils`, CLAUDE.md trim, phone checks. Live-run issues: duplicate ingredient lines from her recap, stray empty quotes beside amount-less ingredients, unknown-ingredient naming not exercised live. The earlier '0 questions' for the smoke test was a script misread. Recipe 563fda34... (first smoke test, in review) is still stored. Tests now 3291 passed, 5 xfailed; 154 node tests.

- 2026-12-20 late: user's live recording got mostly questions; both models returned nothing with the old `place_lines` prompt. New prompt and `ModelName=openai/gpt-oss-120b` deployed (3 of 9 lines placed on their saved segments, was 0). It now shares the agent's Groq limit. Long run-on segments are still asked. Also fixed by hand: a broken `UTENSIL#test1` record on cook `testcook0001` crashed the build step.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08, S12c, SUI | S18 (live tests, demo, spend record), S01 (deploy), S05 (user's Hindi review), S06 (model eval, CLAUDE.md trim), S09 (split test, P5), S10 and S11 (deploy, live runs), S15 (waits for P6), S17 (paused until P7), S12a (phone run, AR button), S12d (real model pass rate), S12b (screens, CLAUDE.md trim), S13 (real clip run, 5-cue score), S16 (issue 62, live publish, sharing link), S14 (P6 photos, live run) | **S12b screens (Sonnet, medium)**. User: deploy, P6, P7, review S12d |

## Exact next step

0. **Next: the S12b screens** (Sonnet, medium): review page, question card, Publish button (`tasks/S12.md`). Without them the demo cannot answer or publish (issue 64). S16 wires data only (issue 62). Other Left lists: `tasks/S13.md`, `tasks/S14.md`. Then finish S18 after the deploy. **User: P6** (`docs/p6-checklist.md`), send `local/p6/report.txt`; a short Opus session then closes S15.
1. **User: deploy**, `docs/deploy-runbook.md` steps 0 to 4 (free; none run yet). Add `AlertEmail` to `samconfig.toml` first. Step 2 begins with `scripts/fetch_strands_layer.py`, which must print `good: ... Linux x86_64`. Keep `Agent=rules` and `Translator=rules`.
2. **User: P7** on the phone (`docs/p7-checklist.md`), send the results.
3. **S17 (Opus, high) is paused at gate 1 until P7.** Then gate 2, the WebXR page, on `web/setup/ar/`. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
4. Later, each on the user's "go" (money or Groq): runbook steps 5 to 10. 6b closes S11's answer flow; 9 turns the models on, the agent only when the user decides.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. Deploy by `docs/deploy-runbook.md`. New since the last deploy: 4 Lambdas, the Strands layer, the finish state machine, the Translate function, 9 parameters, and the **palm container** (S14): Docker Desktop must run for `sam build`, and `sam deploy --resolve-image-repos` makes its ECR repository (about $0.06 a month).
2. `sam validate --lint` (S14): valid. Clips, Loops and Audio share `FfmpegLayer`.
3. `/andaaz-se/groq-api-key` must use the default `aws/ssm` key. With a customer key the Lambdas also need `kms:Decrypt`.
4. Model comparison, the split test, a 2-part recording, site and phone checks: lists in `docs/reference.md`. Deploy command and stack outputs: reference, "Deploy".

## Deferred features

Never deleted: each stays listed until it is built. Full wording: reference.

- **Visual design of the website** (user, 2026-12-19): done by SUI for the home page and the recipe card, and the cook's flow and setup now use the tokens. Left: the S12b screens. Never delete the privacy notice.
- **S16 sharing link** (user, 2026-12-20). The recipe page and cook mode were built by SUI.
- **S12b screens** (user, 2026-12-20): `web/review`, which-utensil and context cards, Publish button, saving `Draft.utensils`, CLAUDE.md trim. The API is built.
- **Viewer vessel matching** (S16, agent task 8): not built.
- **Transfers in the rule labeller** (S07): "tadka dal mein daal do" stays unplaced.
- **Pan video votes take effect only at the next rebuild** (S13).
- **Position pan signal** (S07): only ever pre-fills a tie.
- **Narrow her palm ratio over time** (user, 2026-12-20).
- **Recover her cook token** (user, 2026-12-20).
- **Guess the utensil type from her photo** (S12a): needs a vision model.
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored.

## Session log

| Session | Date | Result | Notes |
| --- | --- | --- | --- |
| S18 | 2026-12-20 | partial | Test plan recorded, static budget audit, credit fix in the budget, demo script and write-up; Sonnet |
| SUI | 2026-12-20 | done | Tokens, recipe card and cook mode, home page, `check_ui.py`, screenshots; 3 backend fixes (counts whole, publish grams crash, rounded gram rule); Opus |
| Earlier | 2026-12-16 to 20 | | S00 to S16, ad hoc P7 and informal-speech fixes, live runs 1 and 2: reference |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and at most 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1, P5, P6, P7 (**partial**: book two-tap passed, 5 readings, `camera-access`, tests 4 and 5 still to send: reference), P8.

## Decisions already fixed

Settled. Do not reopen them without the user.

- $200 credits, $20 monthly limit that pauses the project, working ceiling $10. Transcribe is the main cost (a 10 minute recipe about $0.07). Sydney only; recordings are stored in Australia.
- Finish race guard: one conditional update `recording` to `processing`. The join only adds links. Answers at review change data only. 60 minute cap.
- No size or range from a typical hand. Fill unknown: level to heaped, solids and powders only. Servings scale only from a stated base. "Thodi der" is never a misheard amount.
- AR keeps its half-day cap, and its fallback is photo setup plus her hand plus one answer. S17 follows P7 (build order: `TASK.md`), and AR is never dropped.

## Decision log

In full, with reasons: `docs/reference.md`, the "Decisions ..." sections and "Moved from PROJECT_CONTEXT in S16". All still apply. Read the row there before changing that area.

| Session | Decision in short |
| --- | --- |
| S00 | No subagents, Sonnet default, costly commands ask, Claude never pushes. This file stays under 15 KB |
| S06 | Line numbers are `part * 1000 + n`, never renumbered after the join |
| S08 | Every size and gram value is a range; grams only when high over low is at most 1.1/0.9; no width changes without the user. Corrections always block |
| S09 | A whole upload is cut into 5 to 10 minute pieces. The kitchen-set gate is a hard block |
| Issues 20 to 23 | Title and servings are her words only, never blocking. A replaced amount never reaches the card. No question type without approved wording |
| Wording | Never make her feel she made a mistake. "Nahi" always leads to the real amount. Issue numbers are never reused |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions. Conditions stay on the line |
| S10 | Retry a part at most 2 times, never left out silently. Steps show her sentences. An older run never overwrites a newer one |
| S10 | **Groq replaces Bedrock** (user): one client, off by default. Rules are never overruled; without a model the recipe goes on |
| Runbook | Deploy parameters live in `samconfig.toml` (gitignored, no secrets) |
| S11 | **Agent off by default**. Code chooses first; at most 6 questions, order safety, unclear main amounts, rest; 20 tool calls, 6 agent requests; the model never gets `publish` |
| S11 | `AgentModel` default `openai/gpt-oss-120b`; labeller's `qwen/qwen3.8-27b`. `measure_frame` raises "not built yet" until S14 |
| S13 | `Vision` and `VisionModel` are own settings, off by default. Code picks the sharpest usable frame inside her confirmed moment. A failed model is "No picture", never a failed recipe |
| S12a | **Cook token** for kitchen and dictionary routes, only its hash kept. Any measure weighed level only. AR range under a 1.2 spread refused |
| Language | **English site and recipe** (user): `docs/english-plan.md` section 5. No list widened before the pass rate is seen |
| S12d | The proof strikes out what is proved; unclear meanings stay in her words; her qualifiers and conditions kept; "again", "more", "also" only where said; "add" without a verb only for `verb_elided` adds; `TranslatorModel` is the agent's |
| S12b | **Publish is a job of the agent Lambda**: refuses on a failed check or an open blocking question; skipped ones publish as `unconfirmed` |
| S15 | A sure palm match links but never gives grams; she confirms only when unsure. MediaPipe 0.10.21 |
| Issue 54 | **Vision stays off** (user, 2026-12-20): frames never leave AWS while the notice says video is never sent. Turning `Vision` on needs the site notice and CLAUDE.md section 8 changed together |
| S14 | **Palm runs before Build** from the joined parts; only bowls (katori, katora, cup) are measured; frames cut again at full size from `raw/`; `Held` on META for that attempt only; a rim finder that refuses rather than guesses; `measure_frame` a code tool |
| SUI | **The page reads the published card** plus optional SUI fields (issue 62). "Watch" plays the kept `watch_clip`. Accents darkened for the 75% and AA rules. Only the recipe page reads its address (`id`). Home hosts the S09 flow, gate unchanged. Counts scale whole |
| S16 | **The published file is card data only** (it is public), checked by `checker/card.py`; a failed card check refuses publish. Scaling is worked out at publish. Her clip is cut for sensitive and unclear amounts |

## Open issues and questions for the user

Every number in full: `docs/reference.md`. Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: word tables in `backend/andaaz/rules/`, vocabulary and labeller sentences, prompt examples.
- 15. AR error width is provisional: an AR size alone has high over low of 1.7 to 3, so it never shows grams.
- 36. CLAUDE.md has two stale remarks about the agent's model (sections 3 and 4): for the S12b trim, with the user's agreement.
- 37. With a model on, her words leave AWS Sydney for Groq, never audio or video. The notice says so, not deployed.
- 38. Which Groq model is better is not known. The answer key (`tests/eval/live_run1_key.json`) needs the user's eye.
- 48. Palm ratio: a width from the palm never shows grams. P6 tests the allowances.
- 49. A katori she never set up, about as wide as one she did, is taken for that one, so such a link gives no grams.

- 64. **No review screen or Publish button** (S12b): the demo's answer and publish steps cannot be done from the site.
- 65. `scripts/run_labeller_eval.py --labeller bedrock` still has a Bedrock path, against CLAUDE.md. Remove it, with `bedrock` choices in `labeller.py` and `second_opinion.py`, when the user agrees.
- 66. The budget only alerts. Check that the $20 pause is set up in the account; nothing in `template.yaml` pauses anything.
- CLAUDE.md trim proposed in S18 (`docs/claude-md-trim.diff`, covers issue 36): needs the user's yes.

**Limits and risks**
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands.
- 7. Digit words get almost no time in Transcribe: clips must start before the gap.
- 9. The checker cannot catch a plausible but wrong label.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried; minutes are the browser's claim until measured.
- 14, 15b, 19, 33. Rule labeller limits (107 of 156 lines of live run 1 unplaced).
- 17. An assumed pan may hold the wrong item until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/`, `frames/` and `stages/` expire after 7 days; kept clips and pictures stay.
- 31. Transcribe turns some fractions into whole numbers: a wrong but normal number is unseen.
- 35. S10 step 1 fixes not run live. 39. Several dishes in one recording share one pan and phase.
- 40. Groq's daily limit (100 requests per model): about 16 parts of 6 minutes a day, then rules only.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked.
- 43. `rules_only` means every model step asked fell back to rules.
- 45. S17 core limits. 46. How well the real agent model chooses is not known; Strands not run on Lambda.
- 51. The English of `questionPeople` was not in the approved table; the user to read it.
- 52. **Translator stays `rules`.** Run 2: 28 of 30. The user runs the third (`python scripts/record_translations.py --yes`), reads, decides.
- 53. The checker cannot see a true sentence in the wrong order, a verb on the wrong ingredient, bad grammar, or a left out pan or "more".
- 55. 5-cue score and a real portrait and HEVC clip run not done (no ffmpeg here).
- 56. `sam validate --lint` says `AWS::Transcribe::Vocabulary` is not a type in ap-southeast-2. The vocabulary was deployed and checked live in S04, so it looks like the linter's list is wrong; the next change set will confirm.
- 60. Fixed, to confirm on the next change set: `Runtime` set per zip function (reference).
- 61. **Informal speech:** rules place 4 of 13 garlic bread lines; the rest wait for `Labeller=rules_plus_model`. NATIVE CHECK NEEDED on the (G) entries in `rules/labeller_words.py`.
- 57. Published step sentences keep her 1x amounts: at another scale the recipe screen must say so (`amounts_in_text`).
- 58. An audio-only recipe has no clips of hers: sensitive and unclear amounts show her words only.
- 59. **Palm limits are provisional** (S14): tested on drawn hands only; P6 decides. Full text: reference.

- 62. **The published card lacks the SUI fields** (`media`, `recorded_seconds`, step `title`, cue `glossary`, `amount.unit_kind`, phase `pan_english`): S16 adds them; the page falls back without them. The glossary needs a fixed table and approved wording.

**Closed:** 20 to 23, 25, 26, 32, 34, 42, 44, 47, 50, 54, 63 (reference).

## Test results

- **S18, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: 3287 passed, 5 xfailed. `ruff`: clean. Rules eval 27 right, 0 wrong, 0 invented. Made-up palm cases: 0 wrong picks, 0 of 2250 ranges missed. `sam validate --lint`: only issue 56. `tests/palm` not run (no OpenCV in `.venv`).

- **SUI, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: 3285 passed, 5 xfailed (includes 150 node tests in `tests/web/`, `check_ui.py` clean, 17 contrast pairs in both themes). `ruff`: clean. Screenshots at 390 px, light and dark, looked at. No AWS, Groq, deploy or S3.
- Before SUI (after S14): 3220 passed; `tests/palm` 20 passed, 2 skipped (P6 photos); `sam build PalmFunction` built. Full: reference.
- Command: `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`.

## Pending work

See the Status table and `tasks/`; prerequisites in `TASK.md`.
