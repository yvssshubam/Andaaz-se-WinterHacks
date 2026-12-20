# CLAUDE.md: Andaaz Se

Permanent instructions for every Claude Code session on this repo. Keep this file stable. Day-to-day state lives in `PROJECT_CONTEXT.md`; the plan index lives in `TASK.md`, with one file per session in `tasks/`.

## 1. Session protocol (mandatory)

**At the start of every session**

1. Read this file, then `PROJECT_CONTEXT.md`, then `TASK.md`.
2. In `TASK.md`, find the first session that is not marked done, then read only its file, `tasks/S<nn>.md`. Never open the other session files. Confirm the model and effort it asks for. If they differ from the current session, tell the user before doing anything else.
3. Read only the files and design-doc sections that session lists under "Read first". Find a section with `grep -n "^## \|^### " docs/design/<file>.md` and read just that line range. Never read a design doc end to end.
4. Continue from the "Exact next step" in `PROJECT_CONTEXT.md`. Do not redo analysis that is already recorded there.

**At the end of every session, or before stopping early**

1. Update `PROJECT_CONTEXT.md`: what was built, file locations, decisions (with reasons), test results (the command and the pass/fail counts), open issues, and the exact next step.
2. In `tasks/S<nn>.md`, mark every task: `[x]` only when implemented **and** verified by a test or a real run; `[~]` with a `Left:` line when partly done; `[-]` with a `Deferred:` line when postponed (and add it to "Deferred features" in `PROJECT_CONTEXT.md`). Fill in the file's "Progress notes" block. Then update the session's Status and Notes in the `TASK.md` table, and "Status at a glance" in `PROJECT_CONTEXT.md`.
3. Record any decision that changes this file's rules in the "Decision log" in `PROJECT_CONTEXT.md`. Only edit this file if the user agrees.
4. Keep `PROJECT_CONTEXT.md` lean. If it is over 15 KB, fold session log rows and resolved issues older than the last three sessions into a short "Earlier sessions" summary. Never drop a decision, open issue or test result that still applies.
5. Tell the user the work is ready to commit, and list the files changed. Never run git commands that change the repo (see section 10).
6. Tell the user, in two or three lines, what was done and which session (with model and effort) comes next.

**If usage is running low mid-session:** stop at the next point where tests pass, do the end-of-session steps, and mark the session `partial` in the `TASK.md` table, with its Notes and Progress notes saying exactly what is left. A clean handover is worth more than one more feature.

## 2. What Andaaz Se is

A website in English (Android Chrome first, nothing to install) that turns a home cook's Hindi or Hinglish cooking recording into an English recipe card another person can cook. Only the recording is in Hindi or Hinglish: every screen, question and button, and the recipe the app writes, is in English. Her own words stay exactly as she said them (quoted amounts, the her-words toggle, her clips). Her amounts are kept in her own units ("paune do katori" is shown as "1 3/4 katori", with her words beside it). Grams are an optional, always-approximate upgrade, shown only where the utensil's size is known: from an AR capture at utensil setup, from her own words, from her answer to a question, or from her hand in her videos measured against a katori whose size is already known.

Design sources (do not read whole; see protocol step 3):
- `docs/design/measuring-design.md`: wins on product logic.
- `docs/design/architecture.md`: wins on infrastructure, budget and build order.

## 3. Architecture (fixed)

Serverless and event-driven in AWS Sydney (`ap-southeast-2`), one AWS SAM template.

**Overrides of the design docs.** The project's AWS setup changed after the docs were written. Where a doc says otherwise, these win:

| The docs say | Now | Affects |
| --- | --- | --- |
| Mumbai (`ap-south-1`); recordings stay in India | **Sydney (`ap-southeast-2`)**, fixed for the project and cannot be changed. Recordings are stored in Australia | Every resource, SDK client and CLI command. Never hard-code another region |
| Nova through Bedrock | **No Bedrock. The model provider is Groq** (OpenAI-compatible API), behind one client module (`andaaz/model_client.py`). Provider and model come from settings (`MODEL_PROVIDER`, `MODEL_NAME`). The key is the SSM SecureString `/andaaz-se/groq-api-key` (`ap-southeast-2`), read at run time by Lambdas that may read that one parameter only; it never appears in code, tests, logs or git. **Off by default** (`Labeller=rules`, `Joiner=rules`, `SecondOpinion=unsure`). On any failure or rate limit the rules alone stand and uncertain lines become questions: a recipe never fails because of the model. Free limits are per organisation and per model: 10 requests a minute, 100 a day (also 8,000 tokens a minute). With a model on, her transcribed words (never her audio) leave AWS Sydney for Groq | Labeller (`rules_plus_model`), join pass, second opinion. The agent has its own model setting (`AgentModel`, default `openai/gpt-oss-120b`), different by default from the labeller's (`ModelName`, picked with `model_compare.py`), so each has its own daily limit |
| $5 total budget | **$200 in credits on a Paid plan, with a $20 monthly spend limit that pauses the project when reached** | Section 4 |
| Checks "before 17 December" | Not done yet. They run first, in Sydney (prerequisites P2 to P4, and the S01 pre-flight) | `TASK.md`, `tasks/S01.md` |

What "no cross-Region features" rules out: inference profile IDs that start with `apac.`, `us.`, `eu.` or `global.`; S3 cross-Region replication; DynamoDB global tables; and ACM certificates in `us-east-1`, so **no custom domain** on CloudFront (use the default `*.cloudfront.net` address). If CloudFront itself cannot be created in this account, the fallback is to serve the site from a Lambda function URL (it is HTTPS, which the camera and WebXR need) and media through presigned S3 links. Record which one is used in `PROJECT_CONTEXT.md`.

- **Site:** static files in S3 behind CloudFront. Plain HTML, CSS and JavaScript modules, no framework or build step unless a decision in `PROJECT_CONTEXT.md` changes this.
- **API:** Lambda function URLs (not API Gateway). Every write carries a per-recipe **edit token**. It is returned once when the recipe is created, DynamoDB stores only its hash, and each function checks it. CORS is set to the site's domain, but it is not access control.
- **Uploads:** presigned S3 multipart uploads straight from the browser to `raw/{recipe}/part-{nn}.webm`. Links expire in 15 minutes.
- **Trigger:** S3 sends events to EventBridge, and an EventBridge rule (Object Created under `raw/` only) starts Step Functions. S3 cannot start Step Functions directly.
- **Part pipeline (Step Functions Standard, one run per part):** audio Lambda (ffmpeg) → Transcribe batch, `hi-IN`, custom vocabulary, polled every 20 s → segmenter (numbered segments S1, S2… at pauses) → labeller (rules; with `Labeller=rules_plus_model`, a few small Groq calls for the lines the rules left, structured output) → checker (plain Python) → clips Lambda (candidate frames and short clips at labelled moments) → mark part done.
- **Finish pipeline:** starts at the later of "Finish tapped" and "last part done". Both the API and the part pipeline's last step try to start it, each only through a DynamoDB conditional update moving `META.status` from `recording` to `processing`, so it never starts twice. Steps: join pass (rules; optionally Groq; may only **add links** between existing labels) → checker on the joined recipe (including a before/after label diff) → agent (Strands Agents in Lambda; model decided in S11) → loops Lambda (one 4 to 8 s muted loop per phase, reference pictures) → status `review`.
- **Review:** the page polls status. Each answer is saved by the API, which starts a short agent run (apply answers, run the checker, update status). Answers change data only: nothing is re-cut or re-encoded.
- **Uploaded videos:** same route, capped at 60 minutes. Either all at once (the audio Lambda splits into 5 to 10 minute pieces at pauses with a few seconds of overlap, processed by a Map state) or in parts in a fixed order.
- **Palm ratio:** MediaPipe Hand Landmarker in a Lambda container image, called by the agent as a tool.
- **AR utensil size:** WebXR (Android Chrome, ARCore) plus OpenCV.js, measured in the browser at utensil setup. Only the result is sent to the API.
- **Data:** one DynamoDB table, provisioned 5 RCU and 5 WCU, plus one GSI at 2 and 2 (on-demand is not covered by the always-free tier).
  - `COOK#{id}`: `PROFILE`, `UTENSIL#{id}`, `DICT#{word}`
  - `RECIPE#{id}`: `META` (status, finish requested, cook, servings, edited, token hash), `PART#{nn}`, `LINE#{nnnn}`, `VESSEL#{A}`, `QUESTION#{nn}`, `CLIP#{nnn}`
  - Numbers in sort keys are **zero-padded** (`LINE#0002`).
  - The GSI lists a cook's recipes by date.
- **S3 media bucket prefixes:** `raw/`, `audio/`, `stages/`, `frames/` (kept 7 days); `clips/`, `out/`, `utensils/` (kept). The bucket is private, and playback goes through CloudFront with origin access control. Every stage's output is saved to `stages/{recipe}/` so any step can be re-run without re-running Transcribe.

## 4. Budget and cost guardrails ($200 credits, $20 monthly spend limit)

Reaching $20 in a month **pauses the whole project**, which would take the demo down. Treat $10 a month as the working ceiling.

- AWS Budgets alerts at $5, $10 and $15 of actual monthly spend, plus one when forecast monthly spend passes $15.
- Nothing billed by the hour: no EC2, RDS, NAT gateway, SageMaker endpoint, OpenSearch, or Lambda inside a VPC.
- The API refuses recordings and uploads over 60 minutes and limits minutes per cook per day.
- Every model call sets a maximum number of output tokens, logs its tokens, and waits for `retry-after` only up to a fixed deadline. Step Functions retries stop after 2.
- Reserved concurrency (2 to 5) on costly functions **only** if `aws lambda get-account-settings` shows a limit well above 100. Otherwise deploy without it and record that in `PROJECT_CONTEXT.md`.
- CloudWatch log groups keep 7 days. The S3 lifecycle rule handles the 7-day prefixes.
- **Never re-run Transcribe to debug.** Use saved `stages/` outputs and the fixtures in `tests/fixtures/`. Before any command that starts Transcribe on real audio, or sends her words to Groq, state the audio minutes and the estimated cost ($0.006 a minute for Transcribe). Commands that deploy, delete, upload to S3, or start Transcribe, a model call, Step Functions or a `scripts/` file always ask the user first; this is enforced by `ask` rules in `.claude/settings.json`, so expect the prompt and explain the cost when it appears.
- Frame comparison and the agent: the model is decided later, with the user. The labeller and join model is chosen by `tests/eval/model_compare.py` on recorded answers; the default is a placeholder until then.

## 5. Value-integrity rules (never weaken)

These come from the design docs. Code and prompts must enforce them, and tests must cover them.

1. **Her words are kept exactly.** The as-recorded version is never edited. Both versions are always stored, and every step can show what she said.
2. **AI points, code reads.** The labeller returns word positions, never retyped text. Numbers come only from the code number parser ("paune do" = 1.75).
3. **Nothing invented.** Every ingredient, amount and action in the output traces to her labelled words (or a confirmed dictionary alias). The agent may reword ("let it crackle") but never adds an ingredient, amount or action. The checker verifies this, and nothing reaches the published recipe unchecked.
4. **Nothing dropped.** Every segment has exactly one label, and every number word is used or labelled. Anything unplaced goes to a "We didn't understand" list with her words and the video moment.
5. **No typical values.** A variable is never filled with a typical value, and no size range is ever built from one (typical palm, katori or spoon). A typical value may only pre-fill a question, marked as a guess.
6. **Sizes have three visible states:** Unknown (the default), Said by the cook (her own estimate, e.g. "meri katori matlab 200 ml"), and Approximate (a range in a different colour; one source is "weighed by her", one katori of one food on her kitchen scale, good for that food in that katori only). Every size and every gram value is a range, whatever its source, never one exact number, and no standard or typical size fills a missing one. "Shape known, width unknown" still counts as Unknown. The card shows grams only when the final range is within 10% of its middle (high ÷ low at most 1.22). Otherwise it shows her words with the utensil and fill, no grams, and "Weigh one katori of [food] once to get grams." A range is never narrowed to fit, and the middle is never shown as the answer.
7. **Grams only from confirmed links.** An assumed vessel link shows her units only. Grams are always a range, and are never shown for pinches, handfuls or counts.
8. **Fill unknown:** for solids and powders the range runs from level to heaped (heaped is roughly double, an assumption to verify). It never quietly assumes level. Fill does not change liquids.
9. **Sensitive amounts** are flagged by fixed code rules, never AI judgement. Each gets one blocking question, her own clip, and an "add slowly, taste first" note whenever the recipe is scaled. Never output "0.5 pinch".
10. **Servings** scale only relatively ("make 2×") unless she stated a base number of people.
11. **Time stays honest.** A cue is never turned into minutes by the app's own judgement. Durations always say "in her recording", are never measured across gaps between parts or in edited recordings, and cook's tips are shown separately from what the video showed (both shown if they disagree).
12. **No silent moves.** An ingredient moves to an earlier step only with quoted words that exist in her sentence, an earlier target step, and an agreeing second AI opinion. Otherwise she gets a question. The AI's cooking knowledge may only pre-fill.
13. **The join pass only adds links** between existing labels. The checker compares labels before and after the join.
14. **The agent is fenced in by code:** every number comes from a tool result or her answer; a vessel link counts for grams only after her confirmation or her own words; `publish` refuses while any check fails; it cannot override the checker; at most 6 correction questions (target 3), plus at most 3 cook's-tip questions of fixed kinds, and about 20 tool calls per run.
15. **Unclear stays in her words.** A misheard or unclear amount keeps her clip and no number. A skipped question publishes her words, without grams, marked unconfirmed. "Thodi der" and the other time phrases are never flagged as misheard amounts.
16. **Pictures are hers, or labelled.** The agent picks frames only inside the moment she confirmed, never moves the done moment, and never decides doneness. Every look cue ends with one of the five evidence levels, and the card says which. Library examples are never copied from the web.
17. **Assignments need evidence.** A pan assignment based on position alone is never automatic. Texture words must exist in her sentence. "Aise" is never published as a bare "like this".

## 6. Features that must never be removed or simplified

- The complete recipe pipeline: recording in parts and uploads, Transcribe, labeller, checker, join pass, finish pipeline.
- The agent and the review and question workflow, including cook's-tip questions, her dictionary and her kitchen set.
- Done-when cues, pans (contents, identity, role), out-of-order handling, texture targets, sensitive amounts, misheard-amount checks.
- AR utensil measurement (WebXR plus OpenCV.js) with the angle guide and move-back sizing.
- Palm-ratio identification, the turned-hand correction, and matching against her kitchen set.
- The recipe card: phases, steps, phase loops, reference pictures, "Watch how she did it" from her original clips, cook mode, servings, her-words toggle, gram ranges.

If a session runs out of time, a feature is deferred (recorded in its `tasks/S<nn>.md` file and `PROJECT_CONTEXT.md`), never deleted or quietly stubbed. A stub must raise or show "not built yet"; it must never return plausible fake data.

## 7. Repository layout

```
template.yaml            AWS SAM template (single stack)
samconfig.toml           deploy settings (region ap-southeast-2)
backend/
  andaaz/                shared Python package (Lambda layer)
    contracts.py         data shapes: segments, labels, lines, vessels, sizes
    numbers.py           Hindi number parser
    checker/             checker rules, one module per area
    rules/               fixed rule tables (sensitive amounts, texture shapes, mix-ups, weight per ml)
    store.py             DynamoDB and S3 helpers (keys, padding)
  functions/<name>/      one folder per Lambda (api, audio, transcribe, segment, label, check, clips, join, agent, loops, palm)
  prompts/               labeller.md, join.md, second_opinion.md, agent.md
  schemas/               labels.schema.json and other structured-output schemas
web/                     static site (setup, record, upload, review, recipe, cook mode)
tests/
  unit/                  pytest unit tests
  fixtures/              saved Transcribe JSON, segments, labels (no live AWS calls)
  eval/                  labeller sentences, planted-error cases, palm-ratio cases
scripts/                 helper scripts (eval runner, timing run)
.claude/settings.json    project settings: Sonnet default, no subagents, ask rules, hooks
.claude/hooks/           Stop hook (unit tests must pass) and em dash check
tasks/                   one plan file per build session (S01.md to S18.md)
docs/design/             the two design docs (read by section only)
```

## 8. Coding conventions

- Python 3.12 for Lambdas, `pytest -q` for tests, and `ruff` if available. Browser code is plain ES modules.
- Write code the way a careful human would: clear, human-style names (`katori_width_cm`, `part_number`, not `x1` or `tmp_val`), small functions, and comments only where the reason is not obvious.
- **Never use em dashes** anywhere: code, comments, docs, commit messages, UI text. Use commas, colons, periods or parentheses.
- Prompts live in `backend/prompts/` as files, never inline strings. Structured-output schemas live in `backend/schemas/`.
- Every rule from section 5 gets at least one unit test. Checker changes need the planted-error suite to stay at 100%.
- Unit tests never call AWS. They use fixtures. Live AWS checks go in `scripts/` and are run on purpose.
- No AWS keys in the browser. One IAM role per Lambda with least privilege.
- All text the cook sees is plain English, short, and lives in one place per side (`web/js/strings.js`, `backend/andaaz/rules/question_words.py`). It never shows a number she did not give unless it is marked approximate. Her own words are quoted, never translated. The tables in `rules/` that recognise her speech stay in Hindi and Hinglish.
- The English of a recipe comes from code first (tables for ingredients, units, numbers and cues). A model may only write the step sentences, and the checker must prove the sentence added no ingredient, amount, action, time or condition (rule 3). If the model fails or the proof fails, the step shows English ingredients and amounts with her sentence quoted. A recipe never fails because of the translation.
- Whenever a model is on, the site tells her before she records or uploads that her spoken and typed words (never her audio or video) are sent to Groq outside AWS Sydney. This notice is never removed.

## 9. Using Claude Code efficiently (Claude Pro plan)

- The project default model is Sonnet (`.claude/settings.json`). For an Opus session the user runs `/model opus` at the start. Set model and effort at the start only, because changing them mid-session discards the prompt cache.
- **No subagents.** The `Agent` tool is denied in `.claude/settings.json`. Do all work in the main session.
- No advisor tool, no `opusplan`, no orchestration plugins.
- Hooks enforce two rules: a turn cannot end while `tests/unit` fails (the Stop hook), and any edited file containing an em dash is sent back for fixing. If a failure truly cannot be fixed this session, mark the test `xfail` with a reason and record it under "Open issues" in `PROJECT_CONTEXT.md`.
- Use quiet commands: `pytest -q`, `sam build --cached`. Send long logs to a file and grep it.
- When Sonnet fails the same fix twice, stop. Write a 10-line bug summary into `PROJECT_CONTEXT.md` under "Open issues", and tell the user to open a short Opus session for it.

## 10. Git and GitHub

- **Only the user pushes to GitHub.** Claude never runs `git push`, never creates or merges pull requests, never creates repositories or releases, and never changes remotes to push somewhere else. This is enforced by deny rules in `.claude/settings.json`; do not try another form of the command to get around them.
- Claude never commits. The user commits and pushes. When work is ready to share, tell the user it is ready to commit.
- Never rewrite history the user may already have pushed (no `git push --force`, no rebasing or amending pushed commits).

## 11. UI

Every page follows `docs/design/ui-spec.md` (tokens, type, the recipe JSON shape, display rules) and uses `web/styles/tokens.css` and `web/styles/base.css`. `scripts/check_ui.py` enforces it through `tests/unit/test_ui.py`.
- Banned: neon or highly saturated colours (tokens only, at most 75% saturation), glassmorphism (backdrop-filter, blur, translucent cards), gradients, glow, heavy shadows, blobs.
- Banned: purple-to-blue "AI" palettes, sparkle icons, emoji as icons (use small inline SVG or words), stock photos.
- Banned: generic marketing copy ("revolutionize", "seamless", "powered by AI"), centred walls of identical cards. Copy is short and about her recipe.
