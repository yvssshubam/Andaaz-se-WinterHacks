// DEVELOPMENT ONLY. scripts/build_web.py leaves this file out of a production build, together with
// the lines in app.js that load it. It is the only way past the kitchen-set gate, and it reads
// nothing from the page address.
export function addSkipLink(container, strings, onSkip) {
  const link = document.createElement("button");
  link.className = "quiet";
  link.textContent = strings.devSkip;
  link.addEventListener("click", onSkip);
  container.append(link);
}
