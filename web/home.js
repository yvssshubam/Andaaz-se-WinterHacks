// The home page's preview: the example card drawn by the recipe page's own code, never a picture of it.
import { renderCard } from "./recipe/card.js";

const holder = document.getElementById("preview");

async function showPreview() {
  try {
    const response = await fetch("fixtures/recipe-video.json");
    if (!response.ok) throw new Error(String(response.status));
    const card = await response.json();
    holder.replaceChildren(renderCard(card, { mediaBase: "fixtures/", factor: "1", preview: true }));
    holder.setAttribute("inert", "");
  } catch {
    holder.replaceChildren(Object.assign(document.createElement("p"), { className: "muted small", textContent: "The example could not be opened here." }));
  }
}

showPreview();
