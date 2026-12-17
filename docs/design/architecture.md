# Andaaz Se: architecture on a $5 budget

Dec 14, 2026 · @Shubam · corrected Dec 16, 2026

**This doc wins on infrastructure, budget and build order.** "Andaaz Se: measuring design" wins on product logic. Where the two used to disagree, both now say the same thing.

**Changes in this version (required fixes only)**

- S3 cannot start Step Functions directly; uploads go S3 → EventBridge → Step Functions.
- CORS does not identify the recipe's owner; every write now carries a per-recipe edit token.
- Finish now has a trigger for when it is tapped before the last part is done, with a guard against starting twice.
- Her answers at review start a short agent run (this doc used to say they only update data; the measuring doc said the agent applies them).
- `LINE#` items now hold the labeller's segment types, and numbered sort keys are zero-padded so they sort correctly.
- Uploads have the same 60-minute cap as recordings.
- Reserved concurrency needs a Lambda limit above the 100 that must stay unreserved; check the account's limit first.
- The Nova Micro price link points at a different model's page.

## Summary and constraints

Andaaz Se runs as a serverless, event-driven pipeline in AWS Mumbai (ap-south-1). Nothing runs while nobody is cooking, so the $5 pays only for minutes of speech and a handful of model calls. Every other service stays inside its always-free allowance.

| Constraint | What it means for the design |
| --- | --- |
| $5 total | Pay-per-use only. No servers, database instances or NAT gateways. Transcribe is the main cost, so tests use short recordings |
| 4 days, solo | Managed services only, one AWS SAM template, few moving parts |
| AWS must be used and shown | Transcribe, Bedrock (Nova models, a Strands agent) and Step Functions are visible in the demo |
| A website, Android Chrome first, nothing to install | A static site plus browser features: the recorder, WebXR and OpenCV.js |
| Her words are exact; nothing is invented | A plain-code checker sits between every AI step and the stored recipe |
| Hindi and Hinglish speech | Transcribe batch in hi-IN with a custom word list for amounts |
| Recording in 10-minute parts | Each part is processed while she cooks the next one; one joining pass after Finish |

Mumbai keeps recordings in India and offers both pieces the pipeline depends on: Transcribe batch for hi-IN, and the Nova models through the Asia Pacific cross-Region inference profile ([AWS](https://aws.amazon.com/about-aws/whats-new/2025/02/amazon-nova-understanding-models-europe-asia-pacific)). Check Bedrock model access in the Mumbai console before 17 December.

## Architecture

*Diagram: Nothing runs until she cooks: each part flows through one serverless pipeline (architecture · 4 layers, per-part and finish pipelines)*

The browser records or uploads parts straight to S3, always in order. Each upload starts a Step Functions run for that part, so transcription, labelling and clip cutting happen while she is still cooking. Finish starts the second run: one joining pass over all parts, the agent (phases, steps, questions), and the phase loops and reference pictures. Her answers at review start a short agent run that changes data only; nothing is re-cut.

## Components

| Job | Service | Why this one |
| --- | --- | --- |
| Website | S3 + CloudFront | CloudFront's always-free allowance is 1 TB out and 10 million requests a month ([AWS](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go)) |
| API | Lambda function URLs, plus a per-recipe edit token checked in code (see Guardrails) | No charge beyond the Lambda call itself ([AWS](https://aws.amazon.com/about-aws/whats-new/2022/04/aws-lambda-function-urls-built-in-https-endpoints)). API Gateway's free calls last only 12 months and only for some accounts ([AWS Builder Center](https://builder.aws.com/content/3Kkt4kNiDSUnO3n6db2weSNubzE/the-dollar0-aws-account-in-2026-free-plan-credits-guardrails)) |
| Sign-in (optional) | Cognito, Essentials tier | 10,000 monthly users free, with no end date ([AWS](https://aws.amazon.com/cognito/pricing)). A recipe link without sign-in is enough for the demo |
| Uploads | S3 presigned multipart uploads | The phone sends each part straight to S3; nothing passes through a server |
| Upload events | S3 → EventBridge rule → Step Functions | S3 notifications can go only to SNS, SQS, Lambda or EventBridge, so EventBridge starts the state machine. Turn on EventBridge notifications for the bucket; the rule matches Object Created under `raw/` only |
| Orchestration | Step Functions, Standard workflows | 4,000 state transitions a month free, for every account ([AWS](https://aws.amazon.com/step-functions/pricing)). The run graph is a good thing to show judges |
| Audio, clips, phase loops | Lambda with ffmpeg | Pulls audio, cuts frames and clips at labelled moments, and makes one 4–8 second muted loop per phase. Each is cut once |
| Speech to text | Transcribe batch, hi-IN, custom word list | Custom vocabularies have been shown to help Hindi-English speech ([AWS blog](https://aws.amazon.com/blogs/machine-learning/improve-transcription-accuracy-of-customer-agent-calls-with-custom-vocabulary-in-amazon-transcribe)) |
| Labeller and join pass | Bedrock Converse, Nova Micro, structured output | Cheapest text model; returns labels that point at word positions, never retyped text |
| Checker | Plain Python in Lambda | Nothing invented, nothing dropped, heard right; no AI involved |
| Agent | Strands Agents in Lambda, Nova Lite | Decides which katori and which pan, picks frames, writes questions; Nova Lite reads images |
| Palm ratio | MediaPipe Hand Landmarker in a Lambda container image | Runs on the frames before each pour; called by the agent as a tool |
| Utensil size | WebXR + OpenCV.js in the browser | Measured on her phone during setup; only the result is sent |
| Data | DynamoDB, provisioned 5 read / 5 write | The always-free allowance covers provisioned capacity only, not on-demand ([AWS Builder Center](https://builder.aws.com/content/3KlSd7COLOAukLb2mPBFp3zN2dI/design-dynamodb-to-stay-in-the-always-free-tier)) |
| Video playback | CloudFront in front of the media bucket | Phase loops, pictures and her original clips stream through the same free allowance |
| Deploy | AWS SAM, one template | Rebuild everything in one command; judges can read it |
| Watching | CloudWatch logs, AWS Budgets | Alerts before money is spent (see Guardrails) |

## End-to-end flow

**1. Utensil setup (first time only).** The browser measures each measuring utensil with WebXR and OpenCV.js, then sends the photo to S3 and the result (type, her name, group, size range) to the API, which writes it to DynamoDB.

**2. Recording a part.** Chrome's built-in recorder saves video at a set quality (for example 720p WebM). When the part ends, the browser asks the API for a presigned link and uploads the part straight to `raw/{recipe}/part-{n}.webm`.

**3. Part pipeline (runs while she cooks the next part).** The finished upload sends an Object Created event to EventBridge, whose rule starts a Step Functions run for that part:

1. Audio Lambda: ffmpeg copies the audio track out.
2. Transcribe batch job in hi-IN with the custom word list. Step Functions waits and checks the job every 20 seconds.
3. Labeller Lambda: one Nova Micro call returns labels that point at word positions.
4. Checker Lambda: plain-code checks; anything doubtful is marked, never guessed.
5. Clips Lambda: ffmpeg cuts candidate frames and a short clip at every labelled moment.
6. The part is marked done in DynamoDB. If Finish was already tapped and this was the last part, this step starts the finish run (see below).

**4. Finish pipeline.** Finish can be tapped before the last part is processed, so the finish run starts at the later of two moments: Finish is tapped, or the last part is marked done. Both the API and step 6 above try to start it, each only through a DynamoDB conditional update that moves `META.status` from `recording` to `processing`. Whichever succeeds starts the run; the other does nothing, so it never starts twice.

1. Join pass (Nova Micro): reads all parts on one timeline and links cues, pans and "pehle daalna tha" across parts.
2. Checker again, on the joined recipe.
3. Agent (Strands + Nova Lite) with tools: palm ratio, compare frames, assign vessel, set phase, make steps, write question. It saves its questions to DynamoDB and ends its run; a Lambda cannot wait for her.
4. Loops Lambda: ffmpeg cuts one 4–8 second muted loop per phase and saves the chosen reference pictures, once.
5. Status becomes "review".

**5. Review.** The page checks the recipe's status every few seconds, then shows the draft with the marked items as questions. Her answers go to the API, which saves them and starts a short agent run that applies them, runs the checker and updates the status; the card updates in seconds. Loops and pictures are not re-cut.

**6. Publish and learner view.** The recipe becomes public. The learner page loads the recipe JSON, the phase loops and the reference pictures through CloudFront. The loop on top changes with the phase she is on, and "Watch how she did it" plays her original clip from just before the done moment, with sound. There is no trimmed or joined video.

**7. Discard.** The API deletes the recipe's S3 prefix and DynamoDB items. An S3 lifecycle rule removes anything unfinished after 7 days.

**Uploaded videos** take the same route, up to 60 minutes (the same cap as recordings), with two options. All at once: the Audio Lambda cuts the audio into 5–10 minute pieces at pauses, and a Step Functions Map state processes the pieces side by side. In parts: she uploads them in a fixed order, the app numbers them, and there is no reordering; each part runs the part pipeline like a recorded one.

## Data model

**One DynamoDB table**, items grouped by a partition key and a sort key:

| Partition key | Sort key | Holds |
| --- | --- | --- |
| `COOK#{id}` | `PROFILE` | Name, language, settings |
| `COOK#{id}` | `UTENSIL#{id}` | Type, her name, group, size range, setup photo key, palm-ratio range |
| `COOK#{id}` | `DICT#{word}` | Her word and what it links to (a utensil, a fill level, a meaning) |
| `RECIPE#{id}` | `META` | Status (recording, processing, review, published), finish requested or not, cook, servings, edited or not, hash of the edit token |
| `RECIPE#{id}` | `PART#{nn}` | S3 key, status, start offset, transcript key |
| `RECIPE#{id}` | `LINE#{nnnn}` | Segment type from the labeller (ingredient and amount, step, done-when cue, texture target, correction, meanwhile prep, not about the recipe), cue sense, time tag, vessel event (add, transfer, prep, none), ingredient, her amount words, variable, vessel, phase, word positions, times, flags |
| `RECIPE#{id}` | `VESSEL#{A}` | Identity, role, contents, deciding signals |
| `RECIPE#{id}` | `QUESTION#{nn}` | Kind, context (clip, best guess, what changes), her answer |
| `RECIPE#{id}` | `CLIP#{nnn}` | Start, end, chosen frame, phase, kind (phase loop, reference picture, her original) |

Numbers in sort keys are zero-padded (`LINE#0002`, not `LINE#2`), because DynamoDB sorts keys as text and `LINE#10` would otherwise come before `LINE#2`.

One secondary index lists a cook's recipes (`COOK#{id}`, sorted by date). Keep the table at 5 read and 5 write units and the index at 2 and 2, inside the free allowance of 25 each.

**One S3 media bucket**, by prefix:

| Prefix | Holds | Kept |
| --- | --- | --- |
| `raw/{recipe}/` | Recorded parts or the uploaded video | 7 days |
| `audio/{recipe}/` | Extracted audio per part | 7 days |
| `stages/{recipe}/` | Transcribe JSON, labels, checker report: every stage's output, for debugging | 7 days |
| `frames/{recipe}/` | Candidate frames per moment | 7 days |
| `clips/{recipe}/` | Her original clips for "Watch how she did it" | Kept |
| `out/{recipe}/` | Phase loops, reference pictures and the published recipe JSON | Kept |
| `utensils/{cook}/` | Setup photos | Kept |

Saving every stage's output to `stages/` lets you re-run one step without re-running Transcribe, which saves both time and money while debugging.

## Cost

**Prices checked** (US East figures where the pages did not show Mumbai; check Mumbai in the console):

| Service | Price | Source |
| --- | --- | --- |
| Transcribe batch | $0.006 a minute of audio | [AWS pricing page example](https://aws.amazon.com/transcribe/pricing/) |
| Nova Micro | $0.035 in / $0.14 out per million tokens (unverified: the linked page is for Nova 2 Lite, a different model; check the Bedrock pricing page) | [Price tracker](https://www.getmaxim.ai/bifrost/llm-cost-calculator/model/nova-2-lite.md) (secondary, wrong model) |
| Nova Lite | $0.06 in / $0.24 out per million tokens; the APAC profile lists $0.063 / $0.252 | [Price tracker](https://www.getmaxim.ai/bifrost/llm-cost-calculator/model/nova-lite.md) (secondary) |
| Lambda | 1 million requests and 400,000 GB-seconds a month free | [AWS](https://aws.amazon.com/lambda/pricing/) |
| Step Functions | 4,000 transitions a month free, then $0.000025 each | [AWS](https://aws.amazon.com/step-functions/pricing) |
| CloudFront | 1 TB out and 10 million requests a month free | [AWS](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go) |
| DynamoDB | 25 GB, 25 read and 25 write units free (provisioned only) | [AWS Builder Center](https://builder.aws.com/content/3KlSd7COLOAukLb2mPBFp3zN2dI/design-dynamodb-to-stay-in-the-always-free-tier) |

**Per recipe (estimates from those prices):**

|  | 10-minute recipe | 40-minute recipe |
| --- | --- | --- |
| Transcribe | $0.06 | $0.24 |
| Bedrock (labeller, join pass, agent with about 50–200 frames) | About $0.01 | About $0.03–0.05 |
| Lambda, Step Functions, DynamoDB, CloudFront | $0, inside the free allowances | $0, inside the free allowances |
| S3 storage for a week | Under $0.01 | About $0.01 |
| **Total** | **About $0.07–0.08** | **About $0.30–0.35** |

**The $5 plan:**

| Use | Amount | Cost (estimate) |
| --- | --- | --- |
| Development tests | About 40 short recordings of 5 minutes | About $1.60 |
| Full-length tests | 3 recordings of 40 minutes | About $1.00 |
| Demo rehearsals | 5 recordings of 10 minutes | About $0.40 |
| Re-runs and mistakes | Buffer | About $1.00 |
| **Total** |  | **About $4, leaving $1 headroom** |

**What would break the budget:** transcribing the same file again while debugging (re-use `stages/` instead), using Claude models for frame picking instead of Nova Lite, a Lambda placed inside a VPC that then needs a NAT gateway, or raw videos piling up without the lifecycle rule.

## Guardrails

**Budget**

- AWS Budgets alerts at $1, $3 and $4.50 of actual spend, plus one on forecast spend. Look at Cost Explorer once a day during the hackathon.
- Nothing billed by the hour: no EC2, RDS, SageMaker endpoints, OpenSearch or NAT gateways, and no Lambda inside a VPC.
- The API refuses recordings and uploads over 60 minutes and limits each cook to a set number of minutes a day, so one mistake cannot run up Transcribe.
- Costly functions get a small reserved concurrency (for example 2–5), and Step Functions retries stop after 2, so a loop cannot run away. Lambda always keeps 100 executions unreserved, so reserved concurrency only deploys if the account's limit is well above 100. New accounts can start much lower (10 has been reported); check with `aws lambda get-account-settings` and ask for an increase, or deploy without reserved concurrency until it arrives.
- Every Bedrock call sets a maximum number of output tokens.
- CloudWatch log groups keep 7 days.

**Security and privacy**

- The media bucket is private, with public access blocked. Playback goes through CloudFront with origin access control; uploads and downloads use presigned links that expire in 15 minutes.
- No AWS keys in the browser. Each Lambda has its own IAM role with only the permissions it needs.
- Edit token: creating a recipe returns a long random token once. The browser keeps it and sends it with every write (upload links, Finish, answers, Publish, Discard); DynamoDB stores only its hash, and each function checks it before acting. Without sign-in, this is what "the recipe's owner" means; with Cognito, the signed-in cook replaces it. Reading a published recipe needs no token.
- CORS is set to the site's own domain, but it only controls what a browser may read; it does not stop direct calls to the function URLs. The edit token does. Recipe IDs are random and unguessable.
- Recordings stay in the Mumbai Region. Discard deletes everything at once; unfinished and raw files are removed by the 7-day lifecycle rule.

**Correctness**

- Every AI step returns structured output against a fixed schema, and the plain-code checker runs before anything is stored as part of the recipe.
- The agent's tools can mark, link and ask; none of them can change her words.

## Build order and fallbacks

**Before 17 December (no project code):** set up the AWS account and budget alerts, confirm Bedrock access to Nova Micro and Nova Lite in Mumbai, check the Lambda concurrency limit (and ask for an increase if it is low), run one hi-IN job by hand in the Transcribe console, and do the three phone tests: a 10-minute recording in Chrome, the palm-ratio photos, and AR accuracy.

| Day | Build | Model in Claude Code |
| --- | --- | --- |
| 1 | SAM template, buckets, presigned upload, part pipeline (audio, Transcribe, labeller, checker), `stages/` outputs, a plain recipe page. Time one real run | Sonnet for AWS; Opus for the labeller and checker |
| 2 | In-app recording in parts, finish pipeline and join pass, review screen, agent basics (questions, vessels, phases), misheard-amount checks | Opus for the agent and review logic |
| 3 | Palm ratio (MediaPipe container), frames, phase loops and the recipe card (steps, timers, "Watch how she did it", cook mode). AR setup last, half a day at most | Opus for palm ratio and AR; Sonnet for UI |
| 4 | No new features: fixes, demo recordings, write-up listing the AI tools used | Either |

| If this fails | Fall back to |
| --- | --- |
| Recording in the app stops or crashes on the phone | Upload after cooking, with the server splitting the video |
| AR is not working by the end of its half day | Setup keeps photos, names and groups; sizes come from her hand in the video |
| MediaPipe is too heavy for Lambda | Ask her which katori, with context; keep palm ratio for the demo clip only |
| Strands Agents gives trouble | A plain Bedrock Converse tool-use loop with the same tools |
| Step Functions takes too long to wire up | S3 events and EventBridge calling the Lambdas in a chain |
| Transcribe is slow per part | Shorter parts (5 minutes) so the last one finishes sooner |

## Deliberately not used

| Not used | Why |
| --- | --- |
| API Gateway | Free calls only for 12 months and only for some accounts; function URLs cost nothing extra |
| Transcribe streaming | Live transcription was ruled out; streaming is priced at $0.01 a minute against $0.006 for batch ([AWS pricing page example](https://aws.amazon.com/transcribe/pricing/)) |
| Transcribe's new synchronous API | Fast, but Hindi is not among its languages |
| Self-hosted Whisper on SageMaker or EC2 | Billed by the hour and needs a GPU; Transcribe is pay per minute |
| EC2 or ECS Fargate | Nothing needs to run longer than Lambda's 15 minutes, because parts are at most about 12 minutes |
| MediaConvert | Short cuts and loops are simple ffmpeg jobs in Lambda |
| Claude models for every step | Better reasoning, but several times the price of Nova; keep them for later if the labeller needs them |
| Bedrock Agents (managed) | More setup and less control than a Strands agent in your own Lambda, whose code judges can read |
| Rekognition | Packet reading was dropped; nothing else needs it |
| OpenSearch or a vector database | No search or retrieval step in the product |
| Groq or other non-AWS model APIs | Weakens "built on AWS" and sends her voice data outside AWS |

## Sources

- [Amazon Transcribe pricing (AWS)](https://aws.amazon.com/transcribe/pricing/)
- [Amazon Transcribe quotas: 4 hours and 2 GB per batch file (AWS)](https://docs.aws.amazon.com/general/latest/gr/transcribe.html)
- [Custom vocabulary for Hindi-English transcripts (AWS blog)](https://aws.amazon.com/blogs/machine-learning/improve-transcription-accuracy-of-customer-agent-calls-with-custom-vocabulary-in-amazon-transcribe)
- [Amazon Transcribe synchronous API and its languages (AWS blog)](https://aws.amazon.com/blogs/machine-learning/get-transcripts-in-seconds-with-the-new-amazon-transcribe-synchronous-api/)
- [Nova models in Asia Pacific, including Mumbai (AWS)](https://aws.amazon.com/about-aws/whats-new/2025/02/amazon-nova-understanding-models-europe-asia-pacific)
- [Nova Lite price (price tracker, secondary)](https://www.getmaxim.ai/bifrost/llm-cost-calculator/model/nova-lite.md)
- [Nova Micro price (price tracker, secondary; this page is for Nova 2 Lite, so replace it)](https://www.getmaxim.ai/bifrost/llm-cost-calculator/model/nova-2-lite.md)
- [Amazon S3 event notification destinations (AWS)](https://docs.aws.amazon.com/AmazonS3/latest/userguide/notification-how-to-event-types-and-destinations.html)
- [Starting Step Functions from S3 events through EventBridge (AWS)](https://docs.aws.amazon.com/step-functions/latest/dg/tutorial-cloudwatch-events-s3.html)
- [Lambda reserved concurrency keeps 100 unreserved (AWS)](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)
- [AWS Lambda pricing and free tier (AWS)](https://aws.amazon.com/lambda/pricing/)
- [AWS Lambda quotas: 15-minute timeout, up to 10 GB of /tmp (AWS)](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)
- [Lambda function URLs at no extra cost (AWS)](https://aws.amazon.com/about-aws/whats-new/2022/04/aws-lambda-function-urls-built-in-https-endpoints)
- [AWS Step Functions pricing (AWS)](https://aws.amazon.com/step-functions/pricing)
- [Amazon CloudFront pay-as-you-go free allowance (AWS)](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go)
- [DynamoDB always-free covers provisioned capacity only (AWS Builder Center)](https://builder.aws.com/content/3KlSd7COLOAukLb2mPBFp3zN2dI/design-dynamodb-to-stay-in-the-always-free-tier)
- [Amazon Cognito pricing (AWS)](https://aws.amazon.com/cognito/pricing)
- [AWS free plan, credits and API Gateway's 12-month offer (AWS Builder Center)](https://builder.aws.com/content/3Kkt4kNiDSUnO3n6db2weSNubzE/the-dollar0-aws-account-in-2026-free-plan-credits-guardrails)

All costs and timings in this doc are estimates built on these prices; measure the real ones on day 1.
