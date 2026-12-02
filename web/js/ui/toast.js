// Toast: one-line confirmation for share/copy actions.

let timer = null;

export function toast(message, ms = 2200) {
  const el = document.querySelector("#toast");
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => { el.hidden = true; }, ms);
}
