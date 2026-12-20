// Headless Chrome screenshots of the home, recipe and cook-mode pages at 390 px (SUI), over the DevTools
// protocol with Node's built-in WebSocket. Local only: start tests/web/preview/serve.py first, then
//   node tests/web/preview/screenshots.mjs docs/design/screens [dark]
// CHROME may be set to another Chrome or Edge executable.
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";

const OUT = process.argv[2];
const DARK = process.argv[3] === "dark";
const CHROME = process.env.CHROME ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const BASE = "http://127.0.0.1:8765/web/";
const PORT = 9333;
mkdirSync(OUT, { recursive: true });

const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT}`, "--no-first-run",
  `--user-data-dir=${process.env.TEMP}/andaaz-chrome-${Date.now()}`, "--autoplay-policy=no-user-gesture-required",
  "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

let ws; let id = 0; const waiting = new Map(); const logs = [];
async function connect() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) { ws = new WebSocket(page.webSocketDebuggerUrl); break; }
    } catch { /* not up yet */ }
    await pause(200);
  }
  await new Promise((r) => ws.addEventListener("open", r));
  ws.addEventListener("message", (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); }
    if (msg.method === "Runtime.exceptionThrown") logs.push("EXCEPTION " + JSON.stringify(msg.params.exceptionDetails.exception?.description ?? msg.params.exceptionDetails.text));
    if (msg.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(msg.params.type)) logs.push("CONSOLE " + msg.params.args.map((a) => a.value ?? a.description).join(" "));
    if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") logs.push("LOG " + msg.params.entry.text + " " + (msg.params.entry.url ?? ""));
  });
}
function send(method, params = {}) {
  const n = ++id;
  ws.send(JSON.stringify({ id: n, method, params }));
  return new Promise((r) => waiting.set(n, (msg) => r(msg.result ?? msg)));
}
async function run(expression) {
  const result = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) logs.push("EVAL " + JSON.stringify(result.exceptionDetails.exception?.description));
  return result.result?.value;
}
async function go(path) {
  await send("Page.navigate", { url: BASE + path });
  await pause(1800);
}
async function shot(name, fullPage = false) {
  let clip;
  if (fullPage) {
    const height = await run("document.documentElement.scrollHeight");
    clip = { x: 0, y: 0, width: 390, height: Math.min(height, 6000), scale: 1 };
  }
  const { data } = await send("Page.captureScreenshot", { format: "png", ...(clip ? { clip, captureBeyondViewport: true } : {}) });
  writeFileSync(`${OUT}/${name}.png`, Buffer.from(data, "base64"));
  console.log("saved", name);
}

await connect();
await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: DARK ? "dark" : "light" }] });
const suffix = DARK ? "-dark" : "";

await go("index.html");
await shot(`home${suffix}`);
await shot(`home-full${suffix}`, true);

await go("recipe/?id=demo-video");
await shot(`recipe-video-top${suffix}`);
await run(`(() => { const s = document.querySelector('#step-4'); const top = document.querySelector('.top').offsetHeight; window.scrollTo(0, s.getBoundingClientRect().top + scrollY - top - 8); })()`);
await pause(900);
await run(`document.querySelector('#step-4 .her-toggle').click()`);
await pause(300);
await shot(`recipe-video-cue${suffix}`);
await run(`document.querySelectorAll('.serv .round')[0].click()`);
await run(`document.querySelectorAll('.serv .round')[0].click()`);
await pause(200);
await run(`window.scrollTo(0, document.querySelector('.ings').getBoundingClientRect().top + scrollY - document.querySelector('.top').offsetHeight - 60)`);
await pause(600);
await shot(`recipe-video-scaled${suffix}`);
await run(`window.scrollTo(0, document.querySelector('#step-2').getBoundingClientRect().top + scrollY - document.querySelector('.top').offsetHeight - 8)`);
await pause(600);
await run(`document.querySelector('#step-2 .actions .chip:not(.timer)').click()`);
await pause(1200);
await shot(`recipe-video-watch${suffix}`);
await run(`document.querySelector('.obtn').click()`);
await run(`document.querySelector('.cook-start').click()`);
await pause(400);
await run(`document.querySelectorAll('.cnav .btn')[1].click(); document.querySelectorAll('.cnav .btn')[1].click(); document.querySelectorAll('.cnav .btn')[1].click();`);
await pause(900);
await shot(`cook-mode-video${suffix}`);

await go("recipe/?id=demo-audio");
await shot(`recipe-audio${suffix}`);
await run(`window.scrollTo(0, document.querySelector('#step-4').getBoundingClientRect().top + scrollY - 8)`);
await pause(400);
await shot(`recipe-audio-cue${suffix}`);
await run(`document.querySelector('.cook-start').click()`);
await pause(300);
await run(`document.querySelectorAll('.cnav .btn')[1].click()`);
await pause(300);
await shot(`cook-mode-audio${suffix}`);

console.log(logs.length ? logs.join("\n") : "no page errors");
ws.close();
chrome.kill();
process.exit(0);
