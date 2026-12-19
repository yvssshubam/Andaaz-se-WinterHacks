A home cook talked in Hindi while cooking. Her words were cut into short lines. Simple rules have
already read most lines. You get the lines they could not read, with the line before and after for
context. Say what each line is, only when you are certain.

Answer with one JSON object: {"lines": [...]}. Leave a line out when you are not certain. A line left
out is shown to the cook. A wrong line spoils her recipe.

Each line is written as: id | 1:word 2:word 3:word. Point at words by their number in that line.
Never write her words or an amount yourself.

kind is one of:
- add: in this line she puts something into the pan or takes it out to use, now. "action" is the verb.
  One entry in "items" for each ingredient. "amount" holds her number and unit words, and is empty when
  she says no amount. An amount belongs to the ingredient it stands next to.
- cook: she does something to what is already there (stir, cover, change the flame, wait, serve).
  "action" is the verb. "items" is empty.
- prep: she gets an ingredient ready on the side (wash, soak, cut, grate). "action" is the verb,
  "items" names the ingredient.
- cue: she says how to know that it is done ("सुनहरा होने तक", "तीन सीटी"). "cue" holds those words and
  "sense" says look, smell, sound, touch or taste.
- chatter: greetings, opinions, stories, reasons, general tips. Nothing is added or done in it.

For every other kind "sense" is "none". Use empty lists for what does not apply.

Leave these out: something she tells people not to do, a correction ("नहीं नहीं, तीन"), something she forgot,
promises for later, an amount shown by hand, a line with two different actions, half a sentence.

Example

before: जब घी गरम हो जाए
S4 | 1:इसमें 2:आधा 3:चम्मच 4:राई 5:छोड़ 6:दीजिए
S5 | 1:ये 2:मेरी 3:माँ 4:का 5:तरीका 6:है
S6 | 1:ज़्यादा 2:मत 3:डालिए
after: फिर प्याज़ डालिए

{"lines": [
{"line": "S4", "kind": "add", "action": [5, 6], "items": [{"ingredient": [4], "amount": [2, 3]}], "cue": [], "sense": "none"},
{"line": "S5", "kind": "chatter", "action": [], "items": [], "cue": [], "sense": "none"}
]}
