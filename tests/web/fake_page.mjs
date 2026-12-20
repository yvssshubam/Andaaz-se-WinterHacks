// Just enough of a browser to run web/js/app.js: a page, storage, a server and S3. No network.
// Where it matters it is as strict as a real one: replaceChildren(null) writes the word "null".

export class FakeElement {
  constructor(tag) { this.tag = tag; this.children = []; this.listeners = {}; this.attributes = {}; }
  addEventListener(name, listener) { (this.listeners[name] ??= []).push(listener); }
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...nodes) { this.children.push(...nodes.map((n) => (n instanceof FakeElement ? n : String(n)))); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  set textContent(text) { this.children = text === "" ? [] : [String(text)]; }
  get textContent() { return this.children.map((c) => (c instanceof FakeElement ? c.textContent : c)).join(""); }
  find(test) {
    if (test(this)) return this;
    for (const child of this.children) {
      const found = child instanceof FakeElement ? child.find(test) : null;
      if (found) return found;
    }
    return null;
  }
  click() { for (const listener of this.listeners.click ?? []) listener({ target: this }); }
  set src(address) { this.duration = 359; setTimeout(() => this.onloadedmetadata?.(), 0); }
}

function fakeIndexedDb() {
  const stores = { items: new Map(), slices: new Map() };
  const answer = (result) => { const request = { result }; setTimeout(() => request.onsuccess?.(), 0); return request; };
  const database = { transaction: (name) => ({ objectStore: () => ({
    put: (value, key) => { stores[name].set(String(key ?? value.id), structuredClone(value)); return answer(); },
    getAll: () => answer([...stores[name].values()]),
    delete: (key) => { stores[name].delete(String(key)); return answer(); },
  }) }) };
  return { open: () => answer(database) };
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let visits = 0;

export class FakePhone {
  constructor() {
    this.saved = new Map([["andaaz.cook", "testcook"]]);
    this.calls = [];
    this.recipe = { status: "recording", finish_requested: false, whole: true, total_seconds: 0, parts: [] };
    this.failFinish = false;
    this.finishError = null; // a code the server answers Finish with
    this.offline = false; // only for taking Finish back
    this.gate = null; // a test: what the kitchen-set route answers
    this.refuse = null; // a test: (path) => true makes that call answer 409
    this.timers = [];
    const set = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
    set("localStorage", {
      getItem: (key) => this.saved.get(key) ?? null,
      setItem: (key, value) => this.saved.set(key, value),
      removeItem: (key) => this.saved.delete(key),
    });
    set("indexedDB", fakeIndexedDb());
    set("IDBKeyRange", { bound: (from, to) => [from, to] });
    set("fetch", (address, options) => this._answer(address, options));
    set("setInterval", (run) => { const handle = { run, unref() {} }; this.timers.push(handle); return handle; });
    set("clearInterval", (handle) => { this.timers = this.timers.filter((t) => t !== handle); });
    set("XMLHttpRequest", class {
      upload = {};
      open() {}
      send() { setTimeout(() => { this.status = 200; this.onload(); }, 20); }
      getResponseHeader() { return "etag"; }
    });
    URL.createObjectURL = () => "blob:file";
    URL.revokeObjectURL = () => {};
  }

  // Opens the page, as after a reload: the storage and the server stay, the rest starts new.
  async visit() {
    this.timers = []; // a reload ends every timer of the page before it
    this.root = new FakeElement("main");
    this.page = {
      visibilityState: "visible", createElement: (tag) => new FakeElement(tag), getElementById: () => this.root,
      addEventListener() {}, removeEventListener() {},
    };
    Object.defineProperty(globalThis, "document", { value: this.page, configurable: true, writable: true });
    visits += 1;
    await import(`../../web/js/app.js?visit=${visits}`);
    await pause(30);
  }

  async _answer(address, options) {
    const path = address.replace(/^.*?\/(cooks|recipes)/, "/$1").replace(/[0-9a-f]{32}/, "ID");
    this.calls.push(`${options.method} ${path}`);
    let body = {};
    let status = 200;
    if (this.refuse?.(path)) { status = 409; body = { error: "refused" }; } else if (path.endsWith("kitchen-set")) body = this.gate ?? { utensil_count: 1 };
    else if (path === "/recipes") body = { recipe_id: "a".repeat(32), cook_id: "testcook", edit_token: "token" };
    else if (path.endsWith("/parts")) {
      this.recipe.parts.push({ part_number: 1, status: "uploading", seconds: 359, upload_complete: false });
      body = { part_number: 1, upload_urls: ["s3/1"] };
    } else if (path.endsWith("/complete")) Object.assign(this.recipe.parts[0], { upload_complete: true, status: "checked" });
    else if (path.endsWith("/finish") && options.method === "DELETE") {
      if (this.offline) throw new TypeError("offline");
      if (this.recipe.status !== "recording") { status = 409; body = { error: "recipe_not_recording" }; }
      else this.recipe.finish_requested = false;
    } else if (path.endsWith("/finish")) {
      if (this.finishError) { status = 409; body = { error: this.finishError }; } else if (this.failFinish) { status = 409; body = { error: "refused" }; } else this.recipe.finish_requested = true;
    } else if (/\/parts\/\d+\/(retry|leave-out)$/.test(path)) body = { status: "recording" };
    else body = structuredClone(this.recipe);
    return { ok: status < 400, status, json: async () => body };
  }

  async tick() { for (const timer of [...this.timers]) await timer.run(); await pause(10); }
  get text() { return this.root.textContent; }
  button(label) { return this.root.find((e) => e.tag === "button" && e.textContent === label); }
  async tap(label) {
    for (let wait = 0; wait < 40 && !this.button(label); wait += 1) await pause(5);
    const found = this.button(label);
    if (!found) throw new Error(`no button "${label}" on: ${this.text}`);
    found.click();
    await pause(30);
  }
  async pickFile() {
    const picker = this.root.find((e) => e.tag === "input");
    picker.files = [Object.assign(new Blob([new Uint8Array(100)]), { name: "dal.m4a", lastModified: 1 })];
    for (const listener of picker.listeners.change) listener();
  }
  async until(test) {
    for (let wait = 0; wait < 100 && !test(); wait += 1) await pause(5);
    return test();
  }
  count(call) { return this.calls.filter((c) => c === call).length; }
}
