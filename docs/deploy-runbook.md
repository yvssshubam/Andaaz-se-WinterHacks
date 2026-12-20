# Deploy runbook: from the local build to a live run to `review`

For the user to run, step by step. Claude runs none of it. Written 2026-12-19 for the state in `PROJECT_CONTEXT.md` (S10 built locally, not deployed; S09 live runs 1 and 2 passed on the older stack).

**How to read it**
- Steps are ordered so that each one closes as much as possible before the next costs anything. Steps 0 to 4 are free. Money starts at step 5.
- **STOP: MONEY** means Transcribe minutes are billed ($0.006 a minute, 15 second minimum). **STOP: GROQ** means her transcribed words (never audio) leave AWS Sydney for Groq. **CHECKPOINT** means a change to AWS that is free but hard to undo, so read the output first. At every STOP, read the line and reply "go" or do not run it.
- Commands are for **Git Bash** (the same shell Claude Code uses here). In Windows PowerShell 5.1 the JSON quoting in `--expression-attribute-values` breaks.
- Run from `C:\andaaz-se`. Use `.venv/Scripts/python.exe` for Python. Region is always `ap-southeast-2`; add `--region ap-southeast-2` if your profile default differs.
- One value to fill in and reuse: `<recipe>` (a recipe id the tools print).
- **Deploy parameters live in `samconfig.toml`** (gitignored, no secrets), under `parameter_overrides`: `SiteOrigin`, `Labeller`, `Joiner`, `SecondOpinion`, `ModelProvider`, `ModelName`, `Agent`, `AgentModel`, `Translator`, `TranslatorModel`, `DailyMinutesPerCook`. A plain `sam deploy` therefore never reverts one. **Add `AlertEmail` yourself** as the first entry (`"AlertEmail=<your address>"`): it was left out on purpose, because a wrong address would silently lose the budget alerts. Never put `--parameter-overrides` on the command line (it replaces the whole list in the file); change the file instead.

**Known values** (from `docs/reference.md`, "Deploy"; not secret)
- Stack `andaaz-se`. Table `andaaz-se-Table-LMCMG65O2J1S`. Media bucket `andaaz-se-mediabucket-g9uteonxfbaw`. SiteUrl `https://d2n1h4siwsr3ab.cloudfront.net`. ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`.
- Table keys are `pk` and `sk`. A recipe is `pk = RECIPE#<recipe>`, with `sk` values `META`, `PART#01`, `LINE#0001`, `PHASE#..`, `STEP#..`, `QUESTION#..`, `TIP#..`, `PLAN` (the questions she is asked), `ANSWER#<question key>`.

**Costs at a glance** (whole runbook, if everything is run): Transcribe about 14 audio minutes plus the P5 recording, about $0.15 in all. Groq: 12 requests for the comparison, then a few per run with the model on, free tier, $0. Nothing else is billed. The working ceiling is $10 a month.

---

## Step 0. Local gate (free, 2 minutes)

```
git status --short
.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q
node --test tests/web/*.test.mjs
.venv/Scripts/python.exe -m ruff check backend tests scripts
```
- **Cost:** none. **Closes:** nothing; it proves what you are about to deploy is the tested code.
- **Success:** the tree is the one you reviewed; the counts are those of the latest entry under "Test results" in `PROJECT_CONTEXT.md`; ruff clean.
- **If it fails:** do not deploy. Send the output to a new session.

## Step 1. Pre-flight in Sydney (free, 5 minutes)

**1a. Who and where**
```
aws sts get-caller-identity
aws configure get region
aws lambda get-account-settings --region ap-southeast-2 --query "AccountLimit.ConcurrentExecutions"
```
- **Closes:** S01 pre-flight (sts line; P3 is already recorded as 10, so no reserved concurrency).
- **Success:** your account, region `ap-southeast-2`, limit 10. If the limit is now far above 100, tell Claude, because `CLAUDE.md` section 4 then wants reserved concurrency.
- **If it fails:** `aws configure` or `aws sso login`; wrong region means stop, never deploy to another region.

**1b. CloudFront check (early, because the site and the API origin depend on it)**
```
aws cloudformation describe-stacks --stack-name andaaz-se --query "Stacks[0].Outputs" --output table
aws cloudfront get-distribution --id <DistributionId from the table> --query "Distribution.[Status,DomainName]" --output text
curl -sI https://d2n1h4siwsr3ab.cloudfront.net/config.json | head -1
curl -sI https://d2n1h4siwsr3ab.cloudfront.net/raw/x | head -1
```
- **Closes:** S01's CloudFront line (CloudFront was refused on 2026-12-17 and restored on 2026-12-18, `docs/reference.md` decisions; this confirms it still stands).
- **Success:** status `Deployed`, a `*.cloudfront.net` name, `config.json` gives `200`, `raw/` gives `403`. `/` gives `403` until the site is uploaded in step 4.
- **If CloudFront is gone or refuses an update** ("account must be verified" or an access error from the change set in step 2): **STOP. Do not deploy.** Use the fallback in `CLAUDE.md` section 3: serve the site from a Lambda function URL (it is HTTPS, which the camera and WebXR need) and media through presigned S3 links. This is a real template change (`Distribution`, both bucket policies, the API CORS origin and `SiteOrigin` all point at the distribution), so it is a Claude session, not a command. Record which route is used in `PROJECT_CONTEXT.md`.

**1c. The Groq key in SSM: default key, or `kms:Decrypt` needed**
```
aws ssm describe-parameters --parameter-filters "Key=Name,Values=/andaaz-se/groq-api-key" --query "Parameters[0].[Name,Type,KeyId]" --output text
aws ssm get-parameter --name /andaaz-se/groq-api-key --with-decryption --query "Parameter.Type" --output text
```
- **Cost:** none. The second command prints only the type, never the key. **Closes:** `Needs AWS` item 2.
- **Success:** `SecureString`, and the KeyId is empty, `alias/aws/ssm` or an ARN ending in `alias/aws/ssm`. The label, join and agent Lambdas (the only three with `ssm:GetParameter` in `template.yaml`) then decrypt with no extra permission.
- **If the KeyId is any other key (a customer managed key):** the three Lambdas also need `kms:Decrypt` on that key, plus the key policy must allow the Lambda roles. That is a template change for Claude. With the default settings (`Labeller=rules`) nothing breaks, so it can wait until step 9, but fix it before step 9.
- **If the parameter does not exist:** create it without `--key-id`, so it uses the default key, and never type the key into this chat:
  ```
  ! read -s GROQ_KEY && aws ssm put-parameter --name /andaaz-se/groq-api-key --type SecureString --value "$GROQ_KEY"; unset GROQ_KEY
  ```
  (`--key-id` is left out on purpose.) Rotate the key at Groq if it was ever pasted anywhere.

## Step 2. Validate, build, deploy (CHECKPOINT; free)

```
.venv/Scripts/python.exe scripts/fetch_strands_layer.py   # downloads from PyPI into layers/strands/python, then checks it
sam validate --lint
sam build
sam deploy --no-execute-changeset
```
- **Cost:** none (Lambda and Step Functions bill only when they run). **Closes:** `Needs AWS` item 1; S10's deploy; S01's deploy line.
- The first line must print `good: ... packages for Linux x86_64`. On any `PROBLEM:` line stop: the agent Lambda would fail (a Windows package in the layer). The ffmpeg layer must be there too (`scripts/fetch_ffmpeg.py`, already done).
- First open `samconfig.toml` and check that `parameter_overrides` has `AlertEmail` (yours) and the values above. The change set must show **no parameter changes** except what you meant (`Agent`, `AgentModel`, `Translator` and `TranslatorModel` are new; keep `Agent=rules` and `Translator=rules`).
- **CHECKPOINT: read the change set** that `sam deploy` prints before executing it. Expected: Lambdas modified; **new** the join, build, start-finish and agent Lambdas, the Strands layer, their log groups, `FinishStateMachine` and its role; the part state machine modified. Not expected: any replacement or deletion of `Table`, `MediaBucket`, `SiteBucket` or `Distribution`. If one of those says `Replacement: True` or `Remove`, stop and send the change set to Claude.
- Then execute it:
  ```
  aws cloudformation execute-change-set --change-set-name <name printed by sam deploy> --stack-name andaaz-se
  aws cloudformation wait stack-update-complete --stack-name andaaz-se
  ```
- **The palm container (S14).** `PalmFunction` is a container image, so `sam build` needs Docker Desktop running (Linux engine) and `layers/ffmpeg/bin/ffmpeg` in place (the Dockerfile copies it). Deploy it with `sam deploy --no-execute-changeset --resolve-image-repos`: SAM then makes one private ECR repository in Sydney for the image. Add `resolve_image_repos = true` under `[default.deploy.parameters]` in `samconfig.toml` to make that the default. **Cost:** the image is about 0.6 GB in ECR, about $0.06 a month; a recipe uses about 2 GB for up to 5 minutes of Lambda time, inside the free tier. The change set also shows **new** `PalmFunction`, its log group and the ECR repository, and `FinishStateMachine` and `AgentFunction` modified. No model and no key: it never reads `/andaaz-se/groq-api-key`.
- **Success:** `UPDATE_COMPLETE`, outputs include `FinishStateMachineArn`.
- **If it fails:** CloudFormation rolls back by itself. `aws cloudformation describe-stack-events --stack-name andaaz-se --max-items 15` shows the failing resource. Do not retry the same command blind.

## Step 3. Free smoke test of the API (free)

```
curl -s -X POST https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/recipes -H "content-type: application/json" -d "{}"
```
It returns a `recipe_id` and an `edit_token` (shown once). Then, with the id and token:
```
curl -s -o /dev/null -w "%{http_code}\n" -X DELETE <ApiUrl>recipes/<recipe>
curl -s -o /dev/null -w "%{http_code}\n" -X DELETE <ApiUrl>recipes/<recipe> -H "x-edit-token: <token>"
```
- **Closes:** confirms S01's API and the new routes are live. **Success:** the first delete (no token) is `403` or `401`, the second is `200`. Do not paste the token anywhere.
- **If it fails:** `aws logs tail /aws/lambda/<ApiFunction name> --since 5m`. A 500 right after deploy usually means a missing layer or permission from the change set.

## Step 4. Site build and upload (free)

**Decision first (yours):** a normal build stops at the kitchen-set gate. The "Start" button is disabled until the cook has a utensil (`utensil_count > 0`), and utensil setup is S12a, not built. The only way past is a **development build** (`VITE_DEV_SKIP_KITCHEN=1`), which `scripts/build_web.py` marks "do not deploy". Choose one:
- **A (approved):** upload the development build to the site bucket for the test steps below, then replace it with the normal build in step 4c. The URL is the unlisted `*.cloudfront.net` address, and the page sends nothing until someone records or uploads. It shows the skip link to anyone who has the URL, for as long as it is up. **Every screen of the development build carries a red "DEV BUILD" banner** (added by `build_web.py` to `index.html`, outside the part the screens replace; a production build has no trace of it, a test checks both).
- **B:** upload only the normal build and test nothing in the browser until S12a. Steps 6, 7 and 10 then cannot be run from the page, only from `scripts/run_part.py`, which cannot do a whole-file upload, Finish or a failing part.

**4a. Build** (a `scripts/` file: it asks first)
```
VITE_DEV_SKIP_KITCHEN=1 .venv/Scripts/python.exe scripts/build_web.py --api-url https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws --out dist/web-dev
.venv/Scripts/python.exe scripts/build_web.py --api-url https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws --out dist/web
```
- **Success:** the first prints `DEVELOPMENT BUILD`, the second does not; `grep -rl "skip-kitchen\|DEV BUILD" dist/web` finds nothing, and `grep -c "DEV BUILD" dist/web-dev/index.html` gives 1.

**4b. Upload and clear the cache**
```
aws s3 sync dist/web-dev s3://<SiteBucketName from the outputs> --exclude config.json
aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/*"
```
`--exclude config.json` keeps the by-hand `config.json` (S12 will publish its own). No `--delete`.
- **Success:** `curl -sI <SiteUrl>/ | head -1` gives `200`; the page loads on your desktop Chrome with the red DEV BUILD banner on top and the skip link at the gate. If the banner is missing, you uploaded the wrong folder: run 4c at once.
- **If `/` is still 403:** wait a minute for the invalidation; check that `index.html` is in the bucket (`aws s3 ls s3://<site bucket>/`).

**4c. Put the normal build back (REQUIRED STOP at the end of steps 6, 7 and 10; never skipped)**

> **STOP: SWAP.** At the end of step 6, step 7 and step 10, the dev build comes off the site before you do anything else. If a later step needs the browser, step 4b puts it up again. Never leave the dev build up between sessions. Reply "swapped" with the two check lines below before going on.
```
aws s3 sync dist/web s3://<SiteBucketName> --delete --exclude config.json
aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/*"
```
- **Success (both lines):** `curl -s <SiteUrl>/config.js | grep DEV_SKIP_KITCHEN` shows `false`, and `curl -s <SiteUrl>/ | grep -c "DEV BUILD"` shows `0` (use a fresh invalidation, or add `?x=1`, if CloudFront still serves the old one).

## Step 5. Canary: one short part through the new pipeline (STOP: MONEY)

> **STOP: MONEY.** `local/preflight.wav`: about 41.6 s, about 0.7 audio minutes, about **$0.004** of Transcribe (15 second minimum applies). No Groq (`Labeller=rules`). Reply "go" to run.

```
.venv/Scripts/python.exe scripts/run_part.py local/preflight.wav --yes
```
- **Closes:** proves the new part state machine and Lambdas work before the larger run. Part of `Needs AWS` item 1; S10 step 1 fixes A to E (issue 35) on the deployed stack.
- **Success:** the script prints the run time (about 30 to 60 s) and the saved segments, labels and lines; no error. (It does not call Finish; steps 6 and 7 do.)
- **If it fails:** `aws stepfunctions list-executions --state-machine-arn <PartStateMachineArn> --max-results 3`, then `aws stepfunctions get-execution-history --execution-arn <arn> --reverse-order --max-results 10`. **Never re-run Transcribe to debug**: the saved files are in `stages/<recipe>/` (`aws s3 ls s3://andaaz-se-mediabucket-g9uteonxfbaw/stages/<recipe>/`). Send them to Claude.

## Step 6. The 12 minute split run, then Finish (STOP: MONEY)

This one run closes the most: the Map state, overlap words, `offset_seconds`, the Finish race guard, the finish state machine, join, build, `draft.json` and the page after Finish.

> **STOP: MONEY.** About 12 audio minutes of Transcribe, about **$0.072** (two pieces of 5 to 10 minutes). No Groq with the default settings. You need a Hindi or Hinglish recording of 11 to 14 minutes (a recording of an actual recipe, not a test tone); the repository has none, so supply it. Under 10 minutes it is not cut. Over 60 it is refused. Reply "go" to run.

There is no script for a whole upload and Finish, so use the page (step 4 dev build, desktop Chrome is fine):
1. Open `<SiteUrl>`, skip the gate, choose **upload**, **all at once**, pick the file. Keep the tab open.
2. When it says the upload is done, tap **ख़त्म** (Finish). The page must say Finish is still needed until you do.
3. Note the recipe id (the page keeps it in `localStorage`; the browser address bar or `aws dynamodb scan` on `META` also shows it).

Check from the command line (recipe id in `<recipe>`):
```
aws dynamodb query --table-name andaaz-se-Table-LMCMG65O2J1S --key-condition-expression "pk = :p AND begins_with(sk, :s)" --expression-attribute-values '{":p":{"S":"RECIPE#<recipe>"},":s":{"S":"PART#"}}' --query "Items[].[sk.S,status.S,offset_seconds.N,piece_of_whole.N]" --output text
aws dynamodb get-item --table-name andaaz-se-Table-LMCMG65O2J1S --key '{"pk":{"S":"RECIPE#<recipe>"},"sk":{"S":"META"}}' --query "Item.[status.S,finish_requested.BOOL,whole.BOOL]" --output text
aws dynamodb query --table-name andaaz-se-Table-LMCMG65O2J1S --key-condition-expression "pk = :p AND begins_with(sk, :s)" --expression-attribute-values '{":p":{"S":"RECIPE#<recipe>"},":s":{"S":"QUESTION#"}}' --select COUNT
aws s3 ls s3://andaaz-se-mediabucket-g9uteonxfbaw/drafts/<recipe>/
```
- **Closes:** `Needs AWS` item 4; S09 task "server split for whole uploads" and "live run with a few-minute upload"; S10 "live run to `review`" and the page against the deployed stack (S10 step 6 `Left:`).
- **Success:** 2 `PART#` items, both `checked`, the second with a large `offset_seconds` (roughly the first piece's length minus the overlap); `META.status` goes `recording`, then `processing`, then `review`; `PHASE#`, `STEP#` and `QUESTION#` items exist (every question the checker made; the `PLAN` item lists the ones she is asked, at most 6 cards and 3 tips); `drafts/<recipe>/draft.json` exists; the page moves from "recipe being made" to "draft ready". Overlap words are not repeated at the join (read the lines around the seam).
- **6b. Answer one question (free, no Transcribe, no Groq).** The review page comes in S12b, so use the API. The edit token is in the page's `localStorage`; take the question key and a choice from the `PLAN` and `QUESTION#` items:
  ```
  curl -s -X POST "<ApiUrl>recipes/<recipe>/answers" -H "x-edit-token: <token>" -H "content-type: application/json" -d '{"question": "<key>", "tapped": "<choice>"}'
  curl -s "<ApiUrl>recipes/<recipe>" -H "x-edit-token: <token>"
  ```
  Success: the first says `"saved": true, "applying": true`; within about 20 s the second has `answers_applied` equal to `answers_saved`, and the question is gone from `PLAN`. **Closes:** S11 answer route and agent Lambda on the deployed stack.
- **Then, required: STOP: SWAP, do step 4c now.**
- **If it fails:** the status stays `processing`: list executions of `FinishStateMachineArn` and read the failed state. A part `failed`: the page offers Retry (at most 2) and "go on without it". A run that failed on one piece ends green: look at each `PART#` item (issue 35). Saved outputs are in `stages/<recipe>/`; use them, not Transcribe.

## Step 7. A failing part and a two-part recording (about $0.004, STOP: MONEY)

> **STOP: MONEY.** Part 1 is `local/preflight.wav` again (about 0.7 min, about **$0.004**). Part 2 is a file that is not audio (any text file renamed to `bad.m4a`): the audio Lambda should fail it before Transcribe starts, so it should cost **$0**. If Transcribe does start on it, the cost is still about 15 seconds. Reply "go" to run.

On the page: **upload**, **in parts** mode, part 1 `preflight.wav`, part 2 `bad.m4a`.
1. Part 2 shows failed. Press **Retry** twice (the limit); the third attempt must not be offered.
2. Press **go on without it**, then Finish.
3. Then **पूरी रिकॉर्डिंग हटाएँ** (discard everything) and confirm the delete leaves nothing:
```
aws dynamodb query --table-name andaaz-se-Table-LMCMG65O2J1S --key-condition-expression "pk = :p" --expression-attribute-values '{":p":{"S":"RECIPE#<recipe>"}}' --select COUNT
aws s3 ls s3://andaaz-se-mediabucket-g9uteonxfbaw/raw/<recipe>/ ; aws s3 ls s3://andaaz-se-mediabucket-g9uteonxfbaw/stages/<recipe>/ ; aws s3 ls s3://andaaz-se-mediabucket-g9uteonxfbaw/audio/<recipe>/
```
- **Closes:** `Needs AWS` item 5 (the retry, leave-out, Finish and `DELETE /recipes/{id}` parts; the 2-part recorded kind is covered by the server side here, the phone recorder itself by step 10); S10 step 1 fixes (issue 35).
- **Success:** retry stops at 2; after "go on without it" Finish runs to `review` with part 1 only, and the page says part 2 was left out; after discard the count is `0` and the three prefixes are empty.
- **Then, required: STOP: SWAP, do step 4c now** (or at the end of the batch if you run 6 and 7 back to back, but never later than that).
- **If it fails:** leftover items mean the delete missed something; send the listing to Claude. Do not delete by hand until it is looked at (issue 12 records old orphan test recipes, which are known).

## Step 8. The model comparison (STOP: GROQ)

> **STOP: REVIEW THE ANSWER KEY FIRST. Run this step only after the user has reviewed `tests/eval/live_run1_key.json`.** Claude wrote it, and the comparison is only as good as the key. The file stays local (it is in `.gitignore`, as is `tests/fixtures/live_run1/`). Reply "key reviewed" before step 8 starts. Without the file, `model_compare.py` stops with a clear message and the unit tests that read it are skipped with a reason, so a fresh clone is never broken by its absence.

Runs from your machine against Groq, offline for the second command. It can be done before the deploy; it is here so the paid Transcribe steps are not delayed behind a 10 minute wait.

> **STOP: GROQ.** `scripts/record_model_answers.py --yes` sends her transcribed words of live run 1 (only the lines the rules left unplaced, text only, no audio) to Groq, outside AWS Sydney. About **12 requests** (6 per model, 2 models), about 40,000 tokens in all. Free tier: **$0**, but it counts against the daily 100 requests per model for the whole organisation. It waits out the per-minute limits, so allow about 10 minutes. It reads the key from SSM with your own credentials (or `GROQ_API_KEY`) and never prints it. Reply "go" to run.

```
.venv/Scripts/python.exe scripts/record_model_answers.py
.venv/Scripts/python.exe scripts/record_model_answers.py --yes
.venv/Scripts/python.exe tests/eval/model_compare.py
```
(The first only says what it would do.) The answers are saved in `tests/fixtures/live_run1/model_answers/`, not in git.
- **Closes:** `Needs AWS` item 3 (part); S06 "eval with a model"; issue 38. S05 and S10 `Joiner=model` real answers (S10 task 12 `Left:`).
- **Success:** both models finish; `model_compare.py` prints for each: labels right, wrong, invented. Choose the one with **0 invented** numbers and the most right. The answer key is `tests/eval/live_run1_key.json`, reviewed by you before this step (see the STOP above).
- **If it fails:** a 429 means the daily or per-minute limit; wait and re-run (finished models are saved and skipped, check the script's output). A 401 means the key. The comparison stays offline from here on, so re-running it costs nothing.

## Step 9. Turn the model on and check it (STOP: GROQ, then CHECKPOINT)

Only after step 8 and a fix in step 1c if it was needed.

> **STOP: GROQ.** With `Labeller=rules_plus_model` (and optionally `Joiner=model`), every recipe's unplaced lines go to Groq during the part pipeline, and the join sends the joined text. About 2 to 8 requests per 6 minute part (`rules_only` means a model step fell back). Free tier, $0, but the daily limit is **100 requests per model** (issue 40: about 16 six minute parts a day, then rules only; the recipe still finishes). The site must show the privacy notice before any recording; check it. Reply "go" to run.

```
# first edit samconfig.toml: Labeller=rules_plus_model and ModelName=<the model you chose in step 8>
sam deploy --no-execute-changeset
```
Read the change set (only environment variables of the label and join Lambdas should change), execute it, then run the canary again (`scripts/run_part.py local/preflight.wav --yes`, about $0.004, one Groq request or two) and look at the page.
- **Closes:** issue 38 (the placeholder `ModelName`); S06 and S10 "try `Labeller=rules_plus_model`". Try `Joiner=model` in a second deploy only after the first looks right.
- **Success:** `GET <ApiUrl>recipes/<recipe>` has `"model": "on"`; the page shows the Groq notice before recording or upload; lines the rules left unplaced get labels or become questions; no invented numbers (the checker would reject them). With the key wrong or the limit reached, the run still ends in `review` with `model: rules_only`.
- **The agent, in a deploy of its own after that:** `Agent=model`. Only when you decide to. What she types may then go to Groq too; the notice says so since 2026-12-20, so check that the uploaded site shows the new wording ("बोली हुई और यहाँ लिखी हुई बातें") first. At most 3 requests after Finish and 2 for a typed answer, at most 6 for one recipe; it has its own daily 100 as long as `AgentModel` differs from `ModelName`. Success: `META.agent_status` is `ok` or `not_needed`, `agent_requests` is 6 or less, and `PLAN.chosen_by` is `model` when it made a choice. With `unavailable` or `no_plan` the questions code chose stand. This is also the first time Strands runs on Lambda.
- **The English sentences, in a deploy of its own:** `Translator=model`, only when you decide to. Her words go to Groq (at most 6 requests after Finish for one recipe, and at most 6 after an answer that changes a step). `TranslatorModel` and `AgentModel` have the same default, so with both on they share one daily 100. Success: `META.translate_status` is `ok` or `partly`. The pass rate is in the translate function's log line: `by_model` out of `steps`. With `unavailable` every step keeps the English that code made.
- **Roll back** (free, any time): set `Translator=rules`, `Agent=rules`, `Labeller=rules` (and `Joiner=rules` if you changed it) back in `samconfig.toml` and run `sam deploy --no-execute-changeset` again.
- **If it fails:** `aws logs tail /aws/lambda/<LabelFunction name> --since 10m` and look for `ModelUnavailable` or an SSM `AccessDenied` or `kms:Decrypt`; the second means step 1c.

## Step 10. Phone checks (P5 and the S09 list; STOP: MONEY for the recording)

Use the dev build from step 4 on your phone (`<SiteUrl>` over HTTPS). P7 (AR) is separate and needs no deploy: `docs/p7-checklist.md`.

> **STOP: MONEY.** The P5 recording is 10 minutes of Transcribe, about **$0.06**. The other checks use files you already have or short recordings (a minute or two each, about $0.01). Reply "go" to run.

Check each and write down pass or fail with the phone model:
1. **P5:** record 10 minutes with the screen kept on (wake lock); the part uploads while you talk.
2. Screen lock and app in the background mid-upload; it resumes or the resume card ("Continue / Finish with this / Discard") appears.
3. Slow uplink (Chrome DevTools throttling is not the phone; use a weak signal) and airplane mode in the middle of a chunk, then a reload.
4. Pick the same file again (the engine must not double-upload).
5. The `ETag` is readable from CloudFront origin (S3 CORS exposes it): a successful multipart `complete` proves it.
6. Finish tapped from a hidden tab, then again on the next visit (S09 note, 2026-12-19).
- **Closes:** S09 tasks 1, 2, 4 `Left:` (phone run, real upload through CloudFront to S3, resume card), issues 11, 28 and 30; `Needs AWS` item 6 and prerequisite P5.
- **Then, required: STOP: SWAP, do step 4c now.**
- **If one fails:** note the phone, Chrome version and what the page showed. Do not retry past once; send it to Claude. These are all free to read: `aws logs tail` on the api function.

## Step 11. Wrap-up (free)

1. Confirm step 4c was done after steps 6, 7 and 10 (the two check lines in 4c). The site must be the normal build before you stop for the day.
2. Check spend: `aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-31 --granularity MONTHLY --metrics UnblendedCost` (Cost Explorer may lag a day), and that the Budgets alerts emailed nothing.
3. Send Claude: the pass or fail of each step, recipe ids, the model you chose, and anything odd. Claude then updates `PROJECT_CONTEXT.md`, `tasks/S01.md`, `S06.md`, `S09.md`, `S10.md` and `TASK.md`, and marks tasks `[x]` only for what a step above actually showed. You commit; Claude never does.

## What each step closes, in one table

| Step | Cost | Closes |
| --- | --- | --- |
| 0 | none | Confidence in the code being deployed |
| 1 | none | S01 pre-flight; CloudFront stands or the fallback is chosen; SSM key and `kms:Decrypt` answered (`Needs AWS` 2) |
| 2 | none | `Needs AWS` 1; S10 deploy; S01 deploy |
| 3 | none | API live with the new routes |
| 4 | none | Site on CloudFront; `build_web.py --api-url` wired (`Needs AWS` 6, first half) |
| 5 | about $0.004 | The part pipeline on the new stack; issue 35 (part) |
| 6 | about $0.072 | `Needs AWS` 4; S09 split run; S10 live run to `review`; the page on the real API |
| 7 | about $0.004 | `Needs AWS` 5: retry, leave out, Finish, discard |
| 8 | $0; Groq 12 requests | `Needs AWS` 3 (comparison); issue 38; S06 model eval |
| 9 | about $0.004; Groq a few requests | The model on in the pipeline; S06 and S10 model tasks |
| 10 | about $0.06 to $0.08 | P5; S09 phone checks; `Needs AWS` 6 (second half) |
| 11 | none | Cleanup, spend check, handover |

## Not covered here (on purpose)
- **P7 (AR on the phone):** `docs/p7-checklist.md`, no deploy needed; it gates S17.
- **The Hindi of the finish screens** (issue 42) and the answer key (issue 38): your reading, not a command.
- **Stale test data:** old test recipes in DynamoDB (issue 12) are left alone.
