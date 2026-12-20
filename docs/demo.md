# Demo script

**Not rehearsed.** Nothing built after S09 is deployed, so this has not run once. S18 needs it to run twice in a row cleanly.

## What blocks it

| Step | Blocker |
| --- | --- |
| All | Deploy (`docs/deploy-runbook.md` steps 0 to 4) |
| Measure with AR | The AR capture page (S17 gate 2) is not built. It waits for P7. Use weighing instead |
| Know her from her hand | P6 photos, to check the palm limits on a real hand |
| Answer and publish | **The review screen and the Publish button are not built** (S12b). The API routes are |

## Before the day

1. Set up two katoris on the setup page. For the one used in the demo, weigh one katori of its food (flour or rice) once.
2. Record the demo recipe (P8): about 10 minutes, video, with "sunehra hone tak", one salt amount, and the same katori used for three ingredients. Hold the katori by the rim, thumb and little finger, face-on once.
3. Process it the day before, so the stage has a finished draft to fall back on. About $0.06 of Transcribe each run.

## On stage (about 4 minutes)

1. **Her kitchen.** Show the setup page: her two katoris, her names, the weighed one.
2. **Her voice.** Show the draft. Pick one amount such as "paune do katori": "1 3/4 katori", with her words beside it.
3. **Which katori.** Show the line the app linked from her hand, or the question with her clip if it was not sure. A sure match links the katori but never gives grams by itself.
4. **One answer, three lines.** Answer which katori. The three lines that use it update together. Grams appear only where the range is narrow enough; otherwise the card says to weigh one katori of that food.
5. **The checker.** Show the planted-error test passing, then the card check that publish runs.
6. **Publish.** Open the recipe page and cook mode. Play "Watch how she did it".

## If something fails

| Failure | Do this |
| --- | --- |
| Network or AWS | Open the recipe page with the fixtures in `web/fixtures/`, and say it is sample data |
| Transcribe slow | Switch to the draft processed the day before |
| Palm ratio refuses | Show the question it asks. Refusing is the designed behaviour |
| A model is rate limited | Keep the models off. The rules run alone and questions cover the rest |
