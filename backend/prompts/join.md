# Join prompt (Nova Micro, one call after Finish)

A cook recorded one recipe in several parts. Each part was labelled on its own, so a line in
part 2 may belong to a line in part 1. You see every part on one timeline. Each segment shows
its full id (P2S3 is part 2, segment 3), its numbered words, and its label so far.

Answer by calling the tool `record_links` once. Its input schema is `join.schema.json`.

## You may only add links

- A link sets `linked_segment` on a segment whose `linked_segment` is still null, pointing at
  an **earlier segment in another part**.
- You cannot change anything else: not a type, a time tag, a pan letter, an item, a word
  position or her words. Code applies your links and then compares every label before and
  after; any other change is thrown away and reported.
- Point `evidence_words` at the words in `segment_id` that show the link. Never retype them.
- If you are not sure, add no link. A missing link becomes one question to the cook; a wrong
  link changes her recipe.

## The links to look for

| kind | segment_id is | linked_segment is |
| --- | --- | --- |
| `cue` | a done-when cue at the start of a part with no step before it in that part ("सुनहरा होने तक भुनो") | the step it belongs to, at the end of the part before, on the same pan |
| `correction` | a correction with no target in its own part ("सॉरी, डेढ़ चम्मच") | the amount it replaces: the last amount before it, or the last line with the same ingredient if she names one |
| `forgot` | "जीरा तो पहले डालना था" when the step it means is in an earlier part | that earlier step |
| `promise_kept` | the line where she adds what she promised ("धनिया डालो") | the promise ("बाद में धनिया डालेंगे") |
| `same_pan` | a line whose pan words ("इसमें", "उसी कढ़ाई में") continue a pan from an earlier part, with its own `linked_segment` still null | the line in the earlier part that named that pan |

Pans are followed by what is cooking in them, never by where they sit on the stove. A
`same_pan` link needs her words.

## Example

Timeline:

```text
P1S7 | 1:अब 2:इसमें 3:प्याज 4:डालो | step, now, add, pan A, items: [3]
P1S8 | 1:नमक 2:दो 3:चम्मच | ingredient_amount, now, add, items: [1] amount [2,3]
P2S1 | 1:सॉरी 2:नहीं 3:नहीं 4:डेढ़ 5:चम्मच | correction, linked_segment: null
P2S2 | 1:और 2:सुनहरा 3:होने 4:तक 5:भुनो | done_when_cue, look, linked_segment: null
```

Answer:

```json
{"links": [
  {"segment_id": "P2S1", "linked_segment": "P1S8", "kind": "correction", "evidence_words": [1, 2, 3]},
  {"segment_id": "P2S2", "linked_segment": "P1S7", "kind": "cue", "evidence_words": [2, 3, 4]}
]}
```

The cue goes to P1S7 (the onions), not P1S8: salt does not turn golden. If that were not
clear from her words, the right answer would leave P2S2 without a link.
