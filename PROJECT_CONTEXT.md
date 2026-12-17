# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step".

**Last updated:** S01 (partial), 2026-12-17
**Current phase:** S01 deployed to Sydney (stack `andaaz-se`); fixture saved

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00 | S01 | S01 remainder |

**Partial session details:** S01 is deployed and curl-tested. Left only the P2 Bedrock check (blocked until AWS verifies the account). Stack outputs (not secret): ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`, SiteUrl `https://rrkrq2itl5pghb35ii2wvvzzw40vnfpg.lambda-url.ap-southeast-2.on.aws/`, media bucket `andaaz-se-mediabucket-g9uteonxfbaw`, table `andaaz-se-Table-LMCMG65O2J1S`. Deploy with `sam deploy --no-execute-changeset --parameter-overrides AlertEmail=<email> SiteOrigin=<site url without trailing slash>`, show the change set, then `aws cloudformation execute-change-set`.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

None yet.

## Exact next step

Pick the next non-Bedrock task (S02 suggested). S01 only waits on the Bedrock P2 check. Original text: start with its **pre-flight in Sydney** (P2 to P4, unless already recorded below), then scaffold the repo layout, the SAM foundation and the first API endpoints, following `tasks/S01.md`. Deploying needs P1 to P4. If any is not done or fails, build and validate without deploying, and say so here.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S00 | 2026-12-16 | Opus | done | Repo started; `CLAUDE.md`, `TASK.md`, `tasks/` and this file written; design docs copied to `docs/design/`. `TASK.md` split into an index plus one file per session to save tokens |

## What exists

| Path | What it is |
| --- | --- |
| `CLAUDE.md` | Permanent rules: protocol, architecture, budget, integrity rules, features never removed, conventions |
| `TASK.md` | Index: status table, model and effort per session, user prerequisites P1 to P8 |
| `tasks/S01.md` to `tasks/S18.md` | One plan per session: objective, dependencies, sections to read, tasks, outputs, done criteria |
| `.claude/settings.json` | Sonnet as the default model; the `Agent` tool denied (no subagents); `ask` rules for deploys, deletes, S3 uploads, Transcribe, Bedrock, Step Functions and `scripts/`; two hooks |
| `.claude/hooks/check_tests.py` | Stop hook: blocks the end of a turn while `tests/unit` fails (skips until tests and pytest exist). Tested in S00 |
| `.claude/hooks/no_em_dash.py` | PostToolUse hook: sends back any edited file with an em dash (skips `docs/design/`). Tested in S00 |
| `docs/design/measuring-design.md` | Product logic (corrected Dec 16, 2026). Wins on product logic |
| `docs/design/architecture.md` | Infrastructure, budget, build order (corrected Dec 16, 2026). Wins on infrastructure |

S01 additions:

| Path | What it is |
| --- | --- |
| `backend/andaaz/store.py` | Zero-padded key builders, `raw_part_key` |
| `backend/andaaz/auth.py` | Edit token: `new_token`, `hash_token` (SHA-256), `token_matches` (constant time) |
| `backend/functions/api/app.py` | `POST /recipes`, `POST /recipes/{id}/parts`; class `Api` takes table, s3, settings, clock |
| `template.yaml`, `samconfig.toml` (gitignored) | Buckets, CloudFront with OAC, table 5/5 plus `gsi1` 2/2, api function URL, budgets |
| `tests/unit/` | 26 tests using moto (no live AWS) |
| `.env.example`, `.gitignore` | Secrets hygiene, no AWS keys anywhere |

## User prerequisites status

| Item | Status | Result |
| --- | --- | --- |
| P1 AWS account, CLI, SAM CLI, and `python3` with `pytest` on your machine (the hooks use them) | not done | |
| P2 In-Region Nova Micro and Nova Lite calls in Sydney, plus Sydney prices (do now) | not done | |
| P3 Lambda concurrency limit in Sydney (do now) | done 2026-12-17 | Limit is 10 (all unreserved). Reserved concurrency is impossible, so the template has none. An increase request would be needed for more than 10 parallel Lambdas |
| P4 Manual `hi-IN` Transcribe batch job in Sydney (do now) | done 2026-12-17 | `local/preflight.wav` (TTS, 41.6 s, 44.1 kHz mono wav): job completed in about 45 s, 105 words, mean word confidence 0.853, no custom vocabulary. Output saved as `tests/fixtures/transcribe_part01.json` (account id redacted). Cost about $0.004. Output uses Devanagari digits as numerals ("35 कटोरी" for a spoken amount, probably "saade teen"), a real misheard-amount case for S08 |
| P5 10-minute Chrome recording, screen on | not done | |
| P6 Palm-ratio photos | not done | |
| P7 AR phone tests (gates S17) | not done | |
| P8 Real recipe clips and demo recipe | not done | |

## Decisions already fixed (from the corrected design docs)

These are settled. Do not reopen them without the user.

- Budget: $200 in credits on a Paid plan, with a $20 monthly spend limit that pauses the project. Working ceiling $10 a month. Transcribe batch at about $0.006 a minute is the main cost. A 10-minute recipe costs about $0.07 to $0.08, and a 40-minute one about $0.30 to $0.35 (estimates; measure on the first real run).
- Region `ap-southeast-2` (Sydney), changed from Mumbai by the user on 2026-12-17. Nova Micro and Nova Lite are available in-Region in Sydney; Transcribe batch supports `hi-IN` there. Recordings are therefore stored in Australia, not India. Uploads from India travel further, so expect slower part uploads (multipart upload with retries handles a weak connection). Prices in the docs are US East figures; Sydney prices may differ, so measure the real cost on the first run.
- Uploads go S3 → EventBridge → Step Functions.
- One labeller call per part, plus one join call after Finish. The join pass only adds links.
- Finish race guard: a conditional update from `recording` to `processing`, attempted by both the API and the last part's pipeline.
- Answers at review start a short agent run; data changes only, nothing is re-cut.
- `LINE#` items hold the labeller's segment types. All numeric sort keys are zero-padded.
- A 60-minute cap on both recordings and uploads.
- Reserved concurrency only if the account limit is well above 100 (Lambda keeps 100 unreserved).
- The Nova Micro price ($0.035 in, $0.14 out per million tokens) is **unverified**: the linked source was for a different model. Check the Bedrock pricing page in S06.
- No size or range ever comes from a typical hand. A typical palm (about 7 to 9 cm) may only pre-fill the last-option question, marked as a guess.
- Fill unknown: level to heaped for solids and powders only.
- Servings scale only from a stated base; otherwise relative only.
- "Thodi der" and the other time phrases are never flagged as misheard amounts.
- AR is built last, on day 3, with a half-day cap. If it fails, the fallback is photo setup plus her hand in the video plus one answer.

## Key numbers (so sessions need not reopen the docs)

| Item | Value |
| --- | --- |
| Recording part | About 10 minutes; cue at about 9; soft cap about 12 |
| Upload split | 5 to 10 minute pieces at pauses, a few seconds of overlap |
| Phase loop | 4 to 8 s, muted. Cue clip 3 s with sound. "Aise" clip 2 s |
| Frame candidates | 6 to 8 per cue, plus the "not yet" visit; at most 2 vision calls per cue |
| Questions | At most 6 corrections (target 3 after her third recipe); at most 3 cook's tips; about 20 agent tool calls |
| Presigned links | Expire in 15 minutes |
| Lifecycle | 7 days for `raw/ audio/ stages/ frames/` |
| DynamoDB | Table 5 RCU/5 WCU, GSI 2/2 |
| Lambda memory | 1 to 2 GB for ffmpeg and MediaPipe; one recipe at a time |
| Palm ratio | Frames from the 2 s before "katori"; skip hands turned over about 60°; 6 to 10 frames, middle value; katoris within about 15% are asked about |
| AR | Tilt band 30° to 45°; width about ±5 to 10%; volume about ±15 to 30% (estimates) |
| Labeller test bar | Most labels right, zero invented numbers |
| Budgets alerts | $5, $10, $15 actual monthly spend, plus forecast over $15 |

## Decision log (changes made during the build)

| Session | Decision | Reason |
| --- | --- | --- |
| S00 | Subagents turned off for the whole project | Claude Pro usage; user's choice |
| S00 | Sonnet is the project default model; Opus only by `/model opus` | Stops routine work running on Opus by accident |
| S00 | Costly and destructive AWS commands always ask first, even in auto mode | Protects the budget and the $20 monthly pause limit; CLAUDE.md alone is not enforced |
| S00 | New AWS setup: $200 credits, Paid plan, $20 monthly limit that pauses the project; no cross-Region features for any service; the pre-17-December checks run now as S01 pre-flight | Given by the project's AWS setup |
| S00 | Region changed from `ap-south-1` (Mumbai) to `ap-southeast-2` (Sydney); design docs overridden through `CLAUDE.md` | User's choice. Both Transcribe `hi-IN` batch and in-Region Nova Micro and Nova Lite are available in Sydney |
| S00 | Claude never pushes to GitHub; only the user pushes. Enforced by deny rules for `git push` and `gh` create/merge/release commands | User's rule |
| S00 | CLAUDE.md is trimmed in S06, S12 and S18 as code replaces its descriptions; PROJECT_CONTEXT.md is condensed at 15 KB | CLAUDE.md is sent with every message of every session, so text the code already shows is wasted usage |

| S01 | No Lambda layer yet: the api function uses `CodeUri: backend/` so `andaaz` is importable | Simpler; add a layer when several functions need it. Tell the user |
| S01 | Token in header `x-edit-token`. Minutes tracked as seconds. Part number from an atomic counter on META, which also re-checks token, status and the 60 minute cap. Daily per-cook limit (default 120 min) in item `COOK#id / USAGE#date`. cook_id is client-supplied (no sign-in), so the daily limit is soft | Atomic writes avoid races |
| S01 | Media bucket CORS origin is parameter `MediaCorsOrigin` (default `*`); tighten to the CloudFront URL after first deploy | CloudFront and bucket CORS would form a dependency cycle |
| S01 | No reserved concurrency | P3 not checked |
| S01 | Multipart `complete` and abort endpoints not built; S09 | |

| S01 | Keep Map state `MaxConcurrency` at 2 to 3 (account limit is 10). No concurrency increase request yet | User's choice |
| S01 | **CloudFront refused** (account must be verified; support case open). Using the CLAUDE.md fallback: site served by Lambda `SiteFunction` (function URL, reads the private site bucket, serves `/config.json` with the API URL); media through presigned S3 links; no CloudFront or OAC. Both buckets private, no public policies. Template parameter `MediaCorsOrigin` is now `SiteOrigin` (API CORS and media bucket CORS) | Account verification. Add CloudFront back once verified. Media read links (GET presign) are not built yet: needed by S13/S16 |
| S01 | Bedrock also blocked until verification. Stay stubbed behind interfaces; add a rule-based labeller as a fallback (S05) | User's decision |

Add rows like: `S06 | Kept Nova Micro | 26/28 labels right, 0 invented numbers`.

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** do not appear as a numbered list in either uploaded design doc. An earlier draft of the measuring doc had a numbered checklist that was dropped when the docs were reverted to "required fixes only". `CLAUDE.md` section 5 compiles the 17 integrity rules the current docs do state. If a separate list of 15 exists, paste it and reconcile it with section 5.
2. **"(A)" in the measuring doc** most likely means "Assumption" (the doc ends with "'Assumption' and 'estimate' mark anything not yet backed"). Treat it that way unless the user says otherwise.
3. **Fill heaped ≈ 2× level** is an assumption to verify with the builder's weighing tests (S18).
4. **The 15% threshold** for telling katoris apart is a guess, set from the P6 photos and the S15 harness.

## Test results

- S01: `.venv/Scripts/python.exe -m pytest -q`: 37 passed, 0 failed. `sam validate --lint`: valid. `sam build`: ok. Live curl test against the deployed API: create recipe 201; write with no token 403; wrong token 403; right token 201. SiteFunction `/config.json` 200. Roles checked: SiteFunction reads the site bucket only; ApiFunction has DynamoDB Get/Put/Update on the table and S3 Put/Abort on `raw/*` only.

## Pending work

S01 remainder (pre-flight, deploy) and S02 to S18 (`tasks/`), and prerequisites P1 to P8 (`TASK.md`).
