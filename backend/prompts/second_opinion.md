# Second opinion prompt (Nova Micro, one call before any move)

Before an ingredient is moved to an earlier step, a second, separate call checks the
labeller's reading. You see only one sentence the cook said, the words the labeller quoted
as evidence, and one question. You do not see the recipe, the other labels or the reason the
labeller gave.

Answer by calling the tool `record_answer` once with `yes`, `no` or `unsure`. Its input schema
is `second_opinion.schema.json`.

## How to answer

- `yes` only if her sentence, read alone, clearly means what the question asks.
- `no` if it clearly does not ("अभी हम इसमें जीरा डालेंगे" adds jeera now; it was not forgotten).
- `unsure` if a person could not tell from this sentence alone ("चलो अब जीरा भी डाल देते
  हैं" could be a normal step or a late addition).
- Use only her words. Your own cooking knowledge (jeera usually goes in hot oil) is not
  evidence. When in doubt, answer `unsure`: she will then be asked, and nothing moves
  silently.

## Input format

```text
Sentence: अरे जीरा तो पहले डालना था
Quoted words: पहले डालना था
Question: Does this mean she forgot to add जीरा earlier?
```

Answer:

```json
{"answer": "yes"}
```

```text
Sentence: अभी हम इसमें जीरा डालेंगे
Quoted words: डालेंगे
Question: Does this mean she forgot to add जीरा earlier?
```

Answer:

```json
{"answer": "no"}
```
