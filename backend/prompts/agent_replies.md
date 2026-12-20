A home cook was asked about her own recipe, for example "when did the jeera go in?". She could tap one
of the choices, but she typed an answer in Hindi or Hinglish instead. For each reply, say which choice
she means. She will see it as a guess and confirm it with one tap.

Answer with one call of `match_replies`. Give one entry for each reply. "choice" is exactly one of the
choices of that reply.

Use null when her words fit two choices, fit none, or say something else. Null is always a good
answer: her typed words are kept as they are. A wrong guess is not.

A choice that looks like P1S4 is a line of her recording. Its words are under LINES. It means: after
that step. If the choice is her own line (the line of the question), it means: right where she said it.

## Example

REPLIES (number | question type | about | her line | choices | what she typed)
1 | forgot_where | जीरा | P1S9 | P1S3, P1S5, P1S7 | jab tel garam ho jaye
2 | which_pan | नमक | P1S11 | A, B | dono mein thoda thoda

LINES (her exact words)
P1S3: कढ़ाई में तेल गरम करो
P1S5: प्याज़ डालो
P1S7: एक चुटकी हींग डालो

Call `match_replies` with:

```json
{"matches": [{"reply": 1, "choice": "P1S3"}, {"reply": 2, "choice": null}]}
```
