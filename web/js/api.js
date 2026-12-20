// The browser's side of the API. Only the edit token is sent, and never anywhere but the API.
import { API_URL } from "../config.js";
import { ApiError } from "./queue.js";

export class Api {
  constructor({ baseUrl = API_URL, fetchFunction = (...a) => globalThis.fetch(...a), token = () => null } = {}) {
    this.baseUrl = baseUrl;
    this.fetch = fetchFunction;
    this.token = token;
  }

  async _call(method, path, body) {
    const headers = {};
    if (body !== undefined) headers["content-type"] = "application/json";
    const token = this.token();
    if (token) headers["x-edit-token"] = token;
    const response = await this.fetch(this.baseUrl + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    }); // a network failure throws a TypeError here, which the queue treats as "try again"
    let answer = {};
    try { answer = await response.json(); } catch { /* an empty body */ }
    if (!response.ok) throw new ApiError(response.status, answer.error ?? "error");
    return answer;
  }

  // { utensil_count, model_setting }: the second says whether the privacy notice is needed
  gateInfo(cookId) { return this._call("GET", `/cooks/${cookId}/kitchen-set`); }
  createRecipe(body) { return this._call("POST", "/recipes", body); }
  state(recipeId) { return this._call("GET", `/recipes/${recipeId}`); }
  discardRecipe(recipeId) { return this._call("DELETE", `/recipes/${recipeId}`); }
  createPart(recipeId, body) { return this._call("POST", `/recipes/${recipeId}/parts`, dropEmpty(body)); }
  resume(recipeId, number, chunks) { return this._call("POST", `/recipes/${recipeId}/parts/${number}/resume`, { chunks }); }
  complete(recipeId, number, etags) { return this._call("POST", `/recipes/${recipeId}/parts/${number}/complete`, { etags }); }
  discardLast(recipeId) { return this._call("DELETE", `/recipes/${recipeId}/parts/last`); }
  finish(recipeId) { return this._call("POST", `/recipes/${recipeId}/finish`); }
  retryPart(recipeId, number) { return this._call("POST", `/recipes/${recipeId}/parts/${number}/retry`); }
  leaveOutPart(recipeId, number) { return this._call("POST", `/recipes/${recipeId}/parts/${number}/leave-out`); }
  review(recipeId) { return this._call("GET", `/recipes/${recipeId}/review`); }
  answer(recipeId, body) { return this._call("POST", `/recipes/${recipeId}/answers`, body); }
  saveName(recipeId, body) { return this._call("POST", `/recipes/${recipeId}/names`, body); }
  saveTitle(recipeId, title) { return this._call("POST", `/recipes/${recipeId}/english-title`, { title }); }
  publish(recipeId) { return this._call("POST", `/recipes/${recipeId}/publish`); }
  // Her kitchen (S12a). Every one of these but claimCook needs the cook token as this Api's token.
  claimCook(cookId) { return this._call("POST", `/cooks/${cookId}/claim`); }
  kitchen(cookId) { return this._call("GET", `/cooks/${cookId}/utensils`); }
  addUtensil(cookId, body) { return this._call("POST", `/cooks/${cookId}/utensils`, body); }
  changeUtensil(cookId, id, body) { return this._call("POST", `/cooks/${cookId}/utensils/${id}`, body); }
  removeUtensil(cookId, id) { return this._call("DELETE", `/cooks/${cookId}/utensils/${id}`); }
  sendSize(cookId, id, result) { return this._call("POST", `/cooks/${cookId}/utensils/${id}/size`, result); }
  weigh(cookId, id, body) { return this._call("POST", `/cooks/${cookId}/utensils/${id}/weighed`, body); }
  photoLink(cookId, id) { return this._call("POST", `/cooks/${cookId}/utensils/${id}/photo`); }
  photoDone(cookId, id, key) { return this._call("POST", `/cooks/${cookId}/utensils/${id}/photo/done`, { key }); }
  dictionary(cookId) { return this._call("GET", `/cooks/${cookId}/dictionary`); }
  saveWord(cookId, word, means) { return this._call("POST", `/cooks/${cookId}/dictionary`, { word, means }); }
  forgetWord(cookId, word) { return this._call("POST", `/cooks/${cookId}/dictionary/forget`, { word }); }
  takeBackFinish(recipeId) { return this._call("DELETE", `/recipes/${recipeId}/finish`); }
}

function dropEmpty(body) {
  return Object.fromEntries(Object.entries(body).filter(([, value]) => value !== null && value !== undefined));
}

// One chunk straight to S3. XMLHttpRequest, because only it reports upload progress.
export function putChunk(url, blob, onProgress = () => {}) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    request.timeout = 5 * 60 * 1000; // a slow uplink is patient, not broken
    request.upload.onprogress = (event) => onProgress(event.loaded);
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) {
        const etag = request.getResponseHeader("ETag");
        if (etag) resolve(etag);
        else reject(Object.assign(new Error("no ETag"), { status: 0 }));
      } else reject(Object.assign(new Error(`S3 ${request.status}`), { status: request.status }));
    };
    request.onerror = () => reject(Object.assign(new Error("network"), { status: 0 }));
    request.ontimeout = () => reject(Object.assign(new Error("timeout"), { status: 0 }));
    request.send(blob);
  });
}

// The engine waits here before every try: it does not spend retries while the tab is hidden or
// the screen is locked. It never waits for the network: offline counts as a failed try.
export function whenVisible() {
  if (document.visibilityState === "visible") return Promise.resolve();
  return new Promise((resolve) => {
    const listener = () => {
      if (document.visibilityState === "visible") {
        document.removeEventListener("visibilitychange", listener);
        resolve();
      }
    };
    document.addEventListener("visibilitychange", listener);
  });
}
