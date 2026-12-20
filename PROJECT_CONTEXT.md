# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". Details: `docs/reference.md`.

**Last updated:** end of S13 (partial), 2026-12-20: clips and loops Lambdas, picture tools, picking, "aise", evidence ladder, all tested locally, none run on a real video. Before: S12b backend, S12d (`Translator=rules`, issue 52).
**Current phase:** S10 and S11 built locally, not deployed (page tested against a fake server only). S09 is live (runs 1 and 2 passed). The model provider is Groq, off by default.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04, S07, S08 | S01 (deploy), S05 (user's Hindi review), S06 (eval with a model, plain page, CLAUDE.md trim), S09 (split test, P5 phone checks), S10 (built locally, nothing deployed), S11 (live runs), S17 (gate 1 of 3, paused until P7), S15 (gates 1 to 3 built, waits for P6), S12a (built; phone run and AR button left), S12d (built; a real model's pass rate left), S12b (backend done; screens and CLAUDE.md trim left), S13 (built locally; real clip run and 5-cue score left) | **S16 (Sonnet, medium)**. User: review S12d, P6, deploy, P7 |

## Exact next step

0. **Next: S16** (Sonnet, medium), then S14, S18. S13 is partial: its Left list is in `tasks/S13.md` (a real clip run, the 5-cue score, her clip at a sensitive pinch, a rebuild after pan votes). The S16 card reads `out/{id}/recipe.json` key `pictures` (each look cue: `evidence`, `card_words`, `done_frame`, `start_frame`, `visit_frames`, `clip`), `PICTURES` and `CLIP#` items, and `texture.texture_on_card`. The S12b screens (`web/review`, Publish button) and the CLAUDE.md trim are left in `tasks/S12.md`; the user decides when. **User: P6** (`docs/p6-checklist.md`), send `local/p6/report.txt`; a short Opus session then closes S15.
1. **User: deploy**, `docs/deploy-runbook.md` steps 0 to 4 (free; nothing in it has been run yet). Add `AlertEmail` to `samconfig.toml` first. Step 2 begins with `scripts/fetch_strands_layer.py`, which must print `good: ... Linux x86_64`. Keep `Agent=rules` and `Translator=rules`.
2. **User: P7** on the phone (`docs/p7-checklist.md`), and send the results.
3. **S17 (Opus, high) is paused at gate 1 until P7.** Then gate 2, the WebXR page, on the geometry core in `web/setup/ar/`. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
4. Later, each on the user's "go" (money or Groq): runbook steps 5 to 10. 6b closes S11's answer flow; 9 turns the models on, the agent only when the user decides.
5. **S16:** which functions the card must go through: in the reference.

## Needs AWS (Claude runs none of it, on the user's instruction)

1. Deploy by `docs/deploy-runbook.md`. New since the last deploy: 4 Lambdas, the Strands layer, the finish state machine, the Translate function, 9 parameters. `sam validate` has not been run on the template.
2. `/andaaz-se/groq-api-key` must use the default `aws/ssm` key. With a customer key the Lambdas also need `kms:Decrypt`.
3. Model comparison, the split test, a 2-part recording, site and phone checks: the lists are in `docs/reference.md`.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Deferred features

Never deleted: each stays listed until it is built.

- **Visual design of the website** (user, 2026-12-19): deferred; the pages are unstyled on purpose. Never delete the privacy notice.
- **Transfers in the rule labeller** (S07, D5): "tadka dal mein daal do" stays unplaced. `vessels.py` handles transfer labels; the model may not suggest them yet.
- **Her clip at a sensitive pinch** (S13): frames are cut, the 3 s clip is not.
- **Pan video votes take effect only at the next rebuild** (S13): the draft is not rebuilt right after the vote.
- **Position pan signal** (S07): still unavailable; it only ever pre-fills a tie.
- **Narrow her palm ratio over time** (user, 2026-12-20): combine sightings of a katori from more of her videos, so identification improves.
- **S12b screens** (user, 2026-12-20): `web/review`, the which-utensil and context cards, the Publish button, saving `Draft.utensils`, the CLAUDE.md trim. The API for them is built.
- **Recover her cook token** (user, 2026-12-20): losing it loses her kitchen set. A way back is not built.
- **Guess the utensil type from her photo** (S12a): "katori" is only a plain first pick. Needs a vision model.
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored; the line stays a question.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S13 | 2026-12-20 | Sonnet 5.5 | built, partial | `andaaz/frames.py`, `pictures.py`, `picture_tools.py`, `vision.py`, `loops.py`, `pan_video.py`; `functions/clips`, `functions/loops`; states `Clips` (part) and `Loops` (finish). No AWS, no Groq |
| S12b backend, S12d | 2026-12-20 | Sonnet, Opus | built, partial | Review API, names box, publish; English tables, translation checker. Details: reference |
| Earlier | 2026-12-16 to 20 | Opus, Sonnet | | S00 to S11, S12a, S12c (English site), S15, S17 gate 1, live runs 1 and 2: `docs/reference.md`, "Live checks, session log" and "Moved from PROJECT_CONTEXT" |

## User prerequisites status

Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos (`docs/p6-checklist.md`), P7 AR phone tests (`docs/p7-checklist.md`, **results not received**, S17 gate 2 waits for them), P8 real clips and demo recipe.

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
| S09 | A whole upload is cut into 5 to 10 minute pieces, each its own part. The kitchen-set gate is a hard block |
| Issues 20 to 23 | Title and servings are her words only, separate, never blocking; no general name. A replaced amount never reaches the card. No question type without approved wording |
| Wording | Never makes her feel she made a mistake. "Nahi" always leads to the real amount. Issue numbers are never reused |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions, no stored value. Conditions stay on the line |
| S10 | Retry a part at most 2 times, never left out silently. Saving survives throttling |
| S10 | **Groq replaces Bedrock** (user, 2026-12-19): one client, off by default. The rules are never overruled; a suggestion that fails a check becomes a question; without a model the recipe goes on |
| Runbook | Deploy parameters live in `samconfig.toml` (gitignored, no secrets); details in the reference |
| S10 page, runbook | Page API fields, DEV BUILD banner, the answer key file, Remove, tapped servings, unplaced lines: in the reference, "Moved from PROJECT_CONTEXT, 2026-12-20" |
| S11 | **The agent is off by default** (`Agent=rules`). Code chooses first, the model may only replace the whole choice; at most 6 questions; the model never gets `publish` |
| S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest. At most 6; 20 tool calls a run, 6 agent requests a recipe. In the reference |
| S11 | **Own setting `AgentModel`**, default `openai/gpt-oss-120b`; the labeller's placeholder is `qwen/qwen3.8-27b`, so they do not share a limit. The picture tools are built (S13); `measure_frame` raises "not built yet" until S14 |
| S13 | **`Vision` and `VisionModel` are their own settings**, off by default; default model `qwen/qwen3.8-27b` (Groq's vision page, 2026-12-20: images, 3 a request, JSON mode). Code picks the sharpest usable frame inside her confirmed moment when it is off, and says so. At most 2 comparison calls a cue, 3 frames a call; a failed or unsure model is "No picture", never a failed recipe. The clips step runs before the checker; frames are copied from `frames/` to `clips/` by the pictures step (Loops state, last before review). Her "aise" clip counts only with a clear frame; otherwise the question stays |
| S12a | **Cook token** for her kitchen and dictionary routes, handed out once, only its hash kept. Any measure may be weighed, level only. An AR range under a 1.2 spread is refused |
| Language | **English site and recipe** (user, 2026-12-20): decisions A to F in `docs/english-plan.md` section 5. Translator on by default once its pass rate is seen; no list is widened before that. Order: S12b, S13, S16, S14, S18 |
| S12d | **The proof strikes out what is proved**: every word must be hers or a glue word, nothing she said dropped. Unclear meanings stay in her words. Build saves the code's English first |
| S12d | **Rules from the real runs** (user, 2026-12-20): "again", "more", "also" only where she said it; her qualifiers and condition kept; one name per thing. In full: reference, "Moved from PROJECT_CONTEXT, after the translation runs" |
| S12b | **Publish is a job of the agent Lambda**: refuses on a failed check or a blocking question she left open; skipped or never asked questions are published in her words as `unconfirmed`. Details: reference |
| S12d | **"Add" without a verb** (user): only for a line marked `verb_elided` with event add. **`TranslatorModel` is the agent's model** (user), so they share 100 requests a day |
| S15 | **Palm decisions**: a sure match links but never gives grams; MediaPipe 0.10.21 (reference) |
| S15 | The katori is identified by palm ratio; she is asked only to confirm when it is not sure. S17 gate 2 waits for P7 |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

## Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: the word tables in `backend/andaaz/rules/` (now also `english_words.py`), the vocabulary and labeller sentences, the prompts' examples.
- 15. **AR error width is provisional**: an AR size alone has high over low of 1.7 to 3, so it **never shows grams**. The user to decide; full row in the reference, "Moved from PROJECT_CONTEXT in S12d".
- 48. **Palm ratio:** a width from the palm has high over low of about 1.5, so a volume of about 3.5: **it never shows grams**. P6 tests the allowances.
- 49. A katori she never set up, about as wide as one she did, is taken for that one, so such a link gives no grams (reference). Looks (S13) may help.
- 50. **MediaPipe 0.10.21 in the Lambda container** (S14) is not tried: it needs Python 3.12 or older and numpy below 2.
- 45. **S17 core limits** (hidden walls refused, wide spoon ranges, a phone needs a worker): in the reference.
- 36. CLAUDE.md has two stale remarks about the agent's model (sections 3 and 4): for the S12b trim, with the user's agreement.
- 37. **Privacy:** with a model on, her words leave AWS Sydney for Groq, never audio or video. The notice says so, not deployed. S12b shows it on the review page too.
- 38. Which Groq model is better is not known: no recorded answers. The answer key (`tests/eval/live_run1_key.json`) needs the user's eye.

**Limits and risks**
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands. The 15 percent katori threshold is gone: each reading has its own range (S15).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured.
- 14, 15b, 19, 33. Rule labeller limits (107 of 156 lines of live run 1 unplaced): in the reference.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/` is deleted after 7 days: the clips step now cuts her clips into `clips/` and the pictures step copies chosen frames there. `frames/` and `stages/` also expire, so the picture tools say "no pictures" for a recipe answered after a week; the kept copies stay.
- 31. Transcribe turns some fractions into whole numbers: a wrong but normal number is still unseen.
- 35. S10 step 1 fixes not run live.
- 39. Several dishes in one recording share one cooker, so one pan and one phase (reference).
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules.** Limits in the reference.
- 44. **Closed in S13:** the frame model is its own setting (`Vision`, `VisionModel`), off by default, default `qwen/qwen3.8-27b`.
- 54. **Privacy:** with `Vision=model`, her frames (stills of her kitchen, never sound) leave AWS Sydney for Groq. CLAUDE.md section 8 and the site notice say "never audio or video", so the notice and that line need the user's decision before `Vision` is turned on. Off, nothing leaves.
- 55. **The 5-cue score** (the agent's frame against the user's own pick) and a real portrait and HEVC clip run are not done: no ffmpeg on the dev machine. A frame with no steam, hand or ladle is judged by sharpness only when no model is on.
- 51. The English of `questionPeople` ("How many people is it for?") was not in the approved table; the user to read it.
- 52. **Translator stays `rules`.** Run 2: 28 of 30 passed. Left: the user runs the third (`python scripts/record_translations.py --yes`, at most 6 requests), reads the sentences, then decides. The request and checker changed after run 2 and are not tried on the real model.
- 53. **The checker cannot see** a true sentence in the wrong order, a verb on the wrong ingredient (except an "add" she did not say), bad grammar, or a left out pan or "more".
- 46. **S11:** how well the real model chooses is not known; Strands has not run on Lambda. Rest in the reference.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 42 (English wording approved, built by S12c), 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 47 (notice names typed words), 34 (Finish not sent; S10 step 2 now moves the status).

## Test results

- **S13, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **3144 passed, 5 xfailed** (about 60 new; the unbuilt-picture xfail is gone). `ruff check backend tests/unit`: clean. Web tests not run (no web change). `sam validate` not run. No real ffmpeg, AWS or Groq.
- **S12b backend, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **3083 passed, 6 xfailed** (18 new). `ruff`: clean. Web tests not run (no web change).
- **S12d, 2026-12-20:** 3065 Python tests, 135 of 135 web tests. Planted translation errors: 100 of 100, 44 true sentences pass. `python tests/eval/translation_pass_rate.py` (no model, a ceiling): 51 of 55 saved steps.

## Pending work

See the Status table and `tasks/`; prerequisites in `TASK.md`.
