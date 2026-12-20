// The review screen: every question on one page, then Publish. All text of a question comes from the
// server (code made it, never a model). The page only shows it and sends her tap or her words.
// Everything outside is handed in, so the tests run this very code without a browser.
import { S } from "./strings.js";

const LOOK_AGAIN_MS = 3000;

export async function startReview({ api, recipeId, h, button, show, notice, leave, wait = sleep }) {
  let drawn = null;
  let publishing = false;
  let open = true;
  const message = h("p", { class: "warn" });

  const act = async (call) => {
    message.textContent = "";
    try { await call(); } catch (error) {
      message.textContent = error.code === "answers_not_in_yet" ? S.answersGoingIn : S.errorGeneric;
      return;
    }
    await follow(true);
  };

  const answer = (key, body) => act(() => api.answer(recipeId, { question: key, ...body }));

  function question(q, also = []) {
    const typed = Object.assign(h("input", { type: "text", "aria-label": S.typeAnswer }), { value: "" });
    const options = q.buttons?.length ? q.buttons : (q.choices ?? []).map((one) => ({ value: one, text: one }));
    return h("div", { class: "card" },
      h("p", {}, q.text ?? q.about ?? ""),
      ...also.map((other) => h("p", { class: "note" }, other.text)),
      q.guess ? h("p", { class: "note" }, S.ourGuess(labelOf(options, q.guess))) : null,
      q.state === "answered" ? h("p", { class: "note" }, S.youAnswered(q.answer.typed ?? labelOf(options, q.answer.value))) : null,
      q.state === "skipped" ? h("p", { class: "note" }, S.youSkipped) : null,
      h("div", { class: "row" }, ...options.map((one) => button(one.text, () => answer(q.key, { tapped: one.value }),
        q.answer?.value === one.value ? "" : "quiet"))),
      h("label", {}, S.typeAnswer, typed),
      h("div", { class: "row" },
        button(S.sendAnswer, () => typed.value.trim() && answer(q.key, { typed: typed.value.trim() }), "quiet"),
        q.state === "open" ? button(S.skipQuestion, () => answer(q.key, { skipped: true }), "quiet") : null));
  }

  function nameCard(row) {
    const means = Object.assign(h("input", { type: "text" }), { value: "" });
    const save = (english) => english && act(() => api.saveName(recipeId, { word: row.word, means: english }));
    return h("div", { class: "card" },
      h("label", {}, S.englishFor(row.word), means),
      h("div", { class: "row" },
        row.guess ? button(row.guess, () => save(row.guess), "quiet") : null,
        button(S.save, () => save(means.value.trim()), "quiet")));
  }

  function section(title, nodes) {
    return nodes.length ? [h("h2", {}, title), ...nodes] : [];
  }

  function draw(data) {
    const applying = data.answers_applied < data.answers_saved;
    if (data.status === "published") {
      return show(h("h1", {}, S.publishedTitle),
        h("a", { class: "button", href: `recipe/index.html?id=${recipeId}` }, S.openRecipe),
        button(S.back, leaveReview, "quiet"));
    }
    const title = Object.assign(h("input", { type: "text" }), { value: data.english_title ?? "" });
    const ready = !applying && !publishing && data.blocking_open === 0;
    const publish = button(S.publish, async () => {
      await act(async () => { await api.publish(recipeId); publishing = true; });
    });
    if (!ready) publish.setAttribute("disabled", "");
    show(
      h("h1", {}, S.reviewTitle),
      data.title ? h("p", {}, data.title) : null,
      notice ? h("p", { class: "note" }, notice) : null,
      ...section(S.questionsTitle, data.cards.map((card) => question(card.question, card.also))),
      ...section(S.tipsTitle, data.tips.map((q) => question(q))),
      ...section(S.settledTitle, data.settled.map((q) => question(q))),
      ...section(S.notConfirmedTitle, data.not_confirmed.map((q) => question(q))),
      ...section(S.notUnderstoodTitle,
        data.not_understood.map((row) => h("p", { class: "card" }, `"${row.her_words}"`))),
      ...section(S.namesTitle, data.names_not_translated.map(nameCard)),
      h("label", {}, S.englishTitle, title),
      button(S.saveTitle, () => act(() => api.saveTitle(recipeId, title.value.trim())), "quiet"),
      applying ? h("p", {}, S.answersGoingIn) : null,
      publishing ? h("p", {}, S.publishing) : null,
      data.blocking_open > 0 ? h("p", { class: "note" }, S.answerFirst(data.blocking_open)) : null,
      data.publish_refused.length ? h("p", { class: "warn" }, `${S.publishRefused} ${data.publish_refused.join(" ")}`) : null,
      message, publish,
      button(S.back, leaveReview, "quiet"));
  }

  function leaveReview() {
    open = false;
    leave();
  }

  // Redrawn only when something changed, so what she is typing is not wiped by a look.
  // True while the server is still working on her tap.
  async function refresh(force = false) {
    let data;
    try { data = await api.review(recipeId); } catch {
      if (drawn === null) show(h("p", { class: "warn" }, S.errorGeneric), button(S.tryAgain, () => follow(true)), button(S.back, leaveReview, "quiet"));
      return drawn !== null && publishing;
    }
    if (publishing && (data.status === "published" || data.publish_refused.length)) publishing = false;
    const key = JSON.stringify([data, publishing]);
    if (open && (force || key !== drawn)) draw(data);
    drawn = key;
    return data.status !== "published" && (publishing || data.answers_applied < data.answers_saved);
  }

  // Looks again only while there is something to wait for, and never twice at once.
  let following = false;
  async function follow(force = false) {
    let waiting = await refresh(force);
    if (following) return;
    following = true;
    while (open && waiting) {
      await wait(LOOK_AGAIN_MS);
      if (open) waiting = await refresh();
    }
    following = false;
  }

  await follow(true);
}

const labelOf = (options, value) => options.find((one) => one.value === value)?.text ?? value;
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
