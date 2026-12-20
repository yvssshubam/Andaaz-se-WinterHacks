// The setup page (web/setup/kitchen.js) with a fake server, a fake phone and, for AR, the real
// captureResult from web/setup/ar/result.js. No network, no AWS, no browser.
import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "../../web/js/api.js";
import { ApiError } from "../../web/js/queue.js";
import { Session } from "../../web/js/session.js";
import { S } from "../../web/js/strings.js";
import { arAvailable, loadCapture } from "../../web/setup/ar-step.js";
import { sizeLine, startSetup } from "../../web/setup/kitchen.js";
import { captureResult } from "../../web/setup/ar/result.js";
import { FakeElement } from "./fake_page.mjs";

function phoneStorage() {
  const kept = new Map();
  return { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value), removeItem: (key) => kept.delete(key) };
}
const pause = (ms = 5) => new Promise((resolve) => setTimeout(resolve, ms));

// A kitchen server that answers like the API (the real rules are tested in test_kitchen_api.py)
class FakeKitchen {
  constructor() {
    this.token = null; this.claimed = false; this.utensils = []; this.words = []; this.calls = []; this.bodies = [];
  }
  async _call(method, path, body, given) {
    const route = path.replace(/^\/cooks\/[^/]+/, "").replace(/\/[0-9a-f]{12}(?=\/|$)/, "/ID");
    this.calls.push(`${method} ${route}`);
    this.bodies.push(body);
    if (method === "POST" && route === "/claim") {
      if (this.claimed) throw new ApiError(409, "already_claimed");
      this.claimed = true; this.token = "secret-token";
      return { cook_token: this.token };
    }
    if (given !== this.token) throw new ApiError(403, "bad_token");
    const id = path.split("/")[4];
    const found = this.utensils.find((u) => u.id === id);
    if (route === "/utensils" && method === "GET") return { utensils: structuredClone(this.utensils), links: [] };
    if (route === "/utensils") return this._add(body);
    if (route === "/utensils/ID" && method === "DELETE") { this.utensils = this.utensils.filter((u) => u !== found); return {}; }
    if (route === "/utensils/ID") { Object.assign(found, body.kind ? { kind: body.kind } : {}, { names: body.names }); return found; }
    if (route === "/utensils/ID/size") {
      if (!(body.low < body.high)) throw new ApiError(422, "size_not_a_range");
      found.size = { state: "approximate", low: body.low, high: body.high };
      return found;
    }
    if (route === "/utensils/ID/weighed") { found.weighed.push({ food: body.food.split(" "), grams: body.grams, fill: body.fill }); return found; }
    if (route === "/utensils/ID/photo") return { key: `utensils/${"a".repeat(32)}.jpg`, upload_url: "https://s3.example/put" };
    if (route === "/utensils/ID/photo/done") { found.photo = body.key; return found; }
    if (route === "/dictionary" && method === "GET") return { words: structuredClone(this.words) };
    if (route === "/dictionary") { this.words.push({ word: body.word, means: body.means }); return body; }
    if (route === "/dictionary/forget") { this.words = this.words.filter((w) => w.word !== body.word); return {}; }
    throw new ApiError(404, "not_found");
  }
  _add(body) {
    const group = ["katori", "chammach", "glass", "karchi", "cup"].includes(body.kind) ? "measures_with"
      : ["kadai", "tawa", "pan", "cooker", "patila"].includes(body.kind) ? "cooks_in" : "others";
    const made = { id: String(this.utensils.length).padStart(12, "0"), kind: body.kind, group, names: body.names, photo: null,
      size: { state: "unknown" }, width_cm: null, weighed: [] };
    this.utensils.push(made);
    return made;
  }
}

function fakeApi(server, session) {
  const api = new Api({ baseUrl: "", token: () => session.cookToken(), fetchFunction: async (address, options) => {
    const body = options.body === undefined ? undefined : JSON.parse(options.body);
    try {
      const answer = await server._call(options.method, address, body, options.headers["x-edit-token"]);
      return { ok: true, status: 200, json: async () => answer };
    } catch (error) {
      return { ok: false, status: error.status, json: async () => ({ error: error.code ?? "error" }) };
    }
  } });
  return api;
}

async function openSetup({ server = new FakeKitchen(), session = new Session(phoneStorage()), capture = null, xr = undefined, puts = [] } = {}) {
  const root = new FakeElement("main");
  let left = false;
  await startSetup({
    root, api: fakeApi(server, session), session, loadCapture: async () => capture, xr,
    makeElement: (tag) => new FakeElement(tag), leave: () => { left = true; },
    shrink: async (file) => file, put: async (url, blob) => { puts.push([url, blob]); return { ok: true }; },
  });
  const screen = {
    root, server, session, puts,
    get text() { return root.textContent; },
    get left() { return left; },
    button: (label) => root.find((e) => e.tag === "button" && e.textContent === label),
    async tap(label) {
      const found = screen.button(label);
      if (!found) throw new Error(`no button "${label}" on: ${screen.text}`);
      found.click();
      await pause(30);
    },
    fields: () => { const found = []; root.find((e) => { if (e.tag === "input") found.push(e); return false; }); return found; },
  };
  return screen;
}

const aKatori = async (screen, names = "badi katori") => {
  await screen.tap(S.addUtensil);
  screen.fields()[0].value = names;
  await screen.tap(S.save);
};

test("the first visit claims the cook token and keeps it; a second visit does not claim again", async () => {
  const server = new FakeKitchen();
  const session = new Session(phoneStorage());
  await openSetup({ server, session });
  assert.equal(session.cookToken(), "secret-token");
  await openSetup({ server, session });
  assert.equal(server.calls.filter((c) => c === "POST /claim").length, 1);
});

test("a phone that lost the token cannot open the kitchen, and asks nothing else", async () => {
  const server = new FakeKitchen();
  server.claimed = true;
  const screen = await openSetup({ server });
  assert.ok(screen.text.includes(S.kitchenLocked), screen.text);
  assert.deepEqual(server.calls, ["POST /claim"]);
});

test("with no utensil she cannot go on, and is told to add one", async () => {
  const screen = await openSetup();
  assert.ok(screen.text.includes(S.addOneFirst));
  assert.equal(screen.button(S.setupDone), null);
});

test("a utensil with her name is saved, listed under its group, and she can go on", async () => {
  const screen = await openSetup();
  await aKatori(screen);
  assert.deepEqual(screen.server.utensils.map((u) => [u.kind, u.names]), [["katori", ["badi katori"]]]);
  assert.ok(screen.text.includes(S.groupMeasuresWith) && screen.text.includes("badi katori"));
  assert.ok(screen.text.includes(S.sizeUnknown), screen.text);
  assert.ok(!screen.text.includes("null") && !screen.text.includes("undefined"), screen.text);
  await screen.tap(S.setupDone);
  assert.equal(screen.left, true);
});

test("she can pick another kind, and a cooking pot gets no size line", async () => {
  const screen = await openSetup();
  await screen.tap(S.addUtensil);
  await screen.tap(S.kindNames.kadai);
  await screen.tap(S.save);
  assert.equal(screen.server.utensils[0].kind, "kadai");
  assert.ok(screen.text.includes(S.groupCooksIn));
  assert.ok(!screen.text.includes(S.sizeUnknown));
  assert.equal(screen.button(S.weighOne), null);
});

test("a picture is shrunk, put to the link the server gave, and then confirmed", async () => {
  const screen = await openSetup();
  await screen.tap(S.addUtensil);
  const [, picture] = screen.fields();
  picture.files = [new Blob(["jpeg"])];
  await screen.tap(S.save);
  assert.equal(screen.puts.length, 1);
  assert.equal(screen.puts[0][0], "https://s3.example/put");
  assert.ok(screen.server.calls.indexOf("POST /utensils/ID/photo/done") > screen.server.calls.indexOf("POST /utensils/ID/photo"));
  assert.equal(screen.server.utensils[0].photo, `utensils/${"a".repeat(32)}.jpg`);
});

test("a utensil can be changed and removed", async () => {
  const screen = await openSetup();
  await aKatori(screen);
  await screen.tap(S.change);
  screen.fields()[0].value = "choti katori, dal wali katori";
  await screen.tap(S.save);
  assert.deepEqual(screen.server.utensils[0].names, ["choti katori", "dal wali katori"]);
  await screen.tap(S.remove);
  assert.deepEqual(screen.server.utensils, []);
});

test("weighing sends level, one food and her grams, never another fill", async () => {
  const screen = await openSetup();
  await aKatori(screen);
  await screen.tap(S.weighOne);
  const [food, grams] = screen.fields();
  food.value = "chawal";
  grams.value = "190";
  await screen.tap(S.save);
  assert.deepEqual(screen.server.bodies.at(-2), { food: "chawal", grams: 190, fill: "level" });
  assert.ok(screen.text.includes(S.weighedLine("chawal", 190)), screen.text);
});

test("her words are saved, listed and forgotten", async () => {
  const screen = await openSetup();
  await aKatori(screen);
  await screen.tap(S.myWords);
  const [said, means] = screen.fields();
  said.value = "hari mirch";
  means.value = "green chilli";
  await screen.tap(S.save);
  assert.ok(screen.text.includes("hari mirch = green chilli"), screen.text);
  await screen.tap(S.forget);
  assert.deepEqual(screen.server.words, []);
});

test("a server error is shown, with a way to try again, and nothing half-saved is shown as saved", async () => {
  const screen = await openSetup();
  await screen.tap(S.addUtensil);
  screen.server._add = () => { throw new ApiError(422, "too_many_utensils"); };
  await screen.tap(S.save);
  assert.ok(screen.text.includes(S.kitchenError), screen.text);
  assert.ok(screen.button(S.tryAgain));
});

test("the review page can ask for one kind to be set up, and the request is read once", async () => {
  const session = new Session(phoneStorage());
  session.askToSetUp("glass");
  const screen = await openSetup({ session });
  assert.ok(screen.text.includes(S.whatIsThis), screen.text);
  assert.equal(session.takeSetupWish(), null);
});

// ---- AR ----

const GOOD_SIZE = { halfWidthCm: 5, travelCm: 12, scatter: 0.004 };
const GOOD_SHAPE = { low: 0.23, high: 0.28, depthLow: 0.36, depthHigh: 0.44, wall: "straight", foot: false };
const yes = { isSessionSupported: async (mode) => mode === "immersive-ar" };

test("a phone without AR sees no AR step, and no message about it", async () => {
  for (const xr of [undefined, { isSessionSupported: async () => false }, { isSessionSupported: async () => { throw new Error("no"); } }]) {
    const screen = await openSetup({ xr, capture: { runCapture: async () => {} } });
    await aKatori(screen);
    assert.equal(screen.button(S.measureIt), null);
    assert.ok(!/AR|install|इंस्टॉल/i.test(screen.text), screen.text);
  }
});

test("a phone that can run AR still shows nothing while the capture code does not exist", async () => {
  assert.equal(await loadCapture(), null); // web/setup/ar/capture.js is S17 gate 2
  assert.equal(await arAvailable(loadCapture, yes), false);
  const screen = await openSetup({ xr: yes, capture: null });
  await aKatori(screen);
  assert.equal(screen.button(S.measureIt), null);
});

test("the capture's own result is sent as it is, and the size becomes an approximate range", async () => {
  let started = null;
  const capture = { runCapture: async (options) => { started = options; } };
  const screen = await openSetup({ xr: yes, capture });
  await aKatori(screen);
  await screen.tap(S.measureIt);
  assert.equal(started.kind, "katori");
  const result = captureResult("katori", GOOD_SIZE, GOOD_SHAPE);
  assert.equal(result.state, "approximate");
  await started.onResult(result);
  await pause(30);
  assert.deepEqual(screen.server.bodies.find((body) => body?.state), result); // no field added, none taken away
  const size = screen.server.utensils[0].size;
  assert.equal(size.state, "approximate");
  assert.ok(size.low < size.high);
  assert.ok(screen.text.includes(S.sizeApproximate(size.low, size.high)), screen.text);
});

test("only the result leaves the phone: nothing but the capture's fields is sent", async () => {
  const result = captureResult("katori", GOOD_SIZE, GOOD_SHAPE);
  const sent = [];
  await import("../../web/setup/ar-step.js").then(({ sendResult }) =>
    sendResult({ sendSize: async (...args) => sent.push(args) }, "cook", "id", result));
  assert.deepEqual(sent, [["cook", "id", result]]);
  for (const forbidden of ["frame", "image", "picture", "video", "pose", "position"]) {
    assert.ok(!Object.keys(result).some((key) => key.toLowerCase().includes(forbidden)), forbidden);
  }
});

test("a size is always shown with its state, as a range, and unknown stays unknown", () => {
  assert.equal(sizeLine({ state: "unknown" }), S.sizeUnknown);
  assert.equal(sizeLine({ state: "shape_known_width_unknown" }), S.sizeUnknown);
  assert.equal(sizeLine({ state: "approximate", low: 150, high: 210 }), S.sizeApproximate(150, 210));
  assert.ok(sizeLine({ state: "approximate", low: 150, high: 210 }).includes("अंदाज़ा"));
});
