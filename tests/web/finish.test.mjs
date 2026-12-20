// Finish, driven through the real page code. In live run 1 (2026-12-19) the upload arrived and the
// finish request never did, with nothing on the page to say so.
import assert from "node:assert/strict";
import { test } from "node:test";
import { shouldFinishNow } from "../../web/js/session.js";
import { S } from "../../web/js/strings.js";
import { FakePhone } from "./fake_page.mjs";

const FINISH = "POST /recipes/ID/finish";

async function uploaded() {
  const phone = new FakePhone();
  await phone.visit();
  await phone.tap(S.homeUpload);
  await phone.tap(S.next);
  await phone.tap(S.uploadAllAtOnce);
  await phone.pickFile();
  assert.ok(await phone.until(() => phone.recipe.parts[0]?.upload_complete && phone.text.includes(S.tapFinish)), phone.text);
  return phone;
}

test("when everything is sent the page says Finish is still to be tapped", async () => {
  const phone = await uploaded();
  assert.equal(phone.button(S.finish).attributes.class, ""); // the main button now, not a quiet one
  assert.equal(phone.count(FINISH), 0);
  assert.ok(!phone.text.includes("null"), phone.text);
});

test("a tap on Finish reaches the server", async () => {
  const phone = await uploaded();
  await phone.tap(S.finish);
  assert.equal(phone.recipe.finish_requested, true);
  assert.ok(phone.text.includes(S.finishedSending));
});

test("a tap on Finish reaches the server even when the page is hidden right after it", async () => {
  const phone = await uploaded();
  phone.page.visibilityState = "hidden";
  await phone.tap(S.finish);
  assert.equal(phone.recipe.finish_requested, true);
});

test("a Finish the server never got is sent on the next visit, once", async () => {
  const phone = await uploaded();
  phone.failFinish = true;
  await phone.tap(S.finish);
  assert.equal(phone.recipe.finish_requested, false);
  assert.ok(phone.text.includes(S.errorGeneric));
  assert.ok(!phone.text.includes("null"), phone.text);
  phone.failFinish = false;
  const before = phone.count(FINISH);
  await phone.visit();
  assert.ok(await phone.until(() => phone.recipe.finish_requested));
  assert.equal(phone.count(FINISH), before + 1);
});

test("after a failed Finish, back leads to the card with the other choices, not to another try", async () => {
  const phone = await uploaded();
  phone.failFinish = true;
  await phone.tap(S.finish);
  const before = phone.count(FINISH);
  await phone.tap(S.back);
  assert.ok(phone.button(S.resumeFinish) && phone.button(S.removeAll), phone.text);
  assert.equal(phone.count(FINISH), before);
});

test("without a tap nothing is finished on the next visit", async () => {
  const phone = await uploaded();
  await phone.visit();
  assert.ok(phone.button(S.resumeFinish), phone.text);
  assert.equal(phone.count(FINISH), 0);
});

test("going on with the recording takes back an earlier Finish", async () => {
  const phone = await uploaded();
  phone.failFinish = true;
  await phone.tap(S.finish);
  await phone.tap(S.back);
  await phone.tap(S.resumeContinue);
  phone.failFinish = false;
  await phone.visit();
  assert.ok(phone.button(S.resumeFinish), phone.text);
  assert.equal(phone.recipe.finish_requested, false);
});

const token = (phone) => JSON.parse(phone.saved.get("andaaz.recipe") ?? "null")?.token;

test("after Finish the edit token stays on the phone, through every later status", async () => {
  const phone = await uploaded();
  await phone.tap(S.finish);
  assert.ok(await phone.until(() => phone.text.includes(S.finishedSending)));
  assert.equal(token(phone), "token"); // the only way she can ever answer questions on her draft
  for (const status of ["recording", "processing", "review"]) {
    phone.recipe.status = status;
    await phone.visit();
    assert.ok(phone.text.includes(S.finishedSending), `${status}: ${phone.text}`);
    assert.equal(token(phone), "token", status);
  }
});

test("a finished recording is not called unfinished, and a new one can be started", async () => {
  const phone = await uploaded();
  await phone.tap(S.finish);
  await phone.visit();
  assert.ok(!phone.text.includes("unfinished"), phone.text);
  await phone.tap(S.homeUpload);
  await phone.tap(S.next);
  const earlier = JSON.parse(phone.saved.get("andaaz.earlier"));
  assert.deepEqual(earlier.map((r) => r.token), ["token"]); // the finished one is still hers
});

test("a recipe being made offers no way to go on recording or to delete it", async () => {
  const phone = await uploaded();
  await phone.tap(S.finish);
  phone.recipe.status = "processing";
  await phone.visit();
  assert.equal(phone.button(S.resumeContinue), null);
  assert.equal(phone.button(S.remove), null);
  assert.equal(phone.button(S.removeAll), null);
});

test("going on after the server has the Finish takes it back there first", async () => {
  const phone = await uploaded();
  phone.recipe.whole = false; // sent in parts, so there can be another one
  await phone.tap(S.finish);
  await phone.visit();
  await phone.tap(S.resumeContinue);
  assert.equal(phone.recipe.finish_requested, false);
  assert.equal(phone.count("DELETE /recipes/ID/finish"), 1);
});

test("when Finish cannot be taken back she is told, and nothing is recorded", async () => {
  const phone = await uploaded();
  phone.recipe.whole = false; // sent in parts, so there can be another one
  await phone.tap(S.finish);
  await phone.visit();
  phone.offline = true;
  await phone.tap(S.resumeContinue);
  assert.ok(phone.text.includes(S.gateCheckFailed), phone.text);
  assert.ok(phone.button(S.resumeContinue)); // she can try again
  assert.equal(phone.recipe.finish_requested, true);
});

test("when the recipe is already being made, going on shows that instead", async () => {
  const phone = await uploaded();
  phone.recipe.whole = false; // sent in parts, so there can be another one
  await phone.tap(S.finish);
  await phone.visit();
  phone.recipe.status = "processing"; // it started while this page was open
  await phone.tap(S.resumeContinue);
  assert.ok(phone.text.includes(S.finishedSending), phone.text);
  assert.equal(phone.button(S.resumeContinue), null);
});

test("a whole upload is never offered for deletion as if it were one unsent part", async () => {
  const phone = await uploaded();
  phone.finishError = "part_not_uploaded";
  await phone.tap(S.finish);
  assert.ok(phone.text.includes(S.errorGeneric), phone.text);
  assert.equal(phone.button(S.remove), null);
  assert.ok(phone.button(S.resend) && phone.button(S.back));
});

test("a finished whole upload has nothing to go on with, and can still be discarded", async () => {
  const phone = await uploaded();
  await phone.tap(S.finish);
  await phone.visit();
  assert.equal(phone.button(S.resumeContinue), null);
  assert.ok(phone.button(S.removeAll), phone.text);
});

test("a part is counted once when she comes back to it without a reload", async () => {
  const phone = await uploaded();
  phone.recipe.whole = false;
  await phone.tap(S.finish); // the card that follows Finish already offers to go on
  await phone.tap(S.resumeContinue);
  assert.ok(phone.text.includes(S.partSent(1)) && !phone.text.includes(S.partSent(2)), phone.text);
  assert.ok(phone.button(S.addPart(2)), phone.text);
});

test("starting a new recording never drops a part that was not sent", async () => {
  const { UploadQueue } = await import("../../web/js/queue.js");
  const queue = new UploadQueue({ storage: {}, api: {}, put: null });
  queue.items = [{ id: 1, state: "sent" }, { id: 2, state: "failed" }];
  queue.forgetSent();
  assert.deepEqual(queue.items.map((item) => item.id), [2]);
});

test("the pieces of one split upload are shown as the one file she sent", async () => {
  const phone = await uploaded();
  phone.recipe.parts = [1, 2, 3].map((n) => ({ part_number: n, status: "checked", seconds: 600, upload_complete: true }));
  await phone.visit();
  await phone.tap(S.resumeContinue);
  assert.ok(phone.text.includes(S.partSent(1)) && !phone.text.includes(S.partSent(2)), phone.text);
});

test("a remembered Finish waits for every part and for the server", () => {
  const saved = { finish_tapped: true };
  const state = (changes = {}) => ({ finish_requested: false, parts: [{ upload_complete: true }], ...changes });
  assert.equal(shouldFinishNow(saved, state(), 0), true);
  assert.equal(shouldFinishNow({}, state(), 0), false);
  assert.equal(shouldFinishNow(saved, state(), 1), false);
  assert.equal(shouldFinishNow(saved, state({ offline: true }), 0), false);
  assert.equal(shouldFinishNow(saved, state({ finish_requested: true }), 0), false);
  assert.equal(shouldFinishNow(saved, state({ parts: [] }), 0), false);
  assert.equal(shouldFinishNow(saved, state({ parts: [{ upload_complete: false }] }), 0), false);
});
