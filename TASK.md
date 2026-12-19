# TASK.md: Andaaz Se build roadmap

Sessions run strictly in order unless "Depends on" allows otherwise. Each session is sized to fit in one Claude Pro 5-hour window.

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
| S01 | Scaffold, SAM foundation, core API | Sonnet | medium | partial | Code, tests, template built and validated. Pre-flight and deploy left |
| S02 | Data contracts and Hindi number parser | Opus | high | done | Also built the segmenter logic that S04 wires up |
| S03 | Checker core and planted-error suite | Opus | high | done | Vessel, time tag, texture, sensitive and picture rules wait for S07, S08, S13 |
| S04 | Part pipeline: audio, Transcribe, segmenter | Sonnet | medium | done | Deployed and run live (33 s). Stub labeller and checker included. Presigned-link bug from S01 fixed. Not committed (user's instruction) |
| S05 | Labeller, join and second-opinion prompts, eval set | Opus | medium | partial | Rule-based labeller wired in (`LABELLER` setting), 3 prompts, eval 26/30 right, 0 invented. Only the user's Hindi review left. Not committed (no git) |
| S06 | Labeller and checker live in the pipeline, first end-to-end run | Sonnet | medium | partial | Rules labeller, `LINE#` writer, deploy and live run done (34 s, 27 lines). Bedrock labeller, eval, web page, CLAUDE.md trim left |
| S07 | Pans, done moments and out-of-order logic | Opus | high | done | Timeline, pans, done moments, second opinion interface, checker rules; 911 tests, planted 109/109. Not committed (no git) |
| S08 | Rule-table features and the grams engine | Sonnet | medium | done | Sensitive amounts, dish context, misheard rules, weight and fill tables, grams, sizes, servings, texture; size statements, vessel links; card display rule, fill habit; 1498 tests, planted 132/132. Built on Opus. Deployed and live 2026-12-19 (pulao: 54 s, 27 lines, 2 questions, same as local). Grams and card not called live until S10. Open issues 20 to 23 fixed locally 2026-12-19, not deployed |
| S09 | Recording in parts and uploads | Sonnet | medium | partial | Built and deployed; live runs 1 and 2 passed 2026-12-19. Left: the 12 minute split run and the phone checks (P5) |
| S10 | Finish pipeline, join pass, phases and steps | Sonnet | medium | partial | Built on Opus 5.5. Step 1 of 6 (S09 fixes A to E) done locally, waiting for the user's deploy and split test. Steps 2 to 6 left |
| S11 | The agent: prompt, tools, guardrails, question flow | Opus | medium | todo | |
| S12 | Review screen, utensil setup, kitchen set, dictionary | Sonnet | medium | todo | |
| S13 | Frames, clips, phase loops, frame picking | Sonnet | medium | todo | |
| S14 | MediaPipe container and raw hand and rim measurement | Sonnet | medium | todo | |
| S15 | Palm-ratio maths and kitchen-set matching | Opus | high | todo | |
| S16 | Recipe card, learner view, cook mode, publish | Sonnet | medium | todo | |
| S17 | AR utensil capture (WebXR and OpenCV.js) | Opus | high | todo | |
| S18 | Full test plan, budget audit, demo and write-up | Sonnet | medium | todo | |

**Why this split:**
- **Opus** (7 sessions) goes where a mistake produces a believable wrong recipe instead of a crash: the data contracts, the number parser, the checker, the prompts, the state logic for pans and time, the agent's guardrails, palm-ratio geometry, and AR geometry. Opus also writes the tests for those parts, so the Sonnet sessions that build around them are verified by those tests.
- **Sonnet** (11 sessions) does the wiring, AWS setup, UI and the rule tables that the design docs already spell out exactly.

**Mapping to the agreed build order (A: "Build order and fallbacks"):**
- Day 1 = S01 to S06
- Day 2 = S07 to S12
- Day 3 = S13 to S17, with AR last
- Day 4 = S18

On a Pro plan this may take longer than 4 calendar days. Keep the order and let the dates slip.

## User prerequisites (done by you, outside Claude Code)

These come from A: "Build order and fallbacks" and the M: "Test plan" phone tests. Record each result in `PROJECT_CONTEXT.md`.

- [ ] P1. AWS account ready, AWS CLI and SAM CLI installed, region `ap-southeast-2` (Sydney). `python3` and `pytest` installed locally (the project hooks use them). *(Needed before S01 deploys.)*
- [ ] P2. **Do now.** Nova Micro and Nova Lite answer an in-Region call in Sydney (`amazon.nova-micro-v1:0`, `amazon.nova-lite-v1:0`; no cross-Region profiles). Note the Sydney prices for Transcribe batch and both models. *(Before S01 deploys.)*
- [ ] P3. **Do now.** Run `aws lambda get-account-settings --region ap-southeast-2` and note the concurrency limit. Ask for an increase if it is low. *(Before S01 deploys.)*
- [ ] P4. **Do now.** One `hi-IN` Transcribe batch job by hand in Sydney on a 1 to 2 minute clip. *(Before S01 deploys.)*
- [ ] P5. Phone test: a 10-minute recording in Chrome with the screen kept on. *(Before S09.)*
- [ ] P6. Phone tests for palm-ratio photos: 3 katoris, the usual grip. *(Before S15.)*
- [ ] P7. AR phone tests:
  - Google Play Services for AR installs.
  - The WebXR hit-test sample stays steady at 20 to 30 cm.
  - The ruler test is within about 5 mm on a tumbler.
  - The tilt band is easy to hold.
  - A phone without ARCore gets no install prompt.

  *(Before S17. This gates S17.)*
- [ ] P8. Record 2 to 3 short real recipe clips (one with video, one with "sunehra hone tak"), plus the planned demo recipe. *(Clips before S06, demo by S18.)*
