// The review screen with a fake server and no browser.
import assert from "node:assert/strict";
import { test } from "node:test";
import { startReview } from "../../web/js/review.js";
import { S } from "../../web/js/strings.js";

const h = (tag, attributes = {}, ...children) => ({
  tag, attributes: { ...attributes }, children: children.flat().filter(Boolean), textContent: "",
  setAttribute(name, value) { this.attributes[name] = value; },
});
const button = (label, onclick) => h("button", { onclick }, label);
const textOf = (node) => (typeof node === "string" ? node : [node.textContent, ...node.children.map(textOf)].join(" "));
const find = (nodes, label) => {
  for (const node of nodes) {
    if (typeof node === "string") continue;
    if (node.tag === "button" && node.children[0] === label) return node;
    const inside = find(node.children, label);
    if (inside) return inside;
  }
  return null;
};

const data = (extra) => ({
  status: "review", answers_saved: 0, answers_applied: 0, publish_refused: [], title: "", english_title: "",
  cards: [], tips: [], settled: [], not_confirmed: [], not_understood: [], names_not_translated: [], blocking_open: 0,
  ...extra,
});
const salt = { key: "amount/S2", text: "How much salt?", buttons: [{ value: "1", text: "1 spoon" }], blocking: true, state: "open" };

async function open(views) {
  const sent = [];
  let screen = [];
  const api = {
    review: async () => (views.length > 1 ? views.shift() : views[0]),
    answer: async (id, body) => sent.push(["answer", body]),
    publish: async () => sent.push(["publish"]),
  };
  let looks = 0;
  const wait = async () => { looks++; };
  await startReview({ api, recipeId: "r1", h, button, show: (...nodes) => { screen = nodes.filter(Boolean); }, leave() {}, wait });
  return { sent, looks: () => looks, screen: () => screen, text: () => screen.map(textOf).join(" ") };
}

test("an open blocking question holds Publish back, and a tap sends her answer", async () => {
  const page = await open([data({ cards: [{ question: salt, also: [] }], blocking_open: 1 })]);
  assert.equal(find(page.screen(), S.publish).attributes.disabled, "");
  assert.equal(page.looks(), 0, "nothing to wait for, so no polling");
  await find(page.screen(), "1 spoon").attributes.onclick();
  assert.deepEqual(page.sent, [["answer", { question: "amount/S2", tapped: "1" }]]);
});

test("Publish asks the server, and a published recipe gets its link", async () => {
  const page = await open([data(), data(), data({ status: "published" })]);
  assert.equal(find(page.screen(), S.publish).attributes.disabled, undefined);
  await find(page.screen(), S.publish).attributes.onclick();
  assert.deepEqual(page.sent, [["publish"]]);
  assert.match(page.text(), new RegExp(S.publishedTitle));
});
