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
  assert.ok(phone.button(S.resumeFinish) && phone.button(S.remove), phone.text);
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
