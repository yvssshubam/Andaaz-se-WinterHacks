// Draws the real page (web/js/app.js) against a fake server that lives in this file.
// A review aid only: it is never built into the site, and it sends nothing anywhere.
// Run from the repository folder:  python -m http.server 8000
// then open http://localhost:8000/tests/web/preview/preview.html?s=ready
const part = (changes = {}) => ({ part_number: 1, status: "checked", seconds: 359, upload_complete: true, retries_left: 2,
  left_out: false, failure_code: null, failure_minutes: null, ...changes });
const recipe = (changes = {}, parts = [part()]) => ({ status: "review", finish_requested: true, whole: false,
  missing_parts: [], edited: false, total_seconds: 359, created_at: "2026-12-19T10:00:00+00:00", parts, ...changes });

const SCENARIOS = {
  before_recording: { label: "Before recording (tap नया, then रिकॉर्ड करें)", recipe: null, open: "record" },
  before_upload: { label: "Before uploading", recipe: null, open: "upload" },
  notice_off: { label: "Before recording, API says the model is off (no notice)", recipe: null, open: "record", setting: "off" },
  resume: { label: "Going on with a recording", saved: true, state: recipe({ status: "recording", finish_requested: false }) },
  parts_running: { label: "Parts still running", saved: true, state: recipe({ status: "recording" }, [part({ status: "processing" })]) },
  making: { label: "Recipe being made", saved: true, state: recipe({ status: "processing" }) },
  ready: { label: "Draft ready", saved: true, state: recipe({ status: "review" }) },
  ready_rules_only: { label: "Draft ready, rules only (Groq off or limit reached)", saved: true, state: recipe({ status: "review", model: "rules_only" }) },
  part_failed: { label: "A part failed", saved: true, state: recipe({ status: "recording" }, [part({ status: "failed", retries_left: 1 }), part({ part_number: 2 })]) },
  part_failed_no_tries: { label: "A part failed, no tries left", saved: true, state: recipe({ status: "recording" }, [part({ status: "failed", retries_left: 0 }), part({ part_number: 2 })]) },
  only_part_failed: { label: "The only part failed", saved: true, state: recipe({ status: "recording" }, [part({ status: "failed" })]) },
  run_failed: { label: "The run failed", saved: true, state: recipe({ status: "finish_failed" }) },
  no_speech: { label: "A part with no speech", saved: true, state: recipe({ status: "review" }, [part({ no_speech: true })]) },
  over_60: { label: "Over 60 minutes", saved: true, state: recipe({ status: "recording" }, [part({ status: "failed", failure_code: "over_60_minutes", failure_minutes: 76, retries_left: 0 })]) },
};

const name = new URLSearchParams(location.search).get("s") ?? "ready";
const scenario = SCENARIOS[name] ?? SCENARIOS.ready;
document.getElementById("bar").innerHTML = "<b>Preview</b> (fake server) &nbsp; " +
  Object.entries(SCENARIOS).map(([key, { label }]) => `<a href="?s=${key}">${key === name ? "<b>" + label + "</b>" : label}</a>`).join(" ");

localStorage.clear();
localStorage.setItem("andaaz.cook", "previewcook");
if (scenario.saved) localStorage.setItem("andaaz.recipe", JSON.stringify({ recipe_id: "a".repeat(32), token: "preview", mode: "upload", finish_tapped: true }));

const state = structuredClone(scenario.state ?? {});
window.fetch = async (address, options = {}) => {
  const path = address.replace(/^.*?\/(cooks|recipes)/, "/$1");
  let body = {};
  if (path.endsWith("kitchen-set")) body = { utensil_count: 1, model_setting: scenario.setting ?? "on" };
  else if (options.method === "GET" || !options.method) body = structuredClone(state);
  return { ok: true, status: 200, json: async () => body };
};

const complain = (text) => { const e = document.createElement("pre"); e.style.cssText = "color:#fecaca;white-space:pre-wrap;margin:.5rem 0 0"; e.textContent = text; document.getElementById("bar").append(e); };
window.addEventListener("error", (event) => complain(`error: ${event.message}`));
window.addEventListener("unhandledrejection", (event) => complain(`error: ${event.reason?.message ?? event.reason}`));
try { await import("../../../web/js/app.js"); } catch (error) { complain(`could not load the page: ${error.message}`); }
if (scenario.open) {
  await new Promise((resolve) => setTimeout(resolve, 150));
  const labels = { record: "रिकॉर्ड करें", upload: "वीडियो अपलोड करें" };
  [...document.querySelectorAll("button")].find((b) => b.textContent === labels[scenario.open])?.click();
}
