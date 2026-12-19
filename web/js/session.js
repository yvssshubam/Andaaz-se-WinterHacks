// What the browser remembers between visits: who she is (a random id, no login) and the recording
// in progress with its edit token, so a closed tab can be resumed. Nothing else is kept here.

const COOK_KEY = "andaaz.cook";
const RECIPE_KEY = "andaaz.recipe";

function randomHex(bytes) {
  const data = crypto.getRandomValues(new Uint8Array(bytes));
  return [...data].map((b) => b.toString(16).padStart(2, "0")).join("");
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
  clearRecipe() { this.storage.removeItem(RECIPE_KEY); }
}
