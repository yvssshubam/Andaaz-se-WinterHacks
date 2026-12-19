// What the browser remembers between visits: who she is (a random id, no login) and the recording
// in progress with its edit token, so a closed tab can be resumed. The token is handed out once, so
// it is kept after Finish too: without it she could never answer a question about her recipe.

const COOK_KEY = "andaaz.cook";
const RECIPE_KEY = "andaaz.recipe";
const EARLIER_KEY = "andaaz.earlier"; // finished recordings, with the edit tokens nobody else has

function randomHex(bytes) {
  const data = crypto.getRandomValues(new Uint8Array(bytes));
  return [...data].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// She tapped Finish on an earlier visit, every part arrived, and the server never heard of it.
export function shouldFinishNow(saved, state, unsentCount) {
  return Boolean(saved?.finish_tapped) && !state.offline && !state.finish_requested && unsentCount === 0
    && state.parts.length > 0 && state.parts.every((part) => part.upload_complete);
}

export class Session {
  constructor(storage = globalThis.localStorage) {
    this.storage = storage;
  }
  cookId() {
    let id = this.storage.getItem(COOK_KEY);
    if (!id) {
      id = randomHex(16);
      this.storage.setItem(COOK_KEY, id);
    }
    return id;
  }
  recipe() {
    const raw = this.storage.getItem(RECIPE_KEY);
    return raw ? JSON.parse(raw) : null;
  }
  saveRecipe(recipe) { this.storage.setItem(RECIPE_KEY, JSON.stringify(recipe)); }
  // A new recording takes the place of the finished one, which she can still open later.
  startRecipe(recipe) {
    const finished = this.recipe();
    if (finished?.finish_tapped) this.storage.setItem(EARLIER_KEY, JSON.stringify([...this.earlier(), finished]));
    this.saveRecipe(recipe);
  }
  earlier() { return JSON.parse(this.storage.getItem(EARLIER_KEY) ?? "[]"); }
  // Kept until the server has it, so a page closed too soon still finishes on the next visit.
  rememberFinish(tapped) {
    const saved = this.recipe();
    if (saved) this.saveRecipe({ ...saved, finish_tapped: tapped });
  }
  clearRecipe() { this.storage.removeItem(RECIPE_KEY); }
}
