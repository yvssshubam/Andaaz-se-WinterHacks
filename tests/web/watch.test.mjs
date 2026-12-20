import assert from "node:assert/strict";
import { test } from "node:test";
import { S } from "../../web/js/strings.js";
import { WATCH_ATTEMPTS, WATCH_INTERVAL_MS, failureNotice, watchAudioCheck } from "../../web/js/watch.js";

const state = (...parts) => ({ parts: parts.map((p) => ({ failure_code: null, failure_minutes: null, ...p })) });

function watcher(getState, extra = {}) {
  const sleeps = [];
  return { sleeps, run: () => watchAudioCheck({ getState, sleep: async (ms) => { sleeps.push(ms); }, ...extra }) };
}

test("the wait is five minutes in all", () => {
  assert.equal(WATCH_ATTEMPTS * WATCH_INTERVAL_MS, 5 * 60 * 1000);
});

test("when the audio check never answers in time she gets a calm message, not an error", async () => {
  const { run, sleeps } = watcher(async () => state({ status: "processing" }));
  const result = await run();
  assert.deepEqual(result, { kind: "timeout", notice: S.stillWorking });
  assert.equal(sleeps.length, WATCH_ATTEMPTS);
  assert.equal(S.stillWorking, "Your recording is being worked on. Check back in a little while.");
});

test("the timeout message is not the error text and carries no failure", async () => {
  const result = await watcher(async () => state({ status: "uploading" })).run();
  assert.notEqual(result.notice, S.errorGeneric);
  assert.ok(!("error" in result));
});

test("a server that cannot be reached gives the same calm message", async () => {
  const result = await watcher(async () => { throw new Error("offline"); }).run();
  assert.deepEqual(result, { kind: "timeout", notice: S.stillWorking });
});

test("an answer part-way through the wait ends it at once", async () => {
  let calls = 0;
  const { run, sleeps } = watcher(async () => { calls += 1; return state({ status: calls < 3 ? "processing" : "audio_ready" }); });
  assert.deepEqual(await run(), { kind: "checked" });
  assert.equal(sleeps.length, 2);
});

test("a part over 60 minutes is reported with the same message as the browser's own check", async () => {
  const result = await watcher(async () => state({ status: "failed", failure_code: "over_60_minutes", failure_minutes: 76 })).run();
  assert.deepEqual(result, { kind: "failed", notice: S.tooLong(76) });
  assert.equal(failureNotice(state({ status: "failed", failure_code: "over_60_minutes" })), S.tooLong(60));
  assert.equal(failureNotice(state({ status: "failed", failure_code: "something_else" })), null);
});
