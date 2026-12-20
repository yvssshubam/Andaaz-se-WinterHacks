# Andaaz Se

A home cook talks while cooking, in Hindi or Hinglish. Andaaz Se turns that recording into an English recipe card that another person can cook, with her amounts in her own units and her own words one tap away. It runs in Android Chrome with nothing to install.

State on 2026-12-20: the recording and transcription pipeline has run live. Everything after it (finish pipeline, agent, review API, frames and clips, recipe card, palm ratio) is built and tested on the laptop, and is not yet deployed. `docs/test-results.md` says which claims are proved.

## What it claims

| Claim | Proved so far |
| --- | --- |
| Her amounts are kept in her units, including Hindi fractions, corrections and words that are not amounts | On test sentences and two live recordings. The rule labeller still leaves many informal lines unplaced (107 of 156 lines in the first 6 minute run). Unplaced lines are listed, not dropped |
| Nothing is invented, and a plain-code checker catches planted errors | Every planted error in the suite is caught. It cannot catch a plausible but wrong label |
| Unknown sizes stay unknown. No standard katori, no typical hand | Enforced in code and tests |
| Her utensils are sized with no coin or reference object | By one weighing or her own words. AR sizing is not built past its geometry |
| Her hand says which katori she used | On made-up hands only |
| Her own video shows what each stage looks like | Frame picking is built and tested on fixtures, not on a real clip |

## Honest limits

- No app can learn the size of her katori from her voice. It comes from weighing, her answer, her words, or AR.
- Every size and every gram figure is a range. Grams show only when the range is narrow. An AR size alone is too wide for that.
- Pinches, handfuls and counts stay as said.
- Transcribe can turn a fraction into a whole number that looks normal, and nothing would notice.
- An uploaded recording with no video has no clips of her, so unclear amounts show her words only.
- Recordings are stored in AWS Sydney. With a model turned on, her transcribed words (never audio or video) go to Groq outside it. Models are off by default.
- The Hindi word tables have not had a native speaker's full review.

## How it is built

AWS Sydney, one SAM template: S3 and CloudFront, Lambda function URLs, DynamoDB, Step Functions, Amazon Transcribe (`hi-IN`, custom vocabulary). Budget alerts at $5, $10 and $15.

## AI tools used

| Tool | Used for |
| --- | --- |
| Claude Code (Claude Opus and Sonnet) | Planning, code and tests |
| Amazon Transcribe | Her speech to text |
| Groq models (off by default) | Labelling the lines the rules leave, joining parts, step sentences, the agent (`openai/gpt-oss-120b`), frame comparison (off) |
| Strands Agents | The agent's tool loop |
| MediaPipe Hand Landmarker 0.10.21 | Hand points for the palm ratio |
| OpenCV | Rim finding, and AR geometry in the browser (not yet live) |

Bedrock, which the design documents name, is not used.

## Feasibility checks

- `hi-IN` Transcribe in Sydney on a real clip: mean confidence 0.853.
- A 42 second recording went from upload to checked lines in about 34 seconds, for about $0.004.
- AR: a flat two-tap measure of a book was within 1.1 mm. The other phone checks are not done.
