# Andaaz Se: measuring design (consolidated)

Dec 14, 2026 · @Shubam

Andaaz Se keeps the cook's original measurements exactly and never guesses. Grams are an upgrade and always approximate: from an AR capture of her utensils when she sets up her kitchen, or from her hand in her cooking videos measured against a katori whose size is already known. This doc replaces "Andaaz Se: solving the measuring problem" and fixes its outdated and repeated parts.

*Corrected Dec 16, 2026 (required fixes only).* This doc wins on product logic; "Andaaz Se: architecture on a $5 budget" wins on infrastructure, budget and build order, and this doc now matches it: a $5 total budget, uploads starting Step Functions through EventBridge, one labeller call per part plus a join pass, a 60-minute cap on any recording, and AR built last on day 3. It also closes gaps where this doc broke its own rules: no size or range from a typical hand, fill unknown handled for solids and powders, a join pass that cannot change labels, servings scaled only from a stated base, and "thodi der" no longer flagged as a misheard amount.

## The problem

Indian home recipes live in the cook's hands and voice, not on paper. They are passed down by word of mouth and cooked by feel, so it is easier to record them than to measure them ([Central Desi, quoting Nivaala's founder](https://centraldesi.beehiiv.com/p/how-desis-are-preserving-family-recipes)). A video of her cooking holds the whole recipe, but turning it into something another person can cook means someone has to sit with the video, pause it, type out her Hindi and work out her amounts. Most families and small creators have no one to do that (A).

### Who it is for

| Who | What they want | What stops them today |
| --- | --- | --- |
| Families keeping a recipe as an heirloom (a mother's or grandmother's dish) | A recipe the next generation can cook, in her words and with her amounts | Writing it out by hand takes hours, and her "ek katori" or "andaaz se" means nothing to someone without her katori (A) |
| Home cooks who publish (YouTube, Instagram, a blog) | A written recipe card to post with every video | No transcriber or writer; Hindi speech has to be typed out by hand, so the written recipe is often skipped (A) |

Both groups are real and large:

- Families want this: Nivaala records family recipes in the cook's voice and transcribes them into an archive ([Homegrown](https://homegrown.co.in/homegrown-explore/how-the-nivaala-app-is-bridging-the-culinary-traditions-of-the-past-present-future)), and it publishes family cookbooks so heirloom recipes are kept "before it's too late" ([SCMP](https://www.scmp.com/magazines/post-magazine/food-drink/article/3244594/indian-start-helping-preserve-family-heirloom-recipes-its-too-late-enabling-people-publish-them)).
- Home cooks publish: homemakers and amateur cooks are among the creators putting cooking videos on YouTube in India ([Deccan Herald](https://www.deccanherald.com/content/438518/virtual-treat-food-enthusiasts.html)), and the largest Hindi channels make recipes for Hindi-speaking families ([ytubeinfluencers](https://ytubeinfluencers.com/category/indiancooking/country/india/)).

### What Andaaz Se solves

| Gap | Today | With Andaaz Se |
| --- | --- | --- |
| Writing the recipe | Someone watches the video and types it out | She records or uploads; the agent writes the recipe card: phases, steps, timers |
| Her amounts | Lost, or turned into made-up grams | Her words kept exactly; grams shown as a range from her own utensils |
| What "done" looks like | Buried in a long video | A reference picture and a looping clip for each phase, and "Watch how she did it" |
| Mistakes | The writer guesses silently | Doubts are marked and asked, with context |
| Effort for the cook | Typing, or paying someone | Nothing to install; utensil setup once |

Existing tools stop at the transcript: Nivaala transcribes and stores the recipe ([Homegrown](https://homegrown.co.in/homegrown-explore/how-the-nivaala-app-is-bridging-the-culinary-traditions-of-the-past-present-future)), and we found no description of it turning her amounts or her video into a recipe card someone else can cook (A).

### Why measuring is the hard part

A cook's voice carries the amount but not the size of her vessels, so grams cannot come from her words alone. Grams need three things: the amount she said, the size of her vessel, and how heavy that food is per ml. Only the first is in the recording.

| Certain from her words (no guessing) | Unknown from her words |
| --- | --- |
| Hindi number grammar: "paune do" = 1.75, "dedh" = 1.5, "do teen" = 2–3 | How big her katori is |
| Real units: gram, kilo, cup, a packet with a printed weight | How big her spoon is |
| Counts: "do pyaaz" = 2 onions | What her pinch or handful holds |
| Corrections ("sorry, dedh chammach") and words that aren't amounts ("daal do", "ek saath") | How full she filled it, when she doesn't say (level, heaped, half) |
| Ratios between amounts in the same vessel: 2 katori rice to 4 katori water is exactly 1:2 | Which katori she means after a switch ("is katori mein") |

The unknowns are real and large:

- Katoris run from about 100 ml to over 180 ml ([NTRO](https://ntro.it.com/what-is-1-katori-size-understanding-indian-portion-measurements), via the Recording Recipes Today research), and our catalogue's secondary ICMR summary suggests up to about 3×.
- Household teaspoons held 2.5–7.3 ml and tablespoons 6.7–13.4 ml across 25 homes ([Falagas 2010](https://www.eurekalert.org/news-releases/504122)).
- One level tablespoon weighs 5–14 g depending on the ingredient ([Archana's Kitchen chart](https://archanaskitchen.com/w9h), via the research doc).
- No source gives a weight for a chutki or a mutthi; both depend on the cook's hand.

So the design question is not how to guess the katori. It is how to keep everything certain exact, make the few unknowns explicit, and measure her utensils without putting work on her.

## Scope and assumptions

These apply to the whole app and are stated openly in the write-up.

| Assumption | What it means |
| --- | --- |
| A focused recording | The cook records the recipe on purpose, without unrelated conversation or interruptions. Stray lines are labelled "not about the recipe" and go to "We didn't understand" instead of breaking the recipe |
| Record in the app, in 10-minute parts | She records in the app in parts of about 10 minutes, each processed while she cooks the next; existing videos can still be uploaded. Live transcription comes later |
| Hindi and Hinglish | Other languages (Tamil, Telugu and others) come later |
| A website, Android first | Utensil setup uses AR in Chrome on Android. iPhones (even Chrome on iPhone) and budget Android phones without ARCore never see an AR prompt; their katoris are identified from her hand in the video, and sized once one katori's size is known from her answer |
| Grams are optional | The recipe in her own units is the core promise; grams appear only for utensils with a known size |
| Nothing invented | The AI points at her words; code calculates and checks; anything unclear goes back to the cook |

## Chosen approach

*Diagram: Her recipe is always exact; grams join only where a utensil's size is known (whole flow · recording pipeline and size sources)*

Every recording ends in an exact recipe in the cook's own units. Grams join only where a utensil's size is known, and every size is approximate. Sizes come first from the AR capture when she sets up her utensils, then from the palm ratio in her cooking videos; only if both leave doubt is she asked, with context.

1. **Record** in the app in 10-minute parts, or **upload** a video or voice note. The first time, she sets up her utensils before her first part, or while an upload runs (photo with AR, her name, its group). **Transcribe** returns every word with its time.
2. The **labeller** (Bedrock) labels every sentence; the **checker** (plain code) makes sure nothing is invented or dropped.
3. The **agent** works on what needs judgement: which katori, which picture, unclear lines, and a few questions to the cook.
4. The **published recipe** is exact in her units, with grams on lines whose utensil size is known, and her original recording kept alongside.

## Variables for her utensils

Each of her utensils becomes a named unknown, one per vessel, so the recipe is an exact copy of what she meant in her own units.

| Variable | Stands for | Notes |
| --- | --- | --- |
| K1, K2 … | Each katori she uses | A switch ("sorry, is katori mein") creates K2 or asks; it never silently reuses K1 |
| C1, C2 … | Each spoon | "Chota" and "bada" chammach are different variables |
| P | Her pinch (chutki) | Stays a pinch unless someone measures it |
| H | Her handful (mutthi) | Same as P |
| Counts | "Do pyaaz", "ek tamatar" | Stay counts unless someone weighs them |

Each line also keeps her fill words: level, "bhar ke" (heaped), "aadhi" (half). If she says none, the line is marked fill unknown.

**Example: the pulao test clip, stored this way**

| Ingredient | Her words | Stored as |
| --- | --- | --- |
| Rice | paune do katori chawal | 1.75 K1 |
| Ghee | do chammach ghee | 2 C1 |
| Hing | ek chutki hing | 1 P |
| Salt | do chammach… sorry nahi nahi, dedh chammach | 1.5 C1 (2 C1 kept as corrected) |
| Green chilli | do teen hari mirch | 2–3 (count) |

**Every utensil's size is in one of three states, always shown**

| State | Meaning | How it gets there |
| --- | --- | --- |
| Unknown | Default; the recipe stays in her units | Nobody has measured or estimated it |
| Said by the cook | Exact | She said it herself, e.g. "ek katori matlab 200 gram"; saved automatically |
| Approximate | A range, shown in a different colour, never mixed up with a size she stated | The AR capture at utensil setup, the palm ratio in her videos, or her answer when she is asked as a last option |

A utensil can also be "shape known, width unknown" (for example K1 = shape 0.24 ± 0.02) after its shape is captured but before any size source; it still counts as Unknown for grams.

The app never fills a variable on its own with a typical value, and never builds a size range from one either (a typical palm or a typical katori). Across recipes, each K or C variable is linked to one vessel in her kitchen set (see "Identifying the same katori across recipes"). The size belongs to the vessel, so once a vessel is measured or estimated, every recipe linked to it gets grams at once.

**Her personal dictionary** (from Satyam's comment): each cook's words ("ek katori", "choti katori", "thoda namak", "mehroon") map to her own variables and meanings. A common standard may only pre-fill a choice in a review prompt, marked approximate; it is never written into the recipe on its own. Words she explains on the review screen, names she gives her utensils, and confirmed links are saved here. It starts at utensil setup with her name for each utensil and grows from her confirmations; she never fills it in as a list, and she does not have to use its words while cooking.

## From size to grams

Every size is approximate. It comes from the AR capture at utensil setup, from her answer when she is asked, or from her hand in her videos measured against a katori of known size (see "Measuring a utensil"). There is no exact measuring step for the cook.

**From ml to grams**

Volume becomes grams with a published table of weight per ml for each food. This is a property of the food, not a guess about her kitchen, and it does not ask the user to weigh each ingredient.

- 200 ml of water and 200 ml of rice weigh different amounts; atta is about half as heavy as water, salt heavier.
- Powders get a small range, because loose and packed atta differ.
- Fill words adjust the result: a heaped spoon of powder is much more than a level one (assumption: about double; to verify).
- Fill unknown: for solids and powders, the range runs from level to heaped; it never quietly assumes level. Liquids level themselves, so fill does not change their range.

**Two versions, always kept**

The original recipe in her words stays alongside the converted one. Grams appear only on lines whose utensil size is known (always approximate, shown as a range); every other line stays in her units.

## Review prompts

When the app is not sure, it asks the person who knows, with choices, once, and only when it matters. The test pulao clip flagged all 5 lines; without these rules a creator would be faster writing the recipe herself. The agent runs this step (see "The agent").

| Do this | Not this |
| --- | --- |
| Ask a specific question with choices: "Chammach: chota or bada?" | "Correct this line" with a blank box |
| Pre-fill the most likely answer, so one tap confirms | An empty field |
| Ask everything on one screen after upload | Pop-ups one at a time |
| Save the answer to her profile and dictionary; never ask it again | The same question every recipe |
| Block publishing only for risky lines: hing, salt, chilli, sensitive amounts, words with two meanings, corrections | Blocking on every flag |
| Let her skip; the line is published exactly as she said it | Forcing a number |
| Link each question to that moment in the video | Making her rewatch the clip |

**Rules that keep it honest**

- A skipped line stays in her words. "1 chutki hing" is honest; "0.3 g" that nobody confirmed is not.
- Ask the person who knows. A creator can answer; a family member receiving Nani's recipe cannot, so later the question goes back to the cook (for example a voice prompt on WhatsApp).
- Count the prompts. Target 3 or fewer per recipe after her third recipe (hard cap 6). If a creator still gets more, the app is not learning fast enough.

**Questions a viewer would ask (cook's tips)**

Recipe videos collect questions in their comments, such as "how long till golden?". The agent asks the cook the most useful ones before publishing, so the answers are in the recipe from the start.

- The agent reads the draft as a beginner would and lists what is unclear.
- It may only ask fixed kinds of question. New kinds can be added to the list; the agent cannot invent its own.

| Her line | Question to her |
| --- | --- |
| A "tak" cue with no time ("sunehra hone tak") | "How long does this usually take?" |
| "Swad anusar" or "to taste" | "How much do you usually add?" |

- At most 3 per recipe, all skippable. She can answer by voice, and the answer goes through the same pipeline and checks.
- Her answer is shown as a "Cook's tip", separate from what the video showed. If her tip and her recording disagree ("10 minutes" against 6 minutes in her video), both are shown.

## Uploading a recording

New recipes are recorded in the app in 10-minute parts (see "Recording in parts, and what the learner gets"). Upload stays for recordings she already has, or made with another app:

- She can use any recorder she already trusts.
- Old videos work too: creators already have dozens of recipe videos, so the app is useful on day one.
- Useful when kitchen Wi-Fi or battery is unreliable.
- Everything else in this doc (labels, checks, frames, durations) works on a finished recording.

**Audio and video share one path.** Transcribe batch accepts M4A, MP3, MP4, Ogg, WebM and WAV ([AWS](https://docs.aws.amazon.com/transcribe/latest/dg/input.html)), so WhatsApp voice notes (Ogg), iPhone voice memos (M4A) and phone videos all work. Video adds pictures and clips beside cues and amounts, the strongest demo moment, so at least one demo recipe should be a video.

**The flow**

1. Upload page: a video, a voice note or several clips. Two optional questions: "Is this edited?" and "For how many people?". The first time, utensil setup opens while the file uploads, so she waits no longer (see "Setting up her utensils")
2. The browser uploads straight to S3 in parts, with a progress bar, so a bad connection does not restart the whole upload.
3. Processing runs on its own, with a status she can watch: Listening… Understanding… Picking pictures… (Transcribe, the labeller, the checker, then frames and clips).
4. Ready for review: only the questions that need her.
5. Publish: the clean recipe card, with her original recording kept alongside.

A 10-minute recipe should take a few minutes end to end; this is an expectation to time on day 1.

| Case | Handling |
| --- | --- |
| Several clips of one recipe | Uploaded in parts in a fixed order (see "Uploading: two options"); no reordering; no durations across gaps between parts |
| Edited reel with music, or "Is this edited?" = yes | Music hurts speech recognition, so raw recordings are recommended; no "about X min" durations, and more lines may go to review |
| Video forwarded on WhatsApp | Fine for speech; frames are lower quality but usable |
| Very large file | The server pulls out the audio and splits it into 5–10 minute pieces, so the video's size does not hit Transcribe's 2 GB limit. Recordings over 60 minutes are refused (a budget guardrail), though Transcribe itself allows 4 hours |
| Audio only | Same pipeline, no pictures: cue and amount lines are marked "no picture", durations still shown if the recording is raw, and the review screen offers an optional "Add a picture for these steps? (next time you cook)" |
| Not a recipe | The labeller finds no ingredients: "We couldn't find a recipe in this recording" |

## Recording in parts, and what the learner gets

New recipes are recorded in the app in parts of about 10 minutes. Each part is processed while she cooks the next one, so the wait after she finishes stays short whatever the recipe's length. There is no live transcription. A recording made outside the app can also be uploaded, either all at once or in parts in a fixed order.

### Recording in 10-minute parts

1. Before the first part: the two optional questions and, the first time only, utensil setup.
2. She presses Record. A timer shows the time left in this part.
3. At about 9 minutes, a gentle cue: "1 minute left, finish this step". She may run over to finish the step, up to a soft cap of about 12 minutes, so she is never cut off mid-tadka.
4. She taps \[Next part\] or \[Finish\]. Either is one tap.
5. The app records with Chrome's built-in recorder at a set quality (for example 720p), so each part stays far smaller than a raw phone video (estimate; check on a phone). Test before 17 December that a 10-minute part records with the screen kept on.

### Processing while she cooks

- When a part ends, it uploads to S3 while she cooks the next one.
- Each part then goes through the same steps as an upload: audio pulled out, Transcribe batch with the custom word list, labelling, frames and clips for every labelled moment.
- No questions are asked during cooking. Costly steps (the agent's questions, the vision model picking frames) wait until she taps Finish, so a discarded recording wastes only a few cents of transcription.
- After Finish, only the last part is processed, then one joining pass reads all parts on one timeline. Cues, pans and "pehle daalna tha" can cross parts, so labelling never stops at a part's edge. The join pass can only add links between existing labels; it cannot change a label, and a move still needs the second opinion or becomes a question. The checker compares labels before and after the join. Times are kept per part, and no duration is measured across a gap between parts.
- An uploaded long video takes the same route: the server pulls out the audio, cuts it into 5–10 minute pieces at pauses with a few seconds of overlap, and processes the pieces side by side.

### Uploading: two options

| Option | How it works |
| --- | --- |
| Upload all at once | One finished recording. The server pulls out the audio, splits it into 5–10 minute pieces at pauses and processes them side by side |
| Upload in parts, in order | Part 1, then 2, then 3, uploaded as she goes. Each part is processed while she makes the next one, as with recording in the app |

Rules that keep the parts in order:

- The app numbers the parts itself. The only button is "Add part 3", so she never picks a number.
- No reordering: a part's place is fixed when it is added.
- If a new part's recording time is earlier than the previous part's, the app warns her ("This looks older than part 2") instead of accepting it silently.
- A mistake is fixed with "Discard last part" and adding it again, so the order is never broken.

### Input and output

| Input | Format |
| --- | --- |
| New recipe | Video recorded in the app, in parts of about 10 minutes |
| Existing recipe | An uploaded video or voice note (MP4, iPhone MOV, M4A, MP3, Ogg, WebM, WAV), all at once or in parts in order |
| Two optional questions | Taps: "Is this edited?" and "For how many people?" |
| Utensil setup | First time only: photo with AR, her name, its group |
| Review answers | Tap or voice, after Finish |

| Output | What the learner gets |
| --- | --- |
| Phase loop | A short clip (about 4–8 seconds) of the current phase, playing on repeat and muted at the top of the page: her laid-out ingredients for the Ingredients phase, the cooker for Dal, jeera crackling for Tadka. It changes when the learner moves to a step in the next phase |
| Servings | A control that rescales her amounts and the gram ranges. If she did not say how many people, it scales only relatively ("make 2×"), never "for 4 people" |
| Ingredients | Grouped by phase. One line each: her amount, about how many grams, and her utensil with its setup photo |
| Steps | Numbered steps in the style of a recipe card: a short title, one clear instruction with amounts linked to her measures, grouped by phase, with "meanwhile" where pans overlap |
| Timers | On steps with a known duration: "about 40 s in her recording", with "watch for the cue" |
| Reference picture | Beside each "until" step: her pan at the done moment |
| Watch how she did it | On each cue step: a small player plays her original recording, with sound, from a few seconds before the done moment |
| Cook mode | One step at a time in large text, with the picture, a big timer, Back and Next |
| Her words | A toggle on each step shows exactly what she said |
| Her original | Kept alongside |
| Sharing | A link to the app |

There is no trimmed or joined video: the loops and the "watch" moments are short clips cut from her recording, or her original played from a timestamp.

**How phases and steps are made**

- Phases: steps are grouped by pan and role from the pans section (cooker = Dal, small kadhai = Tadka, tawa = Garnish), ordered by start time, with overlaps marked "meanwhile". Her prep lines and intro list form the Ingredients phase. A one-pan dish is split by stage instead: a new phase starts when a done cue ends and she moves on ("masala bhun gaya, ab sabzi daalo").
- Steps: one main action per step, starting at each new action she says. Tiny actions in a row are merged; long ones are split. The agent writes the short title; amounts point to her variables, so servings rescale them.
- Names are labels only: she can rename a phase in one tap at review. If a boundary is unclear, she gets one question ("Is this a new step?") with her clip.
- The checker confirms that every ingredient and amount in a step comes from one of her labelled lines. The agent may reword ("let it crackle") but cannot add an ingredient, amount or action she never said.

### Time to output (estimates, to be timed on day 1–2)

| How it was recorded | Recipe ready | Loops and pictures ready |
| --- | --- | --- |
| In the app, any length (40 minutes included) | About 2–4 minutes after Finish | About 10–30 seconds after the recipe |
| An existing 40-minute video, uploaded | Upload time plus about 4–8 minutes | About 10–30 seconds after the recipe |

The floor is the last piece's Transcribe batch job, which has some start-up time even for short audio, plus the joining pass.

### When the agent is unsure: generate first, ask after

1. After Finish, the whole draft is built: steps, phases, ingredients, cues, phase loops and reference pictures.
2. Anything doubtful is marked, never guessed and never left blank: an unsure katori keeps "2 katori" with no grams yet; a misheard number keeps her clip and no number; an unsure pan shows "Pan A or B?".
3. Review shows her the near-finished draft, with the marked items as questions that carry context (her clip, the best guess, what the answer changes).
4. Her answers update the marked items, and the card, phase loops and pictures are updated where needed.
5. Publish. A skipped question is published in her words, without grams, and marked unconfirmed.

### Why the review does not disturb the loops and pictures

Every loop, reference picture and "watch" moment is a short clip or frame cut once, while she cooks, at a labelled time. The times are known even when the details are not, and most doubts are about what or how much, not when.

| Doubt | Effect |
| --- | --- |
| Which katori, how many grams | None on clips: only the card text waits ("2 katori · grams pending") |
| A misheard number ("dedh" or "der") | None on clips: the card shows her words until she confirms |
| Which pan or phase | Only which phase the step and its loop belong to, which is data; the clips stay |
| Which moment the oil "left" | Candidate frames for both moments are already cut; her answer picks the picture and where "watch" starts |
| Whether a line is a step or chatter | The step is shown or hidden on the card |

- An answer changes data only: card text, phase labels, or which already-cut clip is used. Nothing is re-cut or re-encoded, so updates take seconds (estimate).
- When unsure, keep more, never less: a slightly longer loop is fine, a missing step is not.

### Discarding and resuming

| Case | What the app does |
| --- | --- |
| She taps "Discard this part" | Only the last part is removed; earlier parts stay |
| She taps Discard | One confirmation, then every part, transcript, label, clip and draft with that recording's ID is deleted |
| Accident: tab closed, a call, battery, screen lock | Nothing is deleted. Next time: "You have an unfinished recording (12 min). \[Continue\] \[Finish with this\] \[Discard\]" |
| She never comes back | Unfinished parts are deleted by the S3 delete rule |

Transcription already done is still billed after a discard; at these rates that is cents.

### Cost per recipe

About $0.30–0.35 for a 40-minute recipe (estimate from published US East prices: Transcribe batch $0.006 a minute, Nova models, Lambda inside its free tier). $5 is the whole budget and covers roughly 15 full 40-minute runs, so test mostly with short recordings; the architecture doc has the $5 plan. Check the Mumbai prices before relying on these numbers.

## The AI labeller and the checker

The AI does not write the recipe. It labels every numbered segment of the transcript, so it cannot skip a sentence and has nothing to invent. Plain code then calculates and checks.

**The labeller (Amazon Bedrock)**

1. Each part lands in S3; S3 sends the event to EventBridge, which starts that part's Step Functions run. The run starts a Transcribe job, which returns every word with its time and confidence.
2. A Lambda cuts the transcript into numbered segments (S1, S2, S3…) at pauses.
3. The same Lambda makes one Bedrock call per part through the Converse API with structured outputs (after Finish, one join call links what crosses a part's edge): instructions and 5–10 examples, the segments, and a JSON schema. For each segment the answer gives a type (ingredient and amount, step, done-when cue, texture target, correction, meanwhile prep, not about the recipe), a sense for cues, a time tag (see "Things said out of order"), the vessel or pan, the linked step, and word positions, never retyped text.
4. Code, not the AI, turns the words it points at into numbers ("paune do" = 1.75).
5. The checker runs; results go to DynamoDB, then to the agent.

Structured outputs constrain the answer to the schema ([AWS](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html)), so the format is guaranteed but not the truth. Set a long enough answer limit, because a cut-off answer returns incomplete JSON. A new schema is compiled on first use and cached for 24 hours, so run one test call before recording the demo.

| Segment | Her words | Label |
| --- | --- | --- |
| S4 | "pyaaz daalo" | Step: add onions |
| S5 | "halka mehroon hone tak bhuno" | Cue, look, on S4, words 1–3 |
| S6 | "tab tak tamatar kaat lete hain" | Meanwhile prep: chop tomatoes |
| S7 | "namak chakh ke daalna" | Ingredient: salt, to taste |

**What no AI can do here**

- Hear what Transcribe misheard: if "dedh" becomes "der", the AI reads the wrong word.
- Recover what she never said: a silent pour, or "itna" with a gesture.
- Settle lines that are truly ambiguous: "thoda aur" with nothing to refer to.
- It may also slip on references back ("utna hi", "wahi wala"), two-meaning words ("daal"), rare family words and very long recordings.

**Catching misheard amounts.** Three layers, cheapest first:

1. **Custom word list:** Transcribe is given a short custom vocabulary of amount words (dedh, dhai, sawa, paune, paav, chutki). AWS shows custom vocabularies improving Hindi-English call transcripts ([AWS blog](https://aws.amazon.com/blogs/machine-learning/improve-transcription-accuracy-of-customer-agent-calls-with-custom-vocabulary-in-amazon-transcribe)). A listed word is still not guaranteed, and lists work best when small and targeted ([Transcribe FAQ](https://aws.amazon.com/transcribe/faqs/)).
2. **Sense check (plain code):** flags an amount that makes no sense, such as "der katori chawal" (a unit with no number before it), and known mix-ups such as der → dedh. A mix-up word inside a known time phrase (thodi der, kuch der, itni der, der tak, der se, der baad) is not flagged, so "thodi der pakao" (cook a little while) never becomes a question.
3. **Confidence check:** Transcribe gives every word a confidence score. A low-confidence amount word becomes one review question that plays her clip: "Did she say *dedh*?" (the "Heard right" row below).

Anything still unclear after this stays in her words with the clip attached; no number is guessed.

The claim to judges is therefore: the AI handles most lines, the checks catch its mistakes, and anything uncertain goes back to the cook.

**The checker (plain code, both directions)**

| Direction | Check | Catches |
| --- | --- | --- |
| Nothing invented | Word positions exist in that segment | Pointing at words that aren't there |
| Nothing invented | Every amount comes from the number parser reading her words | "2 katori" when she said "dedh" |
| Nothing invented | Every ingredient name, or a dictionary alias, is in her words | An ingredient she never mentioned |
| Nothing invented | A cue links to an earlier step (or forward for "jab … tab") on the same pan | A cue on a step 5 minutes later |
| Nothing invented | A correction replaces an earlier amount of the same ingredient | A salt correction landing on rice |
| Nothing invented | A "to taste" line has no number unless she gave one | "Salt to taste: 1 tsp" from nowhere |
| Nothing dropped | Every segment has exactly one label | A skipped sentence |
| Nothing dropped | Every number word in the transcript is used or labelled (cue, not an amount) | A lost amount |
| Heard right | Low-confidence words from Transcribe inside an amount are flagged "check this word", with the clip | "Dedh" misheard |

Further checker rules for cues, pans, out-of-order lines, texture targets, sensitive amounts and pictures are listed in their own sections.

When a check fails: retry once with the exact error; if it still fails, only that line goes to review; a line never reaches the published recipe unchecked. A missed label never loses information: every step keeps her full sentence, and any sentence that lands nowhere goes to a "We didn't understand" list on the review screen, with her words and the video moment.

## Done-when cues

Cooks often end a step with a cue instead of an amount or a time: "jab tak tel na chhode", "chakh ke dekho". These are stored as done-when conditions in her words.

| Sense | What she says | How the recipe shows it |
| --- | --- | --- |
| Look | "jab tak tel chhod de", "sunehra hone tak", "gaadha hone tak" | Done when: oil leaves the masala, with her frames and clip (see the next section) |
| Smell | "kachchi khushboo chali jaaye" | Done when: the raw smell is gone |
| Sound | "chatakne lage", "teen seeti" | Done when: seeds splutter, or 3 whistles |
| Touch | "naram aata", "haath se daba ke dekho" | Done when: dough is soft (press to check) |
| Taste | "chakh ke dekho", "swaad anusaar namak" | To taste, with her starting amount if she gave one |

- A cue is never turned into minutes on the app's own judgement; time depends on flame, pan and quantity.
- For raw, continuous recordings the app may add a fact from her video: "in her recording this took about 6 minutes". Durations always say "in her recording", with the tip that time depends on flame and quantity, so watch for the cue. If she gave no time at all, the agent may ask her how long it usually takes; her answer shows as a "Cook's tip" (see "Review prompts").
- A short glossary explains common cues for learners ("tel chhodna = oil collects at the edges and the masala looks glossy"), marked as a general tip, not her words.
- "To taste" stays "to taste". A step with no cue, no time and no "ho gaya" gets one review question with choices (time, look, smell, whistles, skip).
- "Teen seeti" is a sound cue on the pressure-cooker step, not an ingredient amount. Counting real whistle sounds from audio is later.

**How cues are found**

- From her words and their timing, not by judging the pan with computer vision.
- Hindi marks cues with a few sentence patterns: "… hone tak", "jab tak … na", "jab … tab". The pattern catches the cue even when the word in it is new ("mehroon hone tak"). Loose wording without a pattern ("thoda pakne do, colour badal jaaye") is caught by the labeller reading meaning, which must quote her words.
- The cue attaches to the nearest cooking verb before it on the same pan (bhuno, pakao), using Transcribe's word times. In "jab jeera chatakne lage, tab pyaaz daalo", the splutter is the cue of the jeera step and the onions start the next step.
- When the cue is shown (start frame, done moment, clip) is set out once, in the next section.

## Showing visual cues: timing, pans and pictures

A learner reading "sunehra hone tak" or "tel chhod de" needs to see it in her pan. The cook is never interrupted while cooking: for a video upload the pictures come from her recording afterwards. A visual cue is said at the start of a step, but the oil leaves minutes later, often while she does something else, so the app finds that moment from her words and her return to the pan. She decides when it was done; the agent only decides which picture shows it best.

**Which moment each picture comes from** (the one place this is defined)

| Line | Moment used | Why |
| --- | --- | --- |
| Done-when cue ("tel chhod de") | The done moment, found as below; plus the start frame when she says the cue | She says the cue at the start, but the pan shows it at the end |
| Added ingredient, especially a sensitive pinch ("namak daalo") | When she adds it | The learner sees how much her fingers or spoon held |
| "Aise" or "aisa hona chahiye" | The moment she says it | That is when she holds it up or stirs it in view |
| A katori she pours from | The 2 seconds before she says "katori", while she holds it level | Used to identify which katori (see "Identifying the same katori") |

### Finding the done moment

1. The labeller marks the cue (look) on that pan's step. The cue stays open on its pan.
2. While she does other things, those lines are tagged to other tasks or vessels and cannot close it. "Tab tak" (meanwhile) work becomes a prep note, such as "chop the tomatoes while the onions fry".
3. Any line about the same pan is a visit: "chalo masala dekhte hain", "abhi nahi hua" (not yet), "haan, tel chhod diya" (done).
4. The done moment is the first that exists of: her confirmation about this pan, her next action on the same pan ("ab paani daalo"), the end of the video.

| Time | She says | Meaning |
| --- | --- | --- |
| 02:10 | "masala daalo, jab tak tel na chhode bhuno" | Cue opens; start frame |
| 03:00 | "tab tak pyaaz kaat lete hain" | Meanwhile, skipped |
| 05:30 | "abhi nahi hua" | Visit, not yet |
| 07:40 | "haan, tel chhod diya" | Visit, done |
| 07:45 | "ab paani daalo" | Next step on the same pan |

The visits make a better strip than evenly spaced frames, because they also show what "not yet" looks like.

**What the learner sees**

> **Cook the masala.** Done when: *tel chhod de* (oil leaves the masala), in her words \[start: raw\] → \[visit: not yet\] → **\[done: oil at the edges\]**, with a 3-second clip with sound In her recording: about 5½ min · *time depends on flame and quantity, so watch for the cue*

### Pans: identity, role and contents

Indian cooking often runs several pans at once: dal in the cooker, a tadka in one kadhai, a garnish on a tawa. The app must always know which thing is being cooked in which pan. Each pan (or bowl, for dough or filling) is a vessel with three things: its **contents**, its **identity**, and its **role**.

**Contents: a running list for every vessel**

Every action becomes one of three events:

| Event | Example | Effect |
| --- | --- | --- |
| Add | "kadhai mein ghee daalo" | Ghee joins the kadhai's contents |
| Transfer | "ab tadka dal mein daal do" | Everything in the kadhai moves into the cooker's contents |
| Prep (in no pan) | "tab tak tamatar kaat lo" | The tomatoes wait on the side until she adds them |

| Time | She says | Cooker | Pan A (small kadhai) | Pan B (tawa) |
| --- | --- | --- | --- | --- |
| 01:00 | "cooker mein dal, paani, haldi, namak" | dal, water, haldi, salt | (empty) | (empty) |
| 01:30 | "teen seeti aane do" | cue: 3 whistles |  |  |
| 05:00 | "chhoti kadhai mein ghee, jeera" |  | ghee, jeera |  |
| 05:30 | "tawa pe kaju bhoon lete hain, garnish ke liye" |  |  | cashews (role: garnish) |
| 07:00 | "isme lehsun daalo, sunehra hone tak" |  | + garlic (cue: golden) |  |
| 08:00 | "ab tadka dal mein daal do" | + ghee, jeera, garlic | empty (role: tadka) |  |
| 10:00 | "upar se kaju daal ke serve karo" |  |  | on top when serving (garnish confirmed) |

Dough and filling work the same way: a bowl of dough is just another vessel, and "bharwan aate mein bharo" is a transfer.

**Identity: which pan is "isme"?** A pan is followed by what is cooking in it, not by where it sits, because she may move pans between burners. Signals, in order:

1. **Her words naming the contents or the pan**: "tadke mein", "kaju wale pan mein", "dal mein", "chhoti kadhai", "tawa pe", "dusre pan mein". These are matched against each vessel's contents, role and type.
2. **The thread of what she is doing**: "isme lehsun daalo" right after talking about the tadka goes to the tadka pan. The labeller judges this from context, quoting her words.
3. **The video, comparing contents**: the app keeps the latest picture of each pan's contents (Pan A: ghee with jeera; Pan B: cashews on a tawa). At "isme", the agent sends the frame and the snapshots to a vision model: "Which of these pans is this: A or B?" After every add, that pan's snapshot is updated, so it keeps tracking as the food changes.
4. **Burner position**: only to break ties.

| Signals | Result |
| --- | --- |
| Words, thread and video agree | Assigned automatically |
| Two agree, one is unsure | Assigned; shown on review as "tap to change" |
| They disagree | One question: "Lehsun went into: \[photo of Pan A\] \[photo of Pan B\]" |

The AI's cooking knowledge (jeera usually goes into hot oil) may only pre-fill that question, never decide on its own.

**Example: she swaps the pans.** At 06:30 she moves the kadhai to the right burner and the tawa to the left. At 07:00 she says "isme lehsun daalo" with her hand over the right burner. The thread (she was talking about the tadka) and the video (the frame shows ghee and jeera, matching Pan A's snapshot) both say Pan A; position says Pan B but is outvoted. Garlic goes into Pan A.

**Role: what each pan is for**

| Role comes from | Example |
| --- | --- |
| Her words | "tadke ke liye", "garnish ke liye", "upar daalne ke liye" |
| Where its contents end up | Poured into the main dish while cooking: tadka. Sprinkled on top at the end or when serving: garnish. Served on its own: side |
| Neither | Shown as "Pan B", with one question if it matters |

**What the learner sees**

> **Dal** (in the cooker): dal, water, haldi, salt; done when 3 whistles **Meanwhile, tadka** (small kadhai): ghee → jeera (*chatakne tak*) → garlic (*sunehra tak*) → pour into the dal **Garnish** (tawa): roast the cashews → sprinkle on top when serving

**Checker rules**

- Every added ingredient is in exactly one vessel at a time; contents never jump between vessels without a transfer.
- A transfer moves all of a vessel's contents, unless she splits it ("aadha isme, aadha usme"), in which case both parts are recorded.
- Nothing is added to a vessel that has not been started; an ingredient that appears in a pan without an add event is flagged.
- At the end, every vessel's contents ended up in the final dish or were served separately (raita on the side); nothing goes missing.
- Every vessel has an identity, and a role or "unlabelled"; a role inferred from where the contents went must match what happened (a "garnish" poured in mid-cooking is flagged).
- A cue's done moment comes from a line about the same vessel; another vessel's lines never close it. Durations are per vessel.
- Every assignment records which signals decided it; an assignment based on position alone is never automatic.
- Two pans plus the main vessel are handled for the hackathon; more than that goes to review.

### Edge cases

| Case | What happens |
| --- | --- |
| "Pyaaz kat gaya" (chopping done, not frying) | Linked to the meanwhile task, so it does not count as done |
| "Lagbhag ho gaya… thoda aur… haan, ab ho gaya" | "Lagbhag" and "thoda aur" mean not yet; the last real confirmation counts |
| Cue explained after it is already done | Confirmation within about 30 seconds: one frame, no strip, no time |
| She moves on before the cue is met | Recorded as a fact ("she moved on before the oil left"); optional question |
| She checks back silently | Not detectable from speech; she taps the right frame on review |
| No anchor at all | Review: "When was the masala ready?" with 6 thumbnails; one tap picks the frame |
| Recording ends before she comes back | "Not shown being completed"; goes to review |
| Camera not on the pan, steam, or a hand in the way | The agent looks further (below); otherwise she picks or marks "no picture" |
| Paused, edited or audio-only recording | See "Uploading a recording": no durations across gaps or cuts; no pictures for audio |

### Cutting frames and clips

- A Lambda with ffmpeg jumps to each moment without decoding the whole video and pulls candidate frames and a 3-second clip; frames go to S3 and their links to DynamoDB.
- It fits Lambda easily: up to 15 minutes per run, 512 MB to 10,240 MB of temporary disk and 128 MB to 10,240 MB of memory ([AWS Lambda quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)). New accounts start with reduced Lambda memory and concurrency quotas, so keep memory at 1–2 GB and process one recipe at a time. A ready-made ffmpeg build fits in a Lambda layer; if an image library is added and it gets too big, package the Lambda as a container image. About half a day of work.

| Problem | Fix |
| --- | --- |
| Phone video sideways | ffmpeg reads the phone's rotation info; check one portrait clip |
| iPhone video format (HEVC) | ffmpeg handles it; test one iPhone clip anyway |
| Cue at the very end of the video | Use the last 3 seconds of the video |

### The agent picks the frame

Part of the agent's "check the pictures" task, for done-when cues and "aise" moments.

1. Get candidates: 6–8 frames from the seconds before the done moment, plus a couple from her earlier "not yet" visit for comparison.
2. Quick filter in code: drop blurry and very dark frames.
3. Compare in one call: the remaining frames go to a vision model together, as numbered thumbnails, with a question such as "These are frames of a kadhai of masala. Which one most clearly shows the masala and the oil at its edges, with no steam, hand or ladle blocking it?"
4. Judge the answer: a clear winner is used, with a one-line reason saved ("frame 4: oil visible at edges, no steam"). If all are poor, the agent fetches frames from a few seconds earlier or later, or from her next visit, and compares again. If still nothing is good, it marks "no clear picture" and she picks on review.
5. Build the strip (start, visits, chosen done frame) and the 3-second clip around it.
6. She can still swap the frame with one tap; her swaps show how good the agent's choices are.

Rules: the agent picks only from frames inside the moment she confirmed and never moves the done moment to another time; it never decides whether the dish is done; at most two comparison calls per cue, because comparing all frames in one call is cheaper than asking about each frame. It needs a Bedrock model that accepts several images in one request, such as Nova Lite or Claude Haiku (Nova Micro handles text only).

### When her video does not show it

| # | Evidence | Label on the card |
| --- | --- | --- |
| 1 | Her clip, 3 seconds with sound | Her pan |
| 2 | Her frames: start, visits, done | Her pan |
| 3 | Her photo, added later from the review screen | Her pan, added later |
| 4 | Library example for common cues (tel chhodna, sunehra pyaaz, ek taar ki chashni, chatakna, gaadha), photographed by the builder or family or properly licensed, never copied from the web | Example, not her pan |
| 5 | Her words and the glossary tip | No picture |

Checker rule: every look cue ends with one of these five, and the card always says which. Oil separating is subtle from across a kitchen, which is why the clip with sound and her own confirmation are kept beside the picture.

**Later, not for the hackathon: live mode.** With the phone propped up and recording live, the app could catch a cue as she says it and grab frames at the end of that step with no prompt at all.

## Things said out of order

Cooks mix past, present and future while they talk: "jeera to pehle daalna tha", "baad mein dhaniya daalenge", "dal raat bhar bhigoi thi". The clean recipe must end up in the right order without anything invented. Every ingredient mention gets a time tag from the labeller, and code places it.

### Time tags

| Tag | Example | What happens |
| --- | --- | --- |
| Now | "ab jeera daalo", "abhi hum isme jeera daalenge" | Current step |
| Earlier | "haan, jeera pehle daala tha" | Into an earlier step |
| Forgot, says where | "jeera to pehle daalna tha", "tel mein daalna tha" | Moved there automatically (after the second opinion below), no question; "pehle" means the step just before the current one, otherwise it becomes a question |
| Forgot, does not say where | "sorry, main jeera daalna bhool gayi" | One question: "Jeera: where does it usually go?" with the earlier steps as choices |
| Later | "baad mein dhaniya daalenge" | A promise, not an ingredient yet; if never fulfilled: "Did you add dhaniya?" |
| Before recording | "dal raat bhar bhigoi thi", "pyaaz pehle se kaat ke rakha" | A "Before you start" section, flagged ⚠ because a missed soak ruins the dish |
| Recap | "toh humne daala: jeera, haldi…" | Not added again; used to cross-check, and any mismatch goes to review |
| Meanwhile prep | "tab tak tamatar kaat lete hain" | A prep note; the tomatoes join the recipe when she actually adds them |

**Add, prep or later: the action decides.** An ingredient is placed by what she does with it, not by when its name is spoken. Adding to the pan (daalo, milao) puts it in the current step; preparing it (kaat lo, pees lo, bhigo do) makes a prep note; a promise (baad mein daalenge) waits for a later step.

**Two lines that look alike.** "Sorry, main jeera daalna bhool gayi" moves jeera back to an earlier step; "abhi hum isme jeera daalenge" keeps it in the current step. Future tense alone does not mean later:

| Phrase | Tag |
| --- | --- |
| "abhi jeera daalenge" | Now |
| "baad mein jeera daalenge" | Later |
| "jeera daalenge" with no time word | Now if the next thing she does is add it; otherwise a promise checked later |

### How the decision is made

- **The AI judges meaning, not keywords.** Cooks say it in countless ways ("arre, ye to reh gaya tha", "iska to dhyan hi nahi raha", "jeera bhi tha, skip ho gaya"), so there is no word list. The labeller reads each line in context and gives the tag.
- **Evidence must be her real words.** The labeller points to whichever words carry the meaning; the checker verifies only that those words exist in her sentence, not that they match a list. That stops the AI inventing a reason without forcing her to speak in a template.
- **A second opinion before any move.** Moving an ingredient changes the recipe, so a second, cheap AI call sees only her sentence and the quoted words: "Does this mean she forgot to add jeera earlier? Yes, no or unsure?" Both agree: move it. Disagreement or unsure: one question to her, never a silent move.
- **Ask when even a person could not tell.** "Chalo ab jeera bhi daal dete hain" could be a normal step or a late addition; with low confidence she gets "Jeera: did it belong earlier, or is this the right time?"
- **The AI's own cooking knowledge only pre-fills.** If she says only "haldi bhool gayi", the AI may pre-select "with the onions", but she confirms; it never moves a line on that basis.

### Outcomes

- She adds the forgotten ingredient now anyway: the clean recipe puts it in the right earlier step; the as-recorded version keeps it late. The learner may see "she added the jeera late here and carried on", a fact from her video, not advice.
- She never adds it: it still goes into the clean recipe, because it is part of her real dish, with the note "forgotten in this recording".

**Checker rules**: no ingredient counted twice (recap and later mentions are never added again); every later promise is fulfilled or becomes a question; every earlier or forgotten line has a step or a question; every before-recording line appears under "Before you start"; an automatic move needs quoted words that exist in her sentence, a target step that comes earlier, and a matching second opinion.

**Example.** Her words: "Tel garam karo… pyaaz daalo… arre, jeera to pehle daalna tha, chalo ab daal do… baad mein dhaniya daalenge… toh humne daala tel, pyaaz, jeera, haldi." Jeera moves automatically to the oil step; dhaniya was promised and never added, so she is asked; haldi appears only in the recap, so she is asked when it went in. Two questions in total.

## Texture targets and sensitive amounts

Two more kinds of line need their own handling: how the food should turn out ("fluffy", "mulayam lagna chahiye"), and tiny amounts where a little extra ruins the dish (a pinch of salt in hot chocolate). Neither is solved by the AI guessing; both are captured in her words, shown with her own video, and checked by code.

### Texture and consistency targets

**Recognise the sentence shape, not the word.** Cooks state targets with a few fixed endings, whatever the texture word is. The labeller marks such a segment as a target and points at the words before the ending; the checker confirms they are in her sentence. So "mulayam", "naram", "phoola hua" and "fluffy" all work without a word list, and loose wording is caught by the labeller reading meaning.

| Shape | Examples |
| --- | --- |
| "… hona chahiye" | "fluffy hona chahiye", "gaadha hona chahiye" |
| "… lagna chahiye" | "mulayam lagna chahiye", "halka lagna chahiye" |
| "… dikhna chahiye" | "chamakdaar dikhna chahiye" |
| "… jaisa / jaisi" | "pakode jaisa ghol", "rui jaisi naram" |
| "aisa / aise" | "aisa ho jaana chahiye" |

**Her tests are captured word for word**, because they are how cooks really check: "ek taar ki chashni" (one-string syrup), "paani mein daal ke dekho, tair jaaye" (float test), "chipakna nahi chahiye". A glossary explains classic tests (ek taar, do taar, float test, ribbon stage), marked as general cooking knowledge, not her words.

**Family tag, optional.** The labeller may add a family to help search, the glossary and scaling notes. If it is unsure the tag is "unsure" and nothing breaks, because the card always shows her exact words.

| Family | Her words might be |
| --- | --- |
| Soft | mulayam, naram, phoola hua, fluffy, spongy, rui jaisa |
| Crisp | khasta, kurkura, crispy |
| Thick or thin | gaadha, patla, pakode jaisa |
| Smooth | chikna, bina gaanth ke |

**"Aise" and "aisa" carry no texture word**: the meaning is what she is showing.

- Video: the frame and a 2-second clip from the moment she says "aise" (see "Which moment each picture comes from"); the card reads "Should be: like this" with her clip.
- Audio only: the line becomes a review question: "You said 'aisa hona chahiye'. What should it be like?" with choices (soft, crisp, thick, thin, smooth, skip), pre-filled from nearby words if any.

**No computer judging of texture.** Telling "fluffy" from a video is not reliable; the app captures and shows, and the learner compares with her frame.

**Checker rules for targets**: target words must exist in her sentence (the card shows "mulayam (soft)", never "fluffy" if she did not say it); every "aise" line has a frame or a review question and is never published as a bare "like this".

### Sensitive amounts (a pinch of salt in hot chocolate)

A pinch of hing in dal has a wide margin; a pinch of salt in one mug of hot chocolate has almost none. The same amount can be fine in one dish and a problem in another, so sensitivity depends on the dish.

1. **Flag sensitive lines with fixed rules, never AI judgement.** The rules are written and checked by the builder. They decide how careful to be, never how much.

| Sensitive because… | Examples |
| --- | --- |
| Tiny amount, big effect | Salt in sweets or drinks, hing, saffron, citric acid (nimbu sat) |
| Chemistry, not taste | Baking soda, baking powder, yeast, eno |
| Heat | Chilli in small dishes |

Dish context is decided by code from the ingredients she named: sugar, chocolate, gud or sweetened milk with no onion, garlic or masala means a sweet dish, and salt in a sweet dish is sensitive. Baking soda, baking powder, yeast and eno are always sensitive.

2. **Show her own pinch**: the clip from when she adds it, so the learner sees how much her fingers held.
3. **One blocking review question**, saved to her profile: "Ek chutki namak, hot chocolate (2 cups): chhoti chutki (a few grains) or poori chutki?"
4. **Tie it to her batch size.** If she said "do cup ke liye", the pinch is per 2 cups. When a learner makes 1 mug the card does not say "0.5 pinch"; it says "a few grains (she uses 1 small pinch for 2 cups), add very little, taste first". When a recipe is scaled, every sensitive line gets this add-slowly note, because pinches do not scale reliably.
5. **No gram figure for a pinch.** Her pinch stays in her words, with the clip showing how much her fingers held.

**What the learner sees**

> **Salt:** 1 small pinch for 2 cups, in her words, with a 2-second clip of her pinch ⚠ Small but important: add a little, taste, add more only if needed *Tip: in sweet drinks, salt should lift the flavour, not taste salty* (general tip, not her words)

**Checks**: every sensitive line is flagged (target 100% on the test set); no gram figure appears for a pinch; if Transcribe was unsure about "chutki", the line also gets "check this word" with the clip.

The honest limit: without measuring her pinch, nobody can make "a pinch" exact. The app makes sure the learner knows the line matters, and shows how much she used.

## Measuring a utensil: AR capture at setup

Each measuring utensil (katori, chammach, glass, karchi, cup) is captured once, during utensil setup, with AR: she fits the rim to fixed lines at a 30–45° tilt and moves the phone slowly back, and the phone works out its shape and size. She never taps a size, and no coin, packet or other reference object is used. Phones without AR skip this step; their katoris are identified from her hand in her cooking videos and sized once one katori has a known size (see "When AR is not available, or the size is still unsure").

### Why a plain photo is not enough

*Diagram: On the lines, small-and-close looks like big-and-far, so the phone measures distance (measuring a utensil · why the phone must measure distance)*

A single photo cannot fix real size without a reference ([scale ambiguity, arXiv 2602.05078](https://arxiv.org/pdf/2602.05078)): a 10 cm katori at 30 cm and a 20 cm katori at 60 cm look identical, and fitting the rim to the lines does not change that. The missing piece is the phone's distance, and the phone can measure it itself while it moves.

Depth is also why the picture is taken at an angle, not from the top (estimates from the geometry, not tested):

| Photo | Depth error for a typical 4 cm-deep katori |
| --- | --- |
| Straight from the top | About ±2 cm, so effectively a guess |
| From the top, plus AI depth, matt bowl | About ±1 cm |
| From the side, 30–45° | About ±0.2 cm, once the width is known |

From directly above, depth points straight away from the camera, the one direction a photo flattens. AI depth models also struggle on mirror-like surfaces ([arXiv 2408.06083](https://arxiv.org/html/2408.06083v1)), and steel katoris are mirror-like.

### The capture screen

1. During utensil setup, with an empty katori on the counter, she allows the camera and AR (Android Chrome).
2. Fixed lines on screen at about 30–45° from the side. She brings the phone closer until the rim touches the lines; a small katori simply needs the phone closer.
3. When the rim fits, the phone is steady and the angle is right, the lines turn green and the picture takes itself. She never presses a button.
4. She moves the phone slowly back for 2–3 seconds (this gives the size, below).
5. She names it and picks its group (see "Setting up her utensils").

A 3-second looping animation teaches it once: a katori, a phone moving in until the rim touches the lines, green, then a slow move back. No reading needed.

| What the app sees | What it says |
| --- | --- |
| Katori too small on screen | "पास लाइए" (bring closer) |
| Katori cut off at the edge | "थोड़ा पीछे" (a bit back) |
| Glare on the steel | "Move away from the window" |
| Blurry | "Hold still…" and it waits |
| Barely moved back | "Move back a little more" |
| Rim on the lines, steady, angled | Green, picture taken |

The angle comes from the phone's motion sensor. On iPhone, Safari asks permission first, so the request must come from a tap such as a Start button ([MDN, device orientation events](https://developer.mozilla.org/docs/Web/API/Device_orientation_events)). Edge cases: a very small katori may be closer than the phone can focus (often around 10 cm; assumption, varies by phone), so the app accepts it smaller on screen; a big patila just needs a step back; with two katoris in frame, the app locks on to the one nearest the centre.

### Guiding the angle

She never sees a number. The phone reads its own tilt from the motion sensor and guides her into a band of 30–45° above the counter. Drag the two controls below to try it.

*Diagram: Tilt into the green band, fit the rim to the lines, and the picture takes itself (angle guide · interactive: drag the tilt and distance controls)*

- **Tilt guide:** a short bar on the screen edge with a green band. A dot shows her tilt and turns green inside the band.
- **Tilt hints:** looking too straight down → "थोड़ा तिरछा करें" (tilt a little); too low → "थोड़ा ऊपर से" (a bit more from above). Distance hints are in the table above.
- **A second check:** the rim's oval gets flatter as she tilts lower, so the oval's shape confirms the sensor's angle.
- **Forgiving:** any angle inside the band works, because the exact angle at the moment of the photo goes into the maths.
- **Green:** when the angle, the fit and a steady hand are all right, the lines turn green and the picture takes itself. Then she moves back slowly.

Most people already photograph food at a slant, so many cooks start near the band (assumption). Test before 17 December: hold the phone over a box with a sensor demo page and see how easily the band is held.

### Shape from the picture

| Reading | From the picture alone? | How |
| --- | --- | --- |
| Viewing angle | Yes | How squashed the rim oval is, checked against the tilt sensor |
| Depth ÷ width | Yes | The gap between the rim oval and the base oval |
| Wall curve | Yes | The outline between rim and base: straight, flared or rounded |
| Foot or base ring | Yes | A step in the outline near the bottom |
| Width in cm | No | Needs the phone's distance (next part) |

Volume = shape number × width³, and the shape number comes from the picture alone. For a katori 10 cm wide and 4 cm deep: straight walls hold about 314 ml (shape number 0.314); a fully rounded bowl about 191 ml (0.191). Shape alone moves the answer by about 40%, and the picture settles it. Until a size arrives, the utensil is "shape known, width unknown".

### Size from moving back (AR)

The katori shrinks on screen as she moves back, and how fast it shrinks depends on how far away it was. The phone tracks how far it moved in real centimetres using AR (camera and motion sensors together).

|  | Start (on the lines) | After moving 10 cm back | Distance at start |
| --- | --- | --- | --- |
| Small katori | 300 px | 200 px | 10 × 200 ÷ (300 − 200) = 20 cm |
| Big katori | 300 px | 250 px | 10 × 250 ÷ (300 − 250) = 50 cm |

Real width = pixels × distance ÷ the camera's focal length in pixels; depth = depth ÷ width from the shape × real width; then volume as a range. Numbers are an example. The page uses many frames during the move and fits a curve through them, so shakes average out.

**On the website: Android phones in Chrome.** The page needs how far the phone moved, the camera's focal length, and the camera image to find the rim in each frame. A WebXR AR session in Chrome on Android gives all three (AR tracking, the camera projection, raw camera access). Browser support data lists WebXR augmented reality as supported in Chrome for Android and not supported in Safari on iOS ([caniuse](https://caniuse.com/wf-webxr-ar)), and raw camera access for WebXR as supported in Chrome for Android ([caniuse](https://caniuse.com/wf-webxr-camera)). The split is Android versus iPhone, not Chrome versus Safari: Chrome on an iPhone runs on Apple's browser engine and has the same limits. That is acceptable, because in India in October 2026 mobile phones were 94.84% Android and 5.1% iOS ([Statcounter](https://gs.statcounter.com/os-market-share/mobile/india/2012)).

1. She opens the page in Chrome (HTTPS) and allows camera and AR.
2. Each frame the page records the phone's position in real cm, the camera image and the focal length.
3. OpenCV.js finds the rim in each frame and measures its width in pixels.
4. The page works out width, depth and volume range, and sends only the results to the backend (DynamoDB). No video upload is needed for this step.

Build the AR capture as the setup screen that opens while her recording uploads, and demo it on an Android phone in Chrome that supports ARCore (check Google's supported devices list before 17 December). WebXR with raw camera access is the riskiest new technology in the plan, so the phone tests before 17 December decide whether it is attempted; if they pass, it is built last on day 3, with half a day at most.

**How accurate (estimate, to be tested)**: width about ±5–10%, volume about ±15–30%, because volume grows with width³. Good enough for the Approximate state, which is the state every size is in.

**What it does not measure**: how full she fills the katori (her fill words still decide), pinches and handfuls, and which katori she used in a recipe (the palm ratio's job).

**Things to handle**: a plain glossy counter gives AR too little texture to track (ask for a cloth or wooden surface); moving sideways or tilting is handled by AR tracking; starting too close gives a wide range.

### Setting up her utensils

Before her first recipe is processed, she sets up the utensils she will use. It runs while her file uploads, so she waits no longer, and it is where her dictionary starts. It happens once: later recipes skip it, and a new utensil seen in a later video becomes one question at review.

| Group | Examples | What she does |
| --- | --- | --- |
| Measures with | katori, chammach, glass, karchi, cup | The AR capture above, then her name for it |
| Cooks in | kadai, tawa, pan, cooker, patila | A plain photo and her name; no size needed. The photos help tell her pans apart in the video |
| Others | plate, a bowl for dough | A plain photo and her name |

> What is this? \[Katori\] \[Chammach\] \[Glass\] \[Karchi (ladle)\] \[Cup\] \[Kadai\] \[Tawa\] \[Other\] · What do you call it? (optional) \[Badi katori\] \[Choti katori\] \[Type your own…\]

The app pre-selects its best guess ("Looks like a katori ✓"), so usually she only confirms. On phones without AR, measuring utensils also get a plain photo; her hand in the video identifies them, and they are sized once one katori's size is known.

| Benefit | How |
| --- | --- |
| Better volume | Each type gets its own shape model: katori = bowl, glass = near-cylinder, chammach = small oval scoop, karchi = deep scoop on a handle, plate = shallow |
| Linking to her words | When she says "do chammach", the app looks only at her spoons, not her katoris |
| No computer guessing | She names the type, so the app does not have to tell a spoon from a katori on its own |
| Her own names | "Badi katori" goes straight into her dictionary and kitchen set |

Types included because Indian cooks use them as measures: katori (most common), chammach (chhota and bada differ, so the name matters), glass ("ek glass paani"), karchi ("do karchi daal"), cup (a tea cup), and plate (rarely a measure, but allowed). Spoons are small, so the AR size is less accurate for them; expect wider ranges.

### When AR is not available, or the size is still unsure

Sizes are tried in a fixed order. The first that gives a confident size is used, and she is asked only at the end.

| Order | Source | Needs | Gives |
| --- | --- | --- | --- |
| 1 | AR capture at setup | Android Chrome with AR | Width, depth and a volume range |
| 2 | Her hand in her cooking video (palm ratio) | Her hand and the katori clearly in frame | Which katori, and its size once one of her katoris has a known size (from AR, her own words or her answer). Never a size from a typical hand |
| 3 | Ask her, with context | Nothing | Her answer, saved to that utensil |

How the palm ratio becomes a size is in "Measuring the katori against her own hand".

**When she is asked (the last option).** Only when AR and the palm ratio still leave real doubt: readings that disagree, her hand never clearly in view, a ratio between two of her katoris, or two near-identical katoris. The question gives her enough context to decide:

> **Which katori is this, and how much does it hold?**
>
> Clip from your video (01:42): "do katori chawal daalo"
>
> Your katoris: \[Badi katori, about 200 ml\] \[Choti katori, about 120 ml\]
>
> Best guess: Badi katori, because it looks about 1.5× your palm wide. Why we're asking: your hand was partly hidden, so it could be either.
>
> This changes: rice is about 380 g if badi, about 230 g if choti.
>
> &#91;Badi katori\] \[Choti katori\] \[A different one\] \[Say it\]

- The card shows her own moment (clip and words), her own utensils (setup photos and sizes), the best guess and its reason, why it is unsure, and what each answer does to the grams.
- For a utensil she never set up, it shows that frame beside a tea cup and a glass for scale and asks "About how much does this hold?".
- Her answer is saved to that utensil, so she is never asked about it again. Numbers on the card are an example.

## Identifying the same katori across recipes

If Monday's "katori" and Friday's "katori" are different vessels but get linked, Friday's grams come out wrong and nobody notices. The app links vessels across recipes with what she gave once at setup (photos, names, AR sizes) and her own hand as a ruler in each video. She is asked, with context, only when it is still unsure.

### Her kitchen set

Each cook gets a small list of her utensils, built at utensil setup (photo, name, group, AR size) and from her own words.

| Her vessel | Her names for it | State |
| --- | --- | --- |
| V1 | "badi katori", "dal wali katori" | Approximate (AR): 170–190 ml (example) |
| V2 | "choti katori" | Approximate (palm ratio) |
| V3 | "masale wala chammach" | Unknown |

| Situation | What happens |
| --- | --- |
| She names it and the name is in her set | Linked automatically |
| She says only "katori" and her set has one katori | Linked, marked "assumed, tap to change" |
| She says only "katori" and her set has several | The word rules out her spoons and glasses; the agent compares the frame with her setup photos, checks the size with the palm ratio and follows the recipe's thread; if still unsure, one question with context |
| A vessel never seen before | Added to her set as new |

- Grams only for confirmed links. An assumed link shows her units only, so a wrong guess never produces wrong grams.
- A size belongs to the vessel, not the recipe: sizing V1 converts every recipe linked to it.
- After 2–3 confirmations of the same name, the link is made automatically but still shown, so she can correct it.

### Measuring the katori against her own hand (palm ratio)

The pixel width of a katori changes with its distance from the camera, so raw pixels cannot tell a big katori far away from a small one up close. While she holds a katori, her hand and the katori are at about the same distance, so their ratio stays the same in every video: "this katori is 1.5 of her palms wide", the way people measure in hand-spans.

1. Take frames from the 2 seconds before she says "katori", while she holds it level; pouring frames are blurry and her hand hides the rim.
2. A hand-tracking model (for example MediaPipe Hands) marks her knuckles and wrist, from the palm or the back of the hand.
3. Find the katori next to the hand and crop that area, so background clutter does not confuse the rim. Sizes are measured in the original pixels.
4. Fit an oval to the rim. Its long axis is the true rim width at any camera angle, even if the phone is held sideways or the katori is slightly tilted.
5. Palm width = distance from the index knuckle to the little-finger knuckle.
6. Ratio = rim width ÷ palm width.

| Phone | Katori | Palm | Ratio |
| --- | --- | --- | --- |
| Close | 600 px | 400 px | 1.5 |
| Far | 300 px | 200 px | 1.5 |

On its own the ratio tells which katori, not cm. The palm is measured only in her cooking videos; setup involves no hand. How the two are linked is below. With no known size at all, the palm ratio gives no size: a typical adult palm width (about 7–9 cm across the knuckles) would be a typical value, which this doc never uses. It may only pre-fill the last-option question ("About 150 ml?"), marked as a guess. Her one answer then fixes her palm width, and her other katoris follow from it.

**Linking the video to her dictionary.** Setup gives each katori a size in cm from AR; the video gives each katori a size in palms. Two ways connect them:

1. **Order alone.** The bigger ratio is the bigger katori. If her dictionary has badi katori at 12 cm and choti katori at 9 cm, the one at 1.5 palms is badi and the one at 1.1 is choti. This works from her very first video whenever her katoris differ in size by more than about 15% (a guess; the palm test will show the real threshold).
2. **Her palm width, learned once.** The first time a katori is identified for sure (she names it, or she owns only one), her palm width follows: 12 cm ÷ 1.5 = 8 cm. From then on every ratio converts to cm and matches the dictionary directly, in every later video.

If neither applies yet (similar sizes, no name said), her words and setup photos narrow it down; if still unsure, she is asked with context. Numbers are an example.

**The usual grip: thumb and little finger on the rim.** Most cooks hold a katori with the thumb on one edge of the rim and the little finger on the other. The method is built around this grip:

- Katori width comes from the rim oval, cross-checked with the distance from thumb tip to little-finger tip, which sit on opposite edges of the rim and help when steel glare hides it.
- Palm width is still index knuckle to little-finger knuckle on the back of her hand. Spreading the fingers barely changes it, because those joints are fixed in the palm. The thumb-to-little-finger span is not used as the hand measure, because it widens or narrows with each katori.
- Her hand sits slightly above the rim, so the palm looks a little bigger and every ratio comes out a little smaller. Because she holds every katori the same way, the shift is the same each time, so telling her katoris apart is unaffected.
- A frame is used only if enough of the rim and both knuckles are clearly visible.

### Turned hands: detect and correct

*Diagram: A turned hand looks narrower, so the app corrects its width up to about 60° (turned-hand correction · palm width and length)*

When she turns her hand away like a door on its hinge, the palm's width shrinks on screen while its length stays the same. Without a fix, the katori looks too big and the app picks the wrong one.

1. Learn her face-on shape: across the frames of her video, the largest width ÷ length seen is her face-on value, because turning only makes it smaller (example 0.67).
2. In a turned frame, measure width ÷ length (example 40 ÷ 90 = 0.44).
3. 0.44 ÷ 0.67 = 0.66, the cosine of the turning angle, about 49°.
4. True width = 40 ÷ 0.66 ≈ 60.6.
5. Katori ratio = 90 ÷ 60.6 = 1.49, matching the badi katori; uncorrected it would have been 2.25.

| Situation | Rule |
| --- | --- |
| Turned more than about 60° (step 3 below 0.5) | Skip: a few pixels of error would double the result |
| Hand tipped forward or back | Length also shrinks and the maths breaks; detected when length differs a lot from her usual length in that video, so skip |
| Fingers curled round the katori | Usually fine while knuckles are visible; skip if knuckle points jump between frames |

Measure 6–10 frames, correct the turned ones up to 60°, skip the rest and take the middle value. Hand-tracking models also estimate rough 3D knuckle positions, which give the turning angle a second way; if the two disagree, confidence drops and the app asks.

### Matching to her kitchen set

| Her vessel | Her names | Size in palms (learned) |
| --- | --- | --- |
| V1 | "badi katori" | 1.45–1.55 |
| V2 | "choti katori" | 1.05–1.15 |

The nearest range pre-fills the review answer ("Badi katori? ✓", with both pictures). If the ratio falls between ranges, or two of her katoris differ by less than about 15% (a guess, to be tested), she is asked. The measurement only suggests; grams still need her confirmation or a matching name.

Looks narrow the choice but never decide alone. The agent compares the frame with her setup photos (steel or glass, rim, pattern), but many steel sets have identical-looking katoris in different sizes, so size relative to her hand decides. Near-identical katoris of similar size are always asked about. The same ratios let one AR size anchor her other katoris.

## The agent

Andaaz Se has one agent. It runs after the pipeline has processed a recording and handles only the parts that need judgement. **Tools measure and check; the agent decides, asks, fixes and learns.** It is built with Strands Agents (AWS's open-source agent SDK) on Bedrock, running in a Lambda. Each time the cook answers, it loads the draft and the question history from DynamoDB, takes its next steps, and stops when it is waiting for her or done.

### What the agent does

| # | Task | In brief |
| --- | --- | --- |
| 1 | Identify which katori she used | Runs the palm-ratio measurement on frames before each pour, reviews the results, drops bad frames and retries, groups the recipe's mentions into distinct vessels, cross-checks with her words, her setup photos and her kitchen set, then suggests a vessel, or as the last option asks her with context |
| 2 | Check the pictures | For done-when cues and "aise" moments, compares candidate frames in one vision call and picks the clearest; fetches more frames if all are poor; otherwise marks "no clear picture" |
| 3 | Sort out unclear lines | "Isme daalo" with two pans, an ingredient that belongs earlier without saying where, a promised "baad mein" that never happened, a move that failed its second opinion: resolves from frame and context, or asks |
| 4 | Ask the cook | Picks only the questions that matter (aim: 3 or fewer), merges similar ones, asks in her language with choices filled in and the clip attached; also up to 3 cook's-tip questions, asked as a beginner viewer would |
| 5 | Apply her answers | Updates the clean draft: vessel links, confirmed sensitive pinches, ingredients moved to the right step, texture targets, "to taste"; one answer can fix several lines |
| 6 | Check and publish | Runs the checker after every change; publishes only when everything passes; anything still unclear stays in her exact words |
| 7 | Learn for next time | Saves new words to her dictionary and confirmed vessel links and sizes to her kitchen set |
| 8 | Help the viewer match vessels (optional) | Shows the viewer her 2–3 vessels with frames, helps them pick their own matching ones, and shows the recipe in the viewer's vessels |

### Who does what in task 1 (identifying the katori)

The method itself is in "Measuring the katori against her own hand"; this table only shows the split.

| Step | Done by |
| --- | --- |
| Choose the time window before the pour | Agent; a tool fetches frames |
| Find knuckles, fit the rim oval, check the grip, correct a turned hand, calculate the ratio | Tools |
| Decide which frames to keep and whether the grip check agrees | Agent |
| Look at the spread of ratios; if they disagree, find out why with the vision tool and try another moment | Agent |
| Closest vessel in her kitchen set | Tool gives it; agent weighs it with her words ("badi katori") |
| Confident suggestion, or ask her | Agent |

Example: 8 frames give ratios from 1.2 to 2.0. The agent finds 3 with the hand turned too far and 2 with the thumb covering the rim, drops them, and the remaining 3 say 1.48–1.52. Her kitchen set has badi katori at about 1.5 and she said "badi katori", so it pre-fills "Badi katori ✓" and she confirms with one tap. (Numbers are an example.)

### Its tools

| Tool | Returns or does |
| --- | --- |
| find\_frames | Frames from a chosen time window |
| measure\_frame | Rim width, knuckle width, palm length, turning angle, ratio, quality flags |
| look\_at\_frame | A vision model's description: is the katori or pan visible, which grip, is the hand blocking it |
| compare\_frames | Sends several candidate frames to a vision model in one call and returns the clearest, with a one-line reason |
| compare\_to\_kitchen\_set | Closest known vessel and how close |
| group\_vessels\_in\_recipe | Which mentions in this recipe look like the same vessel |
| get\_open\_issues / get\_segment | Lines the checker flagged; her words, clip and frames for a line |
| get\_kitchen\_set / get\_dictionary | Her vessels and her words |
| ask\_cook | Saves questions with choices and clips for the review screen; the run then ends until she answers |
| apply\_answer | One typed change to the clean draft |
| run\_checker | Runs the full checker on the draft |
| publish | Publishes, but refuses while any check fails |

### Guardrails (in code, not left to the agent)

- Every number it uses must come from a tool result or her answer; the checker verifies where each value came from.
- It can suggest a vessel link; only her confirmation or her own words make it count for grams.
- publish refuses while any check fails; it never edits the as-recorded version.
- At most 6 correction questions per recipe (target 3), plus at most 3 cook's-tip questions counted separately, and about 20 tool calls; look\_at\_frame is used only when measurements disagree, and compare\_frames at most twice per cue, to keep cost down. Cook's-tip questions are limited to the fixed kinds listed in "Review prompts".
- It keeps a short note of why it decided, shown to the builder during testing.

### What the agent does not do

Speech to text (Transcribe), labelling every sentence (the labeller), measuring pixels, knuckles and angles (computer-vision tools), measuring utensil size (the AR capture at setup), turning "paune do" into 1.75 (the number parser), the final safety checks (the checker, which it cannot override), and cutting frames and clips (ffmpeg).

### Build order

The architecture doc's build order is the one to follow; this is the same plan seen from the agent's side.

- Day 1: upload, the part pipeline (Transcribe, labeller, checker) and a plain recipe page.
- Day 2: in-app recording in parts, the finish pipeline and join pass, the review screen, the agent's basics (questions, vessels, phases), and the misheard-amount checks.
- Day 3: the computer-vision tools (frames and clips, hand and rim measurement with the turned-hand correction), then the agent's katori identification and frame comparison; phase loops and the recipe card. AR setup last, half a day at most.
- Day 4: no new features. Fixes and the demo moment: a katori measured with AR during setup (or, without AR, sized from one answer), the agent identifying it from her hand in a recipe, one answer fixing three lines, the checker passing, the recipe publishing.
- This is a tight plan for one person. If AR is not working by the end of its half day, drop it: setup keeps plain photos and names, her hand in the video identifies each katori, and sizes come from one answer plus her hand on every phone.

## Model and cost

**Models**

- Labeller and second opinion: start with Nova Micro (about $0.035 in and $0.14 out per million tokens, US list price, secondary source in andaaz-shortlist.md). One recipe is about 7,000 tokens in and 2,000 out, roughly $0.0005 (estimate). Price is no longer the deciding factor; quality is.
- On 17 December run the labeller test sentences and 2–3 family clips through Nova Micro. Keep it if most labels are right and invented numbers are zero; otherwise move up (Nova Lite or Claude Haiku) and keep the cheapest that passes. Check structured-output support and region access for the chosen model.
- Frame comparison and look\_at\_frame need a model that accepts images, several per request (for example Nova Lite or Claude Haiku); Nova Micro handles text only.
- Stay on Bedrock rather than Groq: public APIs are allowed, but the project must use AWS and the demo must show it ([rules](https://www.wemakedevs.org/aws/rules)), "built on AWS" is a judging area, and the labeller and agent are the core of the product. Bedrock also keeps voice data inside AWS.

**Cost for the hackathon** (estimates)

| Part | Cost | Why |
| --- | --- | --- |
| Transcribe | Most of the total | About $0.006 a minute (US batch rate, secondary source; check the Mumbai price); charged per minute of audio, video or not |
| Bedrock labeller and agent | Cents to a few dollars | Nova Micro for text; a few image calls per cue for frames |
| Lambda (including ffmpeg) | About $0 | About 40 GB-seconds per recipe against an always-free 400,000 GB-seconds a month |
| Frames and clips in S3 | Cents | Roughly 20–30 MB per recipe |
| Original videos in S3 | The main storage cost | 100–500 MB each; small for a few dozen tests, grows if everything is kept |
| Uploading to S3 | Free | No charge for data coming in |
| AR capture at setup | About $0 | Runs in the browser; only results are saved |

The whole budget is $5 (see the architecture doc's $5 plan). Settings that keep it there:

- AWS Budgets alerts at $1, $3 and $4.50 of actual spend, plus one on forecast spend.
- An S3 lifecycle rule that deletes raw videos and other working files after 7 days.
- Separate upload and output folders, so saved frames never trigger the frame Lambda again.
- Avoid anything billed by the hour (NAT gateway, OpenSearch, SageMaker endpoints).

## Test plan

Every test from this doc, in one place. Numbers in the design are estimates until these pass.

**Before 17 December (learning only, no project code)**

- Phone check: install "Google Play Services for AR" from the Play Store; if the phone is not compatible, AR is out and the fallback is the plan.
- Open the public WebXR hit-test sample in Chrome on Android, on the kitchen counter: does the surface get detected quickly, and does the marker stay steady at the base edges of a box and a steel tumbler at 20–30 cm?
- Accuracy: measure a box and a steel tumbler with a ruler, then with any ARCore measuring app (same tracking as Chrome). Within about 5 mm on the tumbler: AR is solid. Around 1 cm or shaky: AR is dropped; katoris are identified from her hand and sized from one answer.
- Keep any experiment in a separate folder; write the project code fresh from 17 December, and mention the feasibility check in the write-up.
- Tilt band: with a sensor demo page in Chrome, hold the phone over a box and see how easily a 30–45° band is held, and how quickly a first-time person gets there.
- Install prompt: open a WebXR AR page on a phone without ARCore. Pass when nothing asks to install anything and the page can fall back quietly.

**Recording pipeline**

| Test | Setup | Pass when |
| --- | --- | --- |
| Labeller | 25–30 test sentences covering amounts, cues, texture targets, "aise", sensitive pinches, corrections, meanwhile prep and two pans | Most labels right; invented numbers zero |
| Checker | Plant wrong answers: an invented number, a skipped segment, a wrong ingredient | Every planted error caught |
| Out of order | 5–6 phrasings each for forgot, add now and later, plus a few genuinely ambiguous lines | Wrong moves zero; questions as few as possible |
| Sensitive amounts | Salt in sweets, hing, baking soda and similar lines | 100% flagged; no gram figure for a pinch |
| Upload | A 10-minute recipe | Time end to end; a few minutes expected |
| Frame cutting (day 1) | One real portrait phone video, ideally from an iPhone, with one "sunehra hone tak" step | The right frame and clip come out |
| Agent frame choice | 5 cue moments from real clips; pick yourself without seeing the agent's choice | You agree most of the time |
| Misheard amounts | 10 lines with dedh, dhai, sawa, paune and chutki, with and without the custom word list | Fewer mishearings with the list; every remaining one flagged with its clip, none turned into a wrong number. Add 5 lines where "der" means time ("thodi der pakao"): none of them may be flagged |
| Cook's tips | 5 draft recipes with untimed cues and "swad anusar" lines | At most 3 questions each, all of the fixed kinds, each about a real gap |
| Utensil setup | First upload on a phone with AR and on one without | Setup finishes before processing does; the phone without AR never asks to install anything |
| Recording in parts | A 30-minute recipe recorded in the app in three parts, screen kept on | No part stops early; a cue crossing two parts is labelled once; recipe ready within about 4 minutes of Finish |
| Card after review | A draft with an unsure katori, an unsure pan and an unsure done moment | Answers change only card text, phase labels and which already-cut clip is used; nothing is re-cut; no step is missing |

**Pans test**: four recordings. Dal with a tadka and a cashew garnish (three vessels, a transfer and a garnish); the same with the pans swapped between burners halfway ("isme" must still go to the right pan); aloo paratha (dough and filling as vessels); and a one-pan sabzi, which must look exactly as before. Pass when every ingredient ends in the right vessel, roles come out as tadka and garnish, and any disagreement became a question rather than a wrong assignment.

**Measuring utensils**

| Test | Setup | Pass when |
| --- | --- | --- |
| Shape | 8–10 real katoris, one capture each | Depth ÷ width matches a ruler; final volume matches the water method within the range |
| AR size | 3 katoris whose volume is known from water; the automatic move-back | The AR ranges contain the real volumes |
| Hand as ruler | 3 katoris of known volume, no AR size, one of them sized by her answer, held in her usual grip | The other two get ranges that contain their real volumes, or she is asked; with no known size at all, no size is given |
| Angle guide | 3 people who have not seen the app, one katori each | Each reaches green without help; the oval check agrees with the sensor |

**Identifying the katori (palm ratio)**

| # | Test case | Setup | Pass when |
| --- | --- | --- | --- |
| T1 | Thumb-and-little-finger grip (the usual grip) | 3 katoris, 5 short clips each, held by the rim with thumb and little finger | Thumb-to-little-finger span agrees with the rim oval width, and the ratios form 3 separate groups |
| T2 | Hand turned away | Same katoris, hand turned 20–60° from the camera | Corrected ratios land in the same group as face-on clips; frames turned past about 60° are skipped |
| T3 | Hand tipped forward or back | Same katoris, wrist tilted | Frames are detected and skipped, not corrected |
| T4 | Katori resting in her palm | Knuckles partly hidden under the katori | Unclear frames are skipped; if none are usable the app asks |
| T5 | Very small katori | A chutney-size katori, same grip | Either a correct group or a question, never a wrong link |
| T6 | Big bowl held with both hands | A large bowl | Uses whichever hand shows clear knuckles, or asks |
| T7 | Thumb tip hidden behind the katori | Camera angle hides the thumb | Falls back to the rim oval alone |
| T8 | Two katoris less than about 15% apart | Two similar sizes | The app asks with pictures rather than guessing |
| T9 | Phone close versus far | The same katori filmed at two distances | Same ratio within the agreed tolerance |
| T10 | Different camera angles, phone sideways | The same katori, phone rotated or tilted | Rim oval long axis gives the same width |

Across all cases, no wrong link ever produces grams. Run T1–T10 with plain code and with the agent: the agent is worth it if it gives more right links and fewer wrong ones, especially on T2, T4 and T7.

## Techniques considered

Every idea discussed so far, sorted by verdict. The test applied to each: does it add work for the cook, and does it guess?

| Technique | What it is | Verdict | Why |
| --- | --- | --- | --- |
| Exact words and Hindi number grammar | Read paune, dedh, sava, corrections, non-amounts exactly | Keep (core) | Certain, no effort, and where other apps fail |
| Variables per vessel | Store her units as K1, C1, P | Keep (core) | Exact copy of what she meant; no guessing |
| Ratios within one vessel | 2 K1 rice : 4 K1 water is 1:2 in any katori | Keep (core) | Certain and needs no measurement |
| Real units and printed packet weights | "200 gram", "aadha kilo", "ek packet" | Keep (core) | Certain |
| AI labeller with word positions | One structured Bedrock call labels every segment | Keep (core) | Handles new words; cannot skip or retype |
| Plain-code checker, both directions | Nothing invented, nothing dropped, heard right | Keep (core) | The safety net for the AI |
| Custom word list for amounts | Transcribe custom vocabulary of dedh, dhai, sawa, paune, paav, chutki | Keep | Fewer misheard amounts; small and targeted |
| Sense check and confidence check on amounts | Flag amounts that make no sense and low-confidence amount words, with her clip | Keep | A misheard word becomes a question, never a wrong number |
| Saved from her own words | "ek katori matlab 200 gram" fills K1 automatically | Keep | Exact, zero effort, but rare |
| Personal dictionary | Her words and names, started at setup and saved from her confirmations | Keep | Fewer questions over time; she never fills it in |
| Review prompts with memory | Ask with choices, save answers | Keep | The person who knows decides |
| Cook's-tip questions | The agent asks up to 3 questions a beginner viewer would ask, of fixed kinds | Keep | Answers that usually end up in video comments are in the recipe from the start |
| The agent | Decides, asks, fixes and learns on top of the tools | Keep (hackathon) | Judgement where plain code fails; guarded by the checker |
| Second opinion before moving a line | A cheap second AI call must agree | Keep | No silent wrong moves |
| Video frames and clips as evidence | Her pan beside each cue and amount | Keep (hackathon) | A fact from her own video, not an estimate |
| Agent compares frames | One vision call picks the clearest frame from the moment she confirmed | Keep (hackathon) | Better pictures without judging doneness |
| Utensil setup during upload | Photo, her name and group for each utensil, first time only | Keep (hackathon) | Sizes and names are known before the draft; runs while the file uploads, so she waits no longer |
| AR capture with move-back and angle guide | At setup: tilt into the 30–45° band, fit the rim to fixed lines, move back | Keep (primary) | Shape and approximate size with no reference object and no tapping |
| Palm ratio (computer vision) | Measure the katori against her hand just before she pours | Keep (hackathon) | Says which katori; gives a size only from a katori whose size is already known, never from a typical hand |
| Appearance matching with setup photos | Compare the frame with her setup photos | Keep (one clue) | Narrows the choice; never decides alone, because identical steel sets differ only in size |
| Asking her with context | Clip, her utensils, best guess, why unsure, grams for each answer | Keep (last option) | Only when AR and the palm ratio leave real doubt |
| Weight-per-ml table | Convert ml to grams per food | Keep | Property of the food, not a guess about her kitchen |
| Viewer matching vessels | The viewer picks their own vessels for hers | Optional | Useful for learners; not core to the demo |
| Viewer or family feedback | "Namak zyada tha" nudges estimates | Later | Useful once there are users |
| Live transcription | Transcribe while she speaks (streaming) | Later | Recording in 10-minute parts gets most of the speed without streaming; existing videos still upload |
| Counting whistle sounds | Detect real whistles in audio | Later | Her words are enough for now |
| Phone depth hardware (LiDAR, two cameras) | Depth from hardware | Later | Needs a native app; steel confuses it |
| Camera focus distance | Use where the lens is focused | Later, unverified | Native only, accuracy unknown |
| Phone standing on the table | Known lens height gives distance | Not chosen | Needs a table of phone models and EXIF; the AR step is simpler |
| Two-tap AR on the base | Tap the base edges on the detected table | Drop | Needs AR too, so it does not help phones without AR, and adds taps |
| Size tap (small, medium, large) | She picks a size bucket | Drop | Vague, and puts a judgement on her; her hand in the video does better |
| One-tap estimate ("holds about a tea cup?") | One question per kitchen, scaled by the palm ratio | Drop as a default | Kept only inside the last-option question with context |
| Self-calibration from packets in her videos | Known products read by text detection | Drop | Extra build work (text detection, a product size library) for a small gain |
| Water and cup calibration | Measure each vessel once with water and a measuring cup | Drop | Not built; every size stays approximate |
| Photo straight from the top | Depth from a top view, or AI depth | Drop | About ±2 cm on depth; steel defeats AI depth |
| Coin or A4 sheet as a reference | Known-size object beside the katori | Drop | Setup burden on the cook |
| Picture picker for katori size | "Which looks like yours?" | Drop | Replaced by AR at setup and her hand in the video |
| Groq for the AI | A non-AWS model API | Drop | Weakens "built on AWS"; voice data leaves AWS |
| Kitchen scale for the cook | Cook weighs her pinch, handful, spoon, katori | Drop | Puts hardware and effort on the cook |
| Counting from packets | Count katoris to empty a 1 kg packet | Drop | Still changes what the cook does |
| Typical vessel sizes as defaults | Assume a standard katori or spoon | Drop | A guess hidden as a number |
| Typical ranges per dish | Flag only amounts that look abnormal for the dish | Drop | Rests on assumed norms; brings ambiguity back |
| Working back from servings | Use "chaar logon ke liye" to size the katori | Drop | Portion sizes are assumptions |
| Fixed cooking rules | Assume rice always takes 2× water, and so on | Drop | Varies by rice and cook |
| Crowd-average vessel sizes | Pool creators' answers into defaults | Drop for now | Still a guess for any one kitchen |

## Honest limits, the hackathon claim and build scope

The product promises an exact recipe in the cook's own measures. Grams are an upgrade and always approximate: from AR at utensil setup, from her answer, or from her hand against a katori of known size.

**Limits to state openly**

- No app can learn the size of her katori from her voice alone. Sizes come from the AR capture at setup, her answer when she is asked, or her hand in her videos measured against a katori of known size.
- Every size is a range (about ±15–30% on volume from AR, an estimate). No size is exact, and none comes from a typical hand.
- Until a utensil has a size, the spoon-to-katori proportion stays unknown, and that is what balances salt and spices against the bulk.
- Even with exact sizes, powders give ranges, not single numbers, because of heaping and packing.
- Pinches, handfuls and counts stay as said unless someone measures them.
- AR size measuring works on Android phones in Chrome with ARCore; other phones never get an install prompt; their katoris are identified from her hand and sized from one answer.
- The AI cannot hear what Transcribe misheard, recover what she never said, or settle lines that are truly ambiguous; those go back to her.
- The gram figures in the test script are rough defaults for testing, not measured values.

**What to claim to the judges**

1. Every amount she said is captured exactly in her units, including Hindi fractions, corrections and words that aren't amounts. This can be scored strictly.
2. Nothing is invented. Every unknown is named, not hidden in a gram figure, and a plain-code checker catches every planted error.
3. Her utensils are measured with no coin, scale or reference object: an AR capture during setup gives approximate grams, and her hand in the video identifies her katoris and sizes them against the measured one. Show the before and after on stage.
4. Her own pan shows what "tel chhod de" looks like, picked by the agent from her video.

**What to build for the hackathon**

| Part | In scope |
| --- | --- |
| Exact capture, variables, ratios, two versions kept | Yes, core |
| Labeller, checker and review prompts with choices and memory | Yes, core |
| Upload flow, audio and video | Yes |
| Frames and clips for cues, amounts and "aise", picked by the agent | Yes |
| Out-of-order handling with second opinion | Yes |
| Texture targets and sensitive-amount flags | Yes |
| Utensil setup during upload: photo, name, group, AR size (Android Chrome) with the angle guide | Yes; if AR slips, sizes come from one answer plus her hand in the video |
| Palm ratio (which katori, and size relative to a katori of known size) | Yes, run by the agent; a question with context as the last option |
| Weight-per-ml conversion | Yes |
| The agent (Strands on Bedrock) | Yes |
| Misheard-amount checks (custom word list, sense check, confidence check) | Yes |
| Cook's-tip questions (up to 3, fixed kinds) | Yes |
| Recording in 10-minute parts, processed while she cooks; recipe card with phase loops | Yes; if in-app recording fails the phone test, upload with server splitting |

Not in the hackathon build: viewer feedback ("namak zyada tha"), live transcription while she records, counting whistle sounds, native-app depth hardware, and more than two pans at once.

The real scale stays with you as the builder: you weigh the test recipes to score accuracy. That is the experiment, not the product.

## Sources

- [Household spoon volumes, Falagas 2010 (EurekAlert)](https://www.eurekalert.org/news-releases/504122)
- [Katori size range (NTRO)](https://ntro.it.com/what-is-1-katori-size-understanding-indian-portion-measurements), cited in the Recording Recipes Today research doc
- [Archana's Kitchen weights and measures chart](https://archanaskitchen.com/w9h), cited in the same research doc
- Project research: research/andaaz-catalogue.md (cases M1, M3, M4, V1, V4, D1, D4), research/andaaz-shortlist.md, and the Recording Recipes Today research findings
- Pulao test run: Gnani TTS clip transcribed with Gnani Prisma v3.0 and parsed by andaaz\_test.py, 9 Dec 2026
- [Single-image portion estimation and scale ambiguity (arXiv 2602.05078)](https://arxiv.org/pdf/2602.05078)
- [Monocular depth on mirror-like surfaces (arXiv 2408.06083)](https://arxiv.org/html/2408.06083v1)
- [Device orientation events and permission (MDN)](https://developer.mozilla.org/docs/Web/API/Device_orientation_events)
- [Structured outputs on Amazon Bedrock (AWS docs)](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html)
- [Amazon Transcribe input formats (AWS docs)](https://docs.aws.amazon.com/transcribe/latest/dg/input.html)
- [Amazon Transcribe pricing](https://aws.amazon.com/transcribe/pricing/) and [US batch rate summary (secondary)](https://www.developersdigest.tech/models/speech/amazon)
- [Winter Hacks rules (WeMakeDevs)](https://www.wemakedevs.org/aws/rules)
- [AWS Lambda quotas (AWS docs)](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)
- [WebXR augmented reality browser support (caniuse)](https://caniuse.com/wf-webxr-ar)
- [WebXR raw camera access browser support (caniuse)](https://caniuse.com/wf-webxr-camera)
- [Mobile operating system share in India (Statcounter)](https://gs.statcounter.com/os-market-share/mobile/india/2012)
- [Custom vocabulary for Hindi-English transcripts in Amazon Transcribe (AWS blog)](https://aws.amazon.com/blogs/machine-learning/improve-transcription-accuracy-of-customer-agent-calls-with-custom-vocabulary-in-amazon-transcribe)
- [Amazon Transcribe FAQ: custom vocabularies (AWS)](https://aws.amazon.com/transcribe/faqs/)

"Assumption" and "estimate" mark anything not yet backed by a source or a test.
