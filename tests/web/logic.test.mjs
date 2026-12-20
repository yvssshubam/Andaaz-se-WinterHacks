import assert from "node:assert/strict";
import { test } from "node:test";
import { extensionOf, lengthProblem, minutesToClaim, timerView } from "../../web/js/recorder-logic.js";
import { S } from "../../web/js/strings.js";

test("the timer counts down from ten minutes and cues at nine", () => {
  assert.equal(timerView(0).text, "10:00");
  assert.equal(timerView(0).cue, null);
  assert.equal(timerView(539).cue, null);
  assert.equal(timerView(540).cue, "oneMinute");
  assert.equal(timerView(540).text, "01:00");
});

test("past ten minutes the timer counts up, asks her to stop at twelve, and never cuts her off before fourteen and a half", () => {
  assert.deepEqual([timerView(605).text, timerView(605).over], ["+00:05", true]);
  assert.equal(timerView(720).cue, "softCap");
  assert.equal(timerView(869).autoNext, false);
  assert.equal(timerView(870).autoNext, true);
  assert.ok(870 < 15 * 60, "the server refuses a part over 15 minutes");
});

test("a whole upload over 60 minutes is refused from its length, before any bytes go up", () => {
  assert.equal(lengthProblem(60 * 60), null);
  assert.deepEqual(lengthProblem(61 * 60), { kind: "tooLong", minutes: 61 });
  assert.deepEqual(lengthProblem(20 * 60, 45), { kind: "tooLong", minutes: 65 }); // a part added to what is there
  assert.equal(lengthProblem(10 * 60, 45), null);
});

test("a length the browser cannot read is not refused here; the server's audio step checks it", () => {
  for (const unreadable of [NaN, Infinity, 0, -5, undefined]) assert.equal(lengthProblem(unreadable), null);
  assert.equal(lengthProblem(NaN, 59), null);
  // the server is told all the room that is left, so it can never hold more than the cap
  assert.equal(minutesToClaim(NaN, 0), 60);
  assert.equal(minutesToClaim(NaN, 12.2), 47);
  assert.equal(minutesToClaim(NaN, 59.9), 1);
  assert.equal(minutesToClaim(NaN, 75), 1);
  assert.equal(minutesToClaim(300, 0), 5); // a known length is claimed exactly
});

test("only the formats on the list are accepted", () => {
  for (const name of ["a.mp4", "a.MOV", "voice.m4a", "x.mp3", "x.ogg", "x.wav", "x.webm"]) assert.ok(extensionOf(name), name);
  for (const name of ["a.exe", "a", "a.avi", "mp4"]) assert.equal(extensionOf(name), null, name);
});

function allStrings() {
  const found = [];
  for (const value of Object.values(S)) {
    if (typeof value === "function") found.push(value(3), value("a.mp4"), value(12), value({ part_number: 2 }.part_number));
    else if (typeof value === "object") found.push(...Object.values(value));
    else found.push(value);
  }
  return found;
}

test("no string has a double space, a stray space at the ends or an em dash", () => {
  for (const text of allStrings()) {
    assert.equal(typeof text, "string");
    assert.ok(!text.includes("  "), `double space in: ${text}`);
    assert.equal(text, text.trim(), `space at an end of: ${text}`);
    assert.ok(!text.includes("\u2014"), `em dash in: ${text}`);
  }
});

test("the texts the user approved word for word are unchanged", () => {
  assert.equal(S.gateButton, "Set up utensils");
  assert.equal(S.sending, "Sending...");
  assert.equal(S.partNotSent(3), "Part 3 was not sent");
  assert.equal(S.discardPart(3), "Part 3 has not been sent yet. If you remove it, this recording is lost. Parts already sent stay safe. A removed part cannot come back.");
  assert.equal(S.resend, "Send again");
  assert.equal(S.partStarted(3), "Part 3 started");
  assert.equal(S.resumeTitle(12), "You have an unfinished recording (12 minutes)");
});

test("the privacy notice is the exact approved sentence", () => {
  assert.equal(
    S.modelNotice,
    "To understand this recipe, your spoken and typed words (as text) may be sent to Groq, a service outside AWS Sydney. Your voice and video are never sent.",
  );
});

test("no string holds Devanagari, and the two removed keys are gone", () => {
  for (const text of allStrings()) assert.ok(!/[\u0900-\u097F]/.test(text), `Devanagari in: ${text}`);
  assert.equal(S.addAnotherName, undefined);
  assert.equal(S.photoSaved, undefined);
});
