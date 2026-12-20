// What she sees after Finish, and the notice before it. Every state, through the real page code.
import assert from "node:assert/strict";
import { test } from "node:test";
import { modelNoticeFor } from "../../web/js/notice.js";
import { canLeaveOut, progressKey, screenFor } from "../../web/js/progress.js";
import { S } from "../../web/js/strings.js";
import { FakePhone } from "./fake_page.mjs";

const part = (changes = {}) => ({ part_number: 1, status: "checked", upload_complete: true, retries_left: 2, left_out: false, failure_code: null, ...changes });
const state = (changes = {}, ...parts) => ({ status: "recording", finish_requested: true, parts: parts.length ? parts : [part()], ...changes });
const kind = (...args) => screenFor(state(...args)).kind;

test("every state the server can be in has a screen", () => {
  assert.equal(kind({}, part({ status: "processing" })), "parts_running");
  assert.equal(kind({}, part({ status: "retrying" })), "parts_running");
  assert.equal(kind({}, part({ status: "failed" })), "part_failed");
  assert.equal(kind({ status: "processing" }), "making");
  assert.equal(kind({ status: "finish_failed" }), "run_failed");
  assert.equal(kind({ status: "review" }), "ready");
  assert.equal(kind({}), "waiting");
});

test("a part she went on without, or one over 60 minutes, is not offered a retry", () => {
  assert.equal(kind({}, part({ status: "failed", left_out: true }), part({ part_number: 2 })), "waiting");
  assert.equal(kind({}, part({ status: "failed", failure_code: "over_60_minutes" })), "waiting");
});

test("she can go on without a part only while another part is good", () => {
  const bad = part({ status: "failed" });
  assert.equal(canLeaveOut(state({}, bad), bad), false);
  assert.equal(canLeaveOut(state({}, bad, part({ part_number: 2 })), bad), true);
  assert.equal(canLeaveOut(state({}, bad, part({ part_number: 2, status: "failed" })), bad), false);
});

test("the model being off or out of requests is a note and never a failure", () => {
  const limited = screenFor(state({ status: "review", model: "rules_only" }));
  assert.equal(limited.kind, "ready");
  assert.equal(limited.rulesOnly, true);
  assert.equal(screenFor(state({ status: "review", model: "off" })).rulesOnly, false);
  assert.equal(screenFor(state({ status: "review" })).rulesOnly, false); // the server says nothing yet
});

test("the screen is redrawn only when something she can see has changed", () => {
  const a = screenFor(state({ status: "processing" }));
  assert.equal(progressKey(a), progressKey(screenFor(state({ status: "processing", total_seconds: 99 }))));
  assert.notEqual(progressKey(a), progressKey(screenFor(state({ status: "review" }))));
});

// ---- the notice ----

test("the notice is there whenever a model is on, and says what leaves and what never does", () => {
  assert.equal(modelNoticeFor("on"), S.modelNotice);
  assert.equal(modelNoticeFor("off"), null);
  for (const unsure of [null, undefined, "", "maybe", "ON", 1]) assert.equal(modelNoticeFor(unsure), S.modelNotice, String(unsure));
  for (const word of ["spoken and typed words", "Groq", "outside AWS Sydney", "voice and video", "never sent"]) assert.ok(S.modelNotice.includes(word), word);
});

test("a new recording or upload cannot start without the notice in front of it", async () => {
  for (const start of [S.homeRecord, S.homeUpload]) {
    const phone = new FakePhone();
    await phone.visit();
    await phone.tap(start);
    assert.ok(phone.text.includes(S.modelNotice), `${start}: ${phone.text}`);
    assert.ok(phone.button(S.next));
  }
});

async function beforeRecording(gate) {
  const phone = new FakePhone();
  phone.gate = gate;
  await phone.visit();
  await phone.tap(S.homeRecord);
  return phone;
}

test("the notice goes only when the API says the model is off", async () => {
  assert.ok(!(await beforeRecording({ utensil_count: 1, model_setting: "off" })).text.includes(S.modelNotice));
  for (const gate of [{ utensil_count: 1, model_setting: "on" }, { utensil_count: 1 }, { utensil_count: 1, model_setting: "?" }]) {
    assert.ok((await beforeRecording(gate)).text.includes(S.modelNotice), JSON.stringify(gate));
  }
});

test("going on with an unfinished recording shows it too", async () => {
  const phone = new FakePhone();
  await phone.visit();
  await phone.tap(S.homeUpload);
  await phone.tap(S.next);
  await phone.tap(S.uploadInParts);
  await phone.pickFile();
  assert.ok(await phone.until(() => phone.recipe.parts[0]?.upload_complete));
  phone.recipe.whole = false;
  await phone.visit();
  assert.ok(phone.text.includes("unfinished") && phone.text.includes(S.modelNotice), phone.text);
});

// ---- after Finish ----

async function finished(changes, parts) {
  const phone = new FakePhone();
  await phone.visit();
  await phone.tap(S.homeUpload);
  await phone.tap(S.next);
  await phone.tap(S.uploadAllAtOnce);
  await phone.pickFile();
  assert.ok(await phone.until(() => phone.recipe.parts[0]?.upload_complete && phone.text.includes(S.tapFinish)));
  await phone.tap(S.finish);
  Object.assign(phone.recipe, changes);
  if (parts) phone.recipe.parts = parts;
  await phone.visit();
  return phone;
}

const screens = [
  ["parts still running", { status: "recording" }, [part({ status: "processing" })], S.workingOnParts],
  ["recipe being made", { status: "processing" }, null, S.makingRecipe],
  ["recipe ready", { status: "review" }, null, S.recipeReady],
  ["run failed", { status: "finish_failed" }, null, S.runFailed],
  ["part failed", { status: "recording" }, [part({ status: "failed" })], S.partFailed(1)],
  ["no speech", { status: "review" }, [part({ no_speech: true })], S.noSpeech(1)],
  ["rules only", { status: "review", model: "rules_only" }, null, S.rulesOnlyNote],
];

for (const [name, changes, parts, expected] of screens) {
  test(`${name}: says so in her words, and nothing says null`, async () => {
    const phone = await finished(changes, parts);
    assert.ok(phone.text.includes(expected), phone.text);
    assert.ok(!phone.text.includes("null") && !phone.text.includes("undefined"), phone.text);
    assert.ok(phone.text.includes(S.finishedSending));
  });
}

test("rules only is a note, in the quiet style, with no warning in the page", async () => {
  const phone = await finished({ status: "review", model: "rules_only" });
  const note = phone.root.find((e) => e.attributes?.class === "note" && e.textContent === S.rulesOnlyNote);
  assert.ok(note);
  assert.equal(phone.root.find((e) => e.attributes?.class === "warn" && e.textContent !== ""), null);
});

test("a failed part can be retried, and the server hears it", async () => {
  const phone = await finished({ status: "recording" }, [part({ status: "failed" }), part({ part_number: 2 })]);
  assert.ok(phone.text.includes(S.retriesLeft(2)));
  await phone.tap(S.retryPart);
  assert.equal(phone.count("POST /recipes/ID/parts/1/retry"), 1);
});

test("a failed part with no tries left cannot be retried, but can be left out or removed", async () => {
  const phone = await finished({ status: "recording" }, [part({ status: "failed", retries_left: 0 }), part({ part_number: 2 })]);
  assert.equal(phone.button(S.retryPart), null);
  assert.ok(phone.button(S.leaveOut));
  await phone.tap(S.leaveOut);
  assert.equal(phone.count("POST /recipes/ID/parts/1/leave-out"), 1);
});

test("the only part cannot be left out", async () => {
  const phone = await finished({ status: "recording" }, [part({ status: "failed" })]);
  assert.equal(phone.button(S.leaveOut), null);
  assert.ok(phone.button(S.retryPart));
});

test("a failed run can be tried again, and asks the server to Finish again", async () => {
  const phone = await finished({ status: "finish_failed" });
  const before = phone.count("POST /recipes/ID/finish");
  await phone.tap(S.tryAgain);
  assert.equal(phone.count("POST /recipes/ID/finish"), before + 1);
});

test("a refused retry says so, and the buttons stay", async () => {
  const phone = await finished({ status: "recording" }, [part({ status: "failed" }), part({ part_number: 2 })]);
  phone.refuse = (path) => path.endsWith("/retry");
  await phone.tap(S.retryPart);
  assert.ok(phone.text.includes(S.errorGeneric), phone.text);
  assert.ok(phone.button(S.retryPart));
});

test("the page looks again by itself and moves on when the recipe is ready", async () => {
  const phone = await finished({ status: "processing" });
  assert.ok(phone.text.includes(S.makingRecipe));
  const before = phone.count("GET /recipes/ID");
  phone.recipe.status = "review";
  await phone.tick(); // what the five second timer does
  assert.ok(phone.count("GET /recipes/ID") > before);
  assert.ok(await phone.until(() => phone.text.includes(S.recipeReady)), phone.text);
});

test("leaving the card stops it looking again", async () => {
  const phone = await finished({ status: "processing" });
  assert.equal(phone.timers.length, 1);
  await phone.tap(S.homeRecord);
  assert.equal(phone.timers.length, 0);
});

test("a ready recipe stops the looking", async () => {
  const phone = await finished({ status: "review" });
  assert.equal(phone.timers.length, 0);
});

// A part that was sent and failed cannot be removed alone: the server has no way to do that yet.
// So its card has no Remove, and the one button that removes anything says it removes it all.
const failedStates = [
  [part({ status: "failed" }), part({ part_number: 2 })],
  [part({ status: "failed", retries_left: 0 }), part({ part_number: 2 })],
  [part({ status: "failed" })],
  [part({ status: "failed", retries_left: 0 })],
];

for (const [index, parts] of failedStates.entries()) {
  test(`a failed part has no Remove of its own, only the clearly named one for everything (${index})`, async () => {
    const phone = await finished({ status: "recording" }, parts);
    assert.equal(phone.button(S.remove), null, phone.text);
    assert.ok(phone.button(S.removeAll));
    assert.ok(S.removeAll.includes("whole recording"));
    const failedCard = phone.root.find((e) => e.attributes?.class === "card" && e.textContent.includes(S.partFailed(1)));
    assert.equal(failedCard.find((e) => e.tag === "button" && [S.remove, S.removeAll].includes(e.textContent)), null);
  });
}

test("the button that removes the whole recording asks first and says it cannot come back", async () => {
  const phone = await finished({ status: "recording" }, failedStates[0]);
  await phone.tap(S.removeAll);
  assert.equal(phone.count("DELETE /recipes/ID"), 0); // nothing yet
  assert.ok(phone.text.includes(S.discardAllTitle) && phone.text.includes("Every part") && phone.text.includes("cannot be undone"), phone.text);
  assert.ok(phone.button(S.keep));
  await phone.tap(S.keep);
  assert.equal(phone.count("DELETE /recipes/ID"), 0);
});

test("a part still on this phone can be removed alone, after asking, and the other parts stay", async () => {
  const { UploadQueue } = await import("../../web/js/queue.js");
  const calls = [];
  const queue = new UploadQueue({ storage: { deleteSlices: async () => {}, deleteItem: async () => {} },
    api: { discardLast: async (id) => { calls.push(["discardLast", id]); } }, put: null });
  queue.run = () => {};
  queue.items = [{ id: 1, state: "sent" }, { id: 2, state: "failed", recipe_id: "r", server: { part_number: 2 } }];
  assert.equal(await queue.discard(2), true);
  assert.deepEqual(queue.items.map((i) => i.id), [1]);
  assert.deepEqual(calls, [["discardLast", "r"]]); // the last part only, never the recipe
});
