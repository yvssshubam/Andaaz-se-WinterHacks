# TASK.md: Andaaz Se build roadmap

Sessions run strictly in the order of the table below (changed on 2026-12-19 and twice on 2026-12-20, see "Build order") unless "Depends on" allows otherwise. Each session is sized to fit in one Claude Pro 5-hour window.

**This file is only the index.** Each session's full plan (objective, tasks, outputs, done criteria) is in `tasks/S<nn>.md`. At the start of a session, read this table, then open only the file for the first session that is not done. Tick its tasks in that file; update its status here.

**Session status values** (the Status column):
- `todo`: not started.
- `partial`: started but not finished. The Notes column says how many tasks are done and what is left, in a few words.
- `done`: every task in the session file is `[x]` or `[-]`, and its "Done when" criteria were checked with evidence.

**Task markers** (inside each `tasks/S<nn>.md`):
- `[ ]` not started
- `[~]` partly done. Add an indented line under it: `Left: <what remains>`
- `[x]` done **and** verified by a test or a real run
- `[-]` deferred. Add an indented line: `Deferred: <reason>`, and list it under "Deferred features" in `PROJECT_CONTEXT.md`. Deferred is never deleted.

Each session file ends with a "Progress notes" block that the session fills in before stopping.
**Effort:** set it with `/effort <level>` at the start of the session.
**Design references:** "M:" is `docs/design/measuring-design.md`, "A:" is `docs/design/architecture.md`. The section names are headings. Find them with grep and read only that range.

## Status table

| # | Session | Model | Effort | Status | Notes |
| --- | --- | --- | --- | --- | --- |
| S00 | Planning files and repo | Opus | high | done | Planning files, settings and hooks |
| S01 | Scaffold, SAM foundation, core API | Sonnet | medium | partial | Code, tests, template built and validated. The Bedrock check is no longer needed (Groq replaces Bedrock). P3 and P4 done; deploy and the Sydney pre-flight left |
| S02 | Data contracts and Hindi number parser | Opus | high | done | Also built the segmenter logic that S04 wires up |
| S03 | Checker core and planted-error suite | Opus | high | done | Vessel, time tag, texture, sensitive and picture rules wait for S07, S08, S13 |
| S04 | Part pipeline: audio, Transcribe, segmenter | Sonnet | medium | done | Deployed and run live (33 s). Stub labeller and checker included. Presigned-link bug from S01 fixed. Not committed (user's instruction) |
| S05 | Labeller, join and second-opinion prompts, eval set | Opus | medium | partial | Rule-based labeller wired in (`LABELLER` setting), 3 prompts, eval 26/30 right, 0 invented. Only the user's Hindi review left. Not committed (no git) |
| S06 | Labeller and checker live in the pipeline, first end-to-end run | Sonnet | medium | partial | Rules labeller, `LINE#` writer, deploy and live run done (34 s, 27 lines). Bedrock labeller, eval, web page, CLAUDE.md trim left |
| S07 | Pans, done moments and out-of-order logic | Opus | high | done | Timeline, pans, done moments, second opinion interface, checker rules; 911 tests, planted 109/109. Not committed (no git) |
| S08 | Rule-table features and the grams engine | Sonnet | medium | done | Sensitive amounts, dish context, misheard rules, weight and fill tables, grams, sizes, servings, texture; size statements, vessel links; card display rule, fill habit; 1498 tests, planted 132/132. Built on Opus. Deployed and live 2026-12-19 (pulao: 54 s, 27 lines, 2 questions, same as local). Grams and card not called live until S10. Open issues 20 to 23 fixed locally 2026-12-19, not deployed |
| S09 | Recording in parts and uploads | Sonnet | medium | partial | Built and deployed; live runs 1 and 2 passed 2026-12-19. Left: the 12 minute split run and the phone checks (P5) |
| S10 | Finish pipeline, join pass, phases and steps | Sonnet | medium | partial | Built on Opus 5.5. Steps 1 to 5 of 6 done locally (finish trigger, join, phases and steps, build and save; Groq behind settings, off by default). Not deployed. Step 6 done locally: the page calls the real API with the two new fields (`model`, `no_speech`, `model_setting`), but has never run against the deployed stack (tested against a fake server only). Left: deploy, a live run to `review`, the model comparison (you run it). Next: `docs/deploy-runbook.md`, then P7, then S17 |
| S11 | The agent: prompt, tools, guardrails, question flow | Opus | medium | partial | Both gates approved 2026-12-20. Built: prompt, tools, guardrails, agent Lambda, answer route; off by default (`Agent=rules`). Left, all live: agent Lambda on AWS (runbook 2), one answer (6b), the real model (9, when the user turns it on) |
| S15 | Palm-ratio maths and kitchen-set matching | Opus | high | partial | **Waits for your P6 photos: skip this row.** Gate 1 of 3 (maths on made-up hands) approved 2026-12-20. Gate 2 (matching and the agent tool) and gate 3 (`docs/p6-checklist.md` and the photo harness) approved the same day. All on synthetic data. Left: your P6 photos (send `report.txt`), then the allowances and tipped hands |
| S17 | AR utensil capture (WebXR and OpenCV.js) | Opus | high | partial | **Paused until P7: skip this row.** Then gate 2. Gate 1 of 3: geometry core built, tested on made-up katoris only, waiting for review. Live capture not started; needs the P7 results. Sends nothing to the API until S12a |
| S12a | Utensil setup, kitchen set, dictionary (storage and API) | Sonnet | medium | partial | Gates 1 and 2 approved 2026-12-20: cook-token API, utensils, AR result route, weighing, pictures, dictionary, setup page, real gate. Left: a phone run, the AR button (needs S17 gate 2 `ar/capture.js`). Its Hindi strings are replaced by S12c |
| S12c | English website: strings, questions, notice | Sonnet | medium | done | 2026-12-20. CLAUDE.md sections 2 and 8 edited; `strings.js`, `question_words.py`, `Button` and `Question` now one `text`; 2816 Python and 135 web tests pass. Plan: `tasks/S12c.md` |
| S12d | English recipe: tables, translation checker, Groq step sentences | Opus then Sonnet | high then medium | partial | Built 2026-12-20: 3065 Python tests, 100 of 100 planted errors; run 2 passed 28 of 30. Left: the third run (the user, later), then decide on `Translator`. It stays `rules` |
| S12b | Review screen, question card, publish, CLAUDE.md trim | Sonnet | medium | partial | Backend done 2026-12-20 (list, answer, skip, name box, publish; 3083 tests). Left: the screens, the Publish button, the CLAUDE.md trim |
| S13 | Frames, clips, phase loops, frame picking | Sonnet | medium | partial | Built 2026-12-20: clips and loops Lambdas, picture tools, picking, aise, evidence ladder, `Vision` setting (off). 3144 tests pass. Left: a real clip run, the 5-cue score, deploy; open issue 54 |
| S16 | Recipe card, learner view, cook mode, publish | Sonnet | medium | partial | Backend built 2026-12-20: published card data, scaling, card checker, amount clips. Left: the screens, a live publish |
| S14 | MediaPipe container and raw hand and rim measurement | Sonnet | medium | partial | Built 2026-12-20 (on Opus): palm container (MediaPipe 0.10.21, checked in Linux), rim finder, Palm step before Build, `Held` on META, `measure_frame`. 3203 tests pass. Left: your P6 photos (2 tests wait for them), deploy, a live run |
| SUI | Design system, recipe card, home page | Sonnet | medium | done | 2026-12-20 (on Opus). Tokens, `web/recipe/` with cook mode (video and voice-note recipes), home page with the S09 upload flow, `check_ui.py`, screenshots. Run outside the order; S09 and S16 wire data only |
| S18 | Full test plan, budget audit, demo and write-up | Sonnet | medium | partial | 2026-12-20: test results, static audit (budget credit bug fixed), demo script and write-up. Left: live tests, console spend check, demo run (needs deploy and the S12b screens), CLAUDE.md trim (your yes) |

**Build order** (user, 2026-12-20, third change, approved): S10, S11, S15, S12a, **S12c**, **S12d**, S12b, S13, **S16**, S14, S18. S16 goes before S14 because it depends on S13 and S15 only; it cannot go before S13 (its loops, pictures and clips come from S13). Before that it was: S10, S11, S15, S12a, S12b, S13, S14, S16, S18. The table is in this order. S17 gate 2 is paused and runs once the P7 results are in.
- S15 runs before S14: it needs neither frames nor the container, because gate 1 writes down what S14 must hand over (`docs/palm-input.md`) and tests the maths on made-up hands. Its real test is your P6 photos (gate 3), through a local harness. S14 still builds the container.
- S11 ran first because P7 could not be done yet, and is built. The deploy (runbook steps 0 to 4) and P7 are still the user's. The points below are the reasons for the 2026-12-19 order, and still hold apart from the places of S11, S15 and S17 in it.
- AR utensil measurement moves up because it needs only the page and API skeleton from S09 and S10 and the size logic from S08. It does not need the agent (S11), frames (S13) or the hand (S14, S15).
- S12 is split. S12a (utensil setup, kitchen set, `UTENSIL#` and `DICT#`) comes right after S17 and takes its result. S12b (review screen, question card, publish, `CLAUDE.md` trim) needs the agent, so it follows S11.
- S17 follows P7 (your phone tests, `docs/p7-checklist.md`). AR is never dropped: if P7 fails, S17 still builds and tests the geometry core on synthetic ellipses, records the failure and the phone model, and stops to ask you about the live part. The S12a work goes ahead either way.
- Nothing was removed or stubbed by the move. S17 tasks that need an API route stay open (`[~]`, with `Left:`) until S12a.

**Why this split:**
- **Opus** (7 sessions) goes where a mistake produces a believable wrong recipe instead of a crash: the data contracts, the number parser, the checker, the prompts, the state logic for pans and time, the agent's guardrails, palm-ratio geometry, and AR geometry. Opus also writes the tests for those parts, so the Sonnet sessions that build around them are verified by those tests.
- **Sonnet** (11 sessions) does the wiring, AWS setup, UI and the rule tables that the design docs already spell out exactly.

**Mapping to the agreed build order (A: "Build order and fallbacks"):**
- Day 1 = S01 to S06
- Day 2 = S07 to S11 (original plan)
- Day 3 = S12 to S17 (original plan)
- Day 4 = S18

That day mapping is the original plan and is out of date. See "Build order" below.

On a Pro plan this may take longer than 4 calendar days. Keep the order and let the dates slip.

## User prerequisites (done by you, outside Claude Code)

These come from A: "Build order and fallbacks" and the M: "Test plan" phone tests. Record each result in `PROJECT_CONTEXT.md`.

- [ ] P1. AWS account ready, AWS CLI and SAM CLI installed, region `ap-southeast-2` (Sydney). `python3` and `pytest` installed locally (the project hooks use them). *(Needed before S01 deploys.)*
- [ ] P2. **Do now.** Nova Micro and Nova Lite answer an in-Region call in Sydney (`amazon.nova-micro-v1:0`, `amazon.nova-lite-v1:0`; no cross-Region profiles). Note the Sydney prices for Transcribe batch and both models. *(Before S01 deploys.)*
- [ ] P3. **Do now.** Run `aws lambda get-account-settings --region ap-southeast-2` and note the concurrency limit. Ask for an increase if it is low. *(Before S01 deploys.)*
- [ ] P4. **Do now.** One `hi-IN` Transcribe batch job by hand in Sydney on a 1 to 2 minute clip. *(Before S01 deploys.)*
- [ ] P5. Phone test: a 10-minute recording in Chrome with the screen kept on. *(Before S09.)*
- [ ] P6. Phone tests for palm-ratio photos: 3 katoris, the usual grip. *(`docs/p6-checklist.md`: 55 photos, then mark and score them on the laptop. Send `local/p6/report.txt`.)*
- [ ] P7. AR phone tests (step by step: `docs/p7-checklist.md`; S17 gate 2 is paused until P7 is done):
  - **Results not received yet** (2026-12-19: every field of the S17 message was blank). Needed before S17 gate 2.
  - Google Play Services for AR installs.
  - The WebXR hit-test sample stays steady at 20 to 30 cm.
  - The ruler test is within about 5 mm on a tumbler.
  - The tilt band is easy to hold.
  - A phone without ARCore gets no install prompt.

  *(Before S17. This gates S17.)*
- [ ] P8. Record 2 to 3 short real recipe clips (one with video, one with "sunehra hone tak"), plus the planned demo recipe. *(Clips before S06, demo by S18.)*
