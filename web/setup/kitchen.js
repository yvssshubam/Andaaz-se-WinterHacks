// Utensil setup and her words (S12a). Plain screens, no styling. Everything outside the page is
// handed in, so the tests run this very code with a fake server, a fake AR capture and no browser.
import { S } from "../js/strings.js";
import { arAvailable, sendResult } from "./ar-step.js";

const GROUPS = [
  ["measures_with", S.groupMeasuresWith, ["katori", "chammach", "glass", "karchi", "cup"]],
  ["cooks_in", S.groupCooksIn, ["kadai", "tawa", "pan", "cooker", "patila"]],
  ["others", S.groupOthers, ["plate", "bowl", "other"]],
];
const ALL_KINDS = GROUPS.flatMap(([, , kinds]) => kinds);
const DEFAULT_KIND = "katori"; // a first pick she can change, not a claim about her picture

// A size is shown with its state, always. A range is never shown as one number.
export function sizeLine(size) {
  if (size.state === "approximate") return S.sizeApproximate(size.low, size.high);
  if (size.state === "said_by_cook") return S.sizeSaid(size.low, size.high);
  return S.sizeUnknown; // also "shape known, width unknown"
}

export async function startSetup({ root, api, session, loadCapture, xr, makeElement, leave, shrink, put }) {
  const cookId = session.cookId();
  const h = (tag, attributes = {}, ...children) => {
    const element = makeElement(tag);
    for (const [name, value] of Object.entries(attributes)) {
      if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
      else if (value === true) element.setAttribute(name, "");
      else if (value !== false && value != null) element.setAttribute(name, value);
    }
    element.append(...children.flat().filter((child) => child != null && child !== false));
    return element;
  };
  const show = (...nodes) => root.replaceChildren(...nodes.filter((node) => node != null && node !== false));
  const button = (label, onclick, className = "") => h("button", { type: "button", class: className, onclick }, label);
  const input = (type, placeholder = "") => Object.assign(h("input", { type, placeholder }), { value: "" });
  const guarded = (action) => async (...given) => {
    try { await action(...given); } catch (error) { showError(error); }
  };
  const showError = (error) => show(h("p", { class: "warn" }, S.kitchenError), button(S.tryAgain, () => list()), error.status === 403 ? h("p", {}, S.kitchenLocked) : null);

  let arOk = false;
  let current = { utensils: [], links: [] };

  async function ensureToken() {
    if (session.cookToken()) return true;
    try {
      session.saveCookToken((await api.claimCook(cookId)).cook_token);
      return true;
    } catch (error) {
      if (error.status === 409) return false; // claimed before; the token is not on this phone
      throw error;
    }
  }

  async function list() {
    show(h("p", {}, S.sending));
    current = await api.kitchen(cookId);
    const sections = GROUPS.map(([group, title]) => {
      const mine = current.utensils.filter((u) => u.group === group);
      return mine.length ? h("section", { class: "card" }, h("h2", {}, title), ...mine.map(utensilCard)) : null;
    });
    show(
      h("h1", {}, S.kitchenTitle), ...sections,
      current.links.length ? linksCard() : null,
      h("div", { class: "row" },
        button(S.addUtensil, () => addForm(DEFAULT_KIND), "quiet"),
        button(S.myWords, () => words(), "quiet")),
      current.utensils.length
        ? button(S.setupDone, leave)
        : h("p", { class: "note" }, S.addOneFirst),
    );
  }

  function utensilCard(u) {
    const measures = u.group === "measures_with";
    return h("div", { class: "card" },
      u.photo ? h("img", { src: `../${u.photo}`, alt: S.kindNames[u.kind], width: "96" }) : null,
      h("p", {}, [S.kindNames[u.kind], ...u.names].join(" · ")),
      measures ? h("p", {}, sizeLine(u.size)) : null,
      ...u.weighed.map((row) => h("p", { class: "note" }, S.weighedLine(row.food.join(" "), row.grams))),
      h("div", { class: "row" },
        measures && arOk ? button(S.measureIt, guarded(() => capture(u)), "quiet") : null,
        measures ? button(S.weighOne, () => weighForm(u), "quiet") : null,
        button(S.change, () => addForm(u.kind, u), "quiet"),
        button(S.remove, guarded(async () => { await api.removeUtensil(cookId, u.id); await list(); }), "danger")));
  }

  function linksCard() {
    return h("div", { class: "card" }, h("h2", {}, S.rememberedNames),
      ...current.links.map((link) => h("p", {}, `${link.name}: ${S.linkState[link.state]}`)));
  }

  // The AR step. Only reached when the capture code exists and this phone can run it (arOk).
  async function capture(u) {
    const container = h("div", {});
    show(h("h1", {}, S.kindNames[u.kind]), container, button(S.back, guarded(list), "quiet"));
    const { runCapture } = await loadCapture();
    await runCapture({
      kind: u.kind, container,
      onResult: guarded(async (result) => { await sendResult(api, cookId, u.id, result); await list(); }),
    });
  }

  // existing: the utensil being changed. Its kind can change only while it has no size (the server says).
  function addForm(startKind, existing = null) {
    let kind = startKind;
    const name = input("text", S.namePlaceholder);
    name.value = existing?.names.join(", ") ?? "";
    const picture = input("file");
    picture.accept = "image/*";
    const kinds = h("div", { class: "row" });
    const drawKinds = () => kinds.replaceChildren(...GROUPS.flatMap(([, , group]) => group)
      .map((one) => button(S.kindNames[one], () => { kind = one; drawKinds(); }, one === kind ? "" : "quiet")));
    drawKinds();
    show(
      h("h1", {}, S.whatIsThis), kinds,
      h("label", {}, S.whatDoYouCallIt, name),
      h("label", {}, S.takePhoto, picture),
      h("div", { class: "row" },
        button(S.save, guarded(async () => {
          const names = name.value.split(",").map((one) => one.trim()).filter(Boolean);
          const saved = existing
            ? await api.changeUtensil(cookId, existing.id, { names, ...(kind === existing.kind ? {} : { kind }) })
            : await api.addUtensil(cookId, { kind, names });
          const file = picture.files?.[0];
          if (file) await sendPhoto(saved.id, file);
          await list();
        })),
        button(S.back, guarded(list), "quiet")));
  }

  async function sendPhoto(utensilId, file) {
    const link = await api.photoLink(cookId, utensilId);
    const answer = await put(link.upload_url, await shrink(file));
    if (!answer.ok) throw new Error("picture not sent");
    await api.photoDone(cookId, utensilId, link.key);
  }

  // Level only: the form has no other fill to pick, and the server refuses one.
  function weighForm(u) {
    const food = input("text");
    const grams = input("number");
    show(h("h1", {}, S.kindNames[u.kind]), h("p", {}, S.weighHelp),
      h("label", {}, S.weighFood, food), h("label", {}, S.weighGrams, grams),
      h("div", { class: "row" },
        button(S.save, guarded(async () => {
          await api.weigh(cookId, u.id, { food: food.value.trim(), grams: Number(grams.value), fill: "level" });
          await list();
        })),
        button(S.back, guarded(list), "quiet")));
  }

  async function words() {
    const { words: saved } = await api.dictionary(cookId);
    const said = input("text");
    const means = input("text");
    show(h("h1", {}, S.myWords),
      ...saved.map((row) => h("div", { class: "card" }, h("p", {}, `${row.word} = ${row.means}`),
        button(S.forget, guarded(async () => { await api.forgetWord(cookId, row.word); await words(); }), "danger"))),
      h("label", {}, S.wordSaid, said), h("label", {}, S.wordMeans, means),
      h("div", { class: "row" },
        button(S.save, guarded(async () => {
          await api.saveWord(cookId, said.value.trim(), means.value.trim());
          await words();
        })),
        button(S.back, guarded(list), "quiet")));
  }

  try {
    if (!(await ensureToken())) return show(h("p", { class: "warn" }, S.kitchenLocked));
    arOk = await arAvailable(loadCapture, xr);
    const wish = session.takeSetupWish();
    await list();
    if (ALL_KINDS.includes(wish)) addForm(wish);
  } catch (error) {
    showError(error);
  }
}
