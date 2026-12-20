# Test plan results (S18, 2026-12-20)

One row for every test in `docs/design/measuring-design.md`, "Test plan".

- **Passed:** the pass condition was met.
- **Local only:** the logic passed on fixtures or made-up data. The pass condition asks for a real phone, recording or model, which has not happened.
- **Not run:** nothing to report yet. The last column says what it needs.

No AWS call, Groq call, deploy or upload was made in S18.

## Before the build (phone checks)

| Test | Result | What is known, or what it needs |
| --- | --- | --- |
| Google Play Services for AR installs | Not run | P7 |
| WebXR hit-test sample steady at 20 to 30 cm | Not run | P7 |
| Ruler accuracy on a box and a tumbler | Partial | Two-tap on a book read 171.1 mm for 170 mm. Box corners and a round container read high from tapping points off the table. 5 readings and the tumbler still to send |
| Tilt band easy to hold | Not run | P7 |
| No install prompt on a phone without ARCore | Not run | P7 |

## Recording pipeline

| Test | Result | What is known, or what it needs |
| --- | --- | --- |
| Labeller, 30 sentences | Passed (rules) | S18: 27 right, 0 wrong, 3 abstained, 0 invented. The sentences still need a native Hindi check. Model labeller not scored (Groq) |
| Checker, planted errors | Passed | `test_planted_errors.py`, part of the full suite |
| Out of order | Local only | `test_timeline.py`, `test_second_opinion.py`. The 5 to 6 phrasings each on real speech are not run |
| Sensitive amounts | Local only | `test_sensitive.py`. Seen live once on the pulao (hing flagged) |
| Upload, 10 minute recipe timed | Not run | Runbook step 6. Short runs: 33 to 54 s for a clip under a minute |
| Frame cutting on a real portrait video | Not run | Runbook, a real clip with "sunehra hone tak". No ffmpeg on this laptop |
| Agent frame choice, 5 cue moments | Not run | `Vision` is off by the user's decision (frames stay in AWS), so code picks the sharpest frame |
| Misheard amounts, with and without the word list | Local only | `test_misheard.py`, including the "der" time phrases. The with and without comparison needs Transcribe |
| Cook's tips, 5 drafts | Local only | Limits enforced by `test_question_plan.py`. The real agent model is not run |
| Utensil setup on two phones | Not run | Deploy, then a phone run. The AR button is not built |
| Recording in parts, 30 minutes | Not run | Deploy and a phone (runbook steps 7 and 10) |
| Card after review | Local only | `test_review_publish.py`, `test_answer_route.py`. The review screen is not built |
| Pans, four recordings | Local only | `test_vessels.py`, `test_pan_video.py`. No real recording of the four dishes |

## Measuring utensils

| Test | Result | What is known, or what it needs |
| --- | --- | --- |
| Shape, 8 to 10 real katoris | Not run | S17 is paused at gate 1 until P7. Geometry tested on made-up katoris only |
| AR size, 3 katoris | Not run | S17 live capture. Also open issue 15: an AR size alone is too wide to show grams |
| Hand as ruler, 3 katoris | Not run | P6 photos |
| Angle guide, 3 people | Not run | S17 live capture |

## Palm ratio

T1 to T10 need the P6 photos (`docs/p6-checklist.md`). None has run on a real hand.

Made-up hands, run again in S18 (`tests/eval/`):

- `palm_identify_run.py`: 0 wrong picks of a katori in her set. Two katoris 10% or less apart are never told apart, so she is asked.
- A katori she never set up, 20% to 5% different from one of hers, was taken for one of hers in up to 8% of videos. Such a link gives no grams (open issue 49).
- `palm_synthetic_run.py`: 613 of 2250 cases sized, 0 ranges missing the true width. With the hand model three times worse than allowed for, 3 of 500 missed.
- `tests/palm` (rim finder) not run in S18: OpenCV is not installed in `.venv`. Its last result (S14) was 20 passed, 2 skipped.

## Budget audit

Checked in `template.yaml` only:

| Item | Result |
| --- | --- |
| Nothing billed by the hour (no EC2, RDS, NAT, SageMaker, OpenSearch, VPC) | Passed |
| 7 day log groups, one for each of the 15 functions | Passed |
| 7 day expiry on `raw/`, `audio/`, `stages/`, `frames/`; unfinished uploads aborted after 1 day | Passed |
| DynamoDB provisioned 5 and 5, index 2 and 2 | Passed |
| Step Functions retries stop after 2 | Passed |
| Alerts at $5, $10, $15 actual and $15 forecast | **Fixed in S18:** credits were counted, so no alert would have fired while the credits lasted |

Not checked (your account, after deploy): the month's spend, the alerts arriving, the live lifecycle rule. **The month's AWS spend is not recorded.** To record it, open Billing in the AWS console and read, for December 2026:

1. Bills: the total, and the credits applied. Note both.
2. Budgets: `andaaz-se-monthly` exists, its actual amount is not reduced by credits, and the email address is yours.
3. S3, media bucket, Management: the five lifecycle rules are enabled.

The budget only sends alerts. Check that the pause at $20 is set up in your account, as nothing in this template pauses anything.
