// The setup page's entry. Everything it does is in kitchen.js, which the tests run with fakes.
import { Api } from "../js/api.js";
import { Session } from "../js/session.js";
import { startSetup } from "./kitchen.js";
import { loadCapture } from "./ar-step.js";

const session = new Session();
const api = new Api({ token: () => session.cookToken() });
startSetup({
  root: document.getElementById("app"), api, session, loadCapture, xr: globalThis.navigator?.xr,
  makeElement: (tag) => document.createElement(tag), leave: () => { globalThis.location.href = "../index.html"; },
  shrink: shrinkPhoto, put: (url, blob) => globalThis.fetch(url, { method: "PUT", headers: { "content-type": "image/jpeg" }, body: blob }),
});

// The phone's picture is large. Only what the page needs is kept: 1280 pixels on the long side.
async function shrinkPhoto(file) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("no picture"))), "image/jpeg", 0.8));
}
