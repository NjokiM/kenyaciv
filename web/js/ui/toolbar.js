// Bottom toolbar: a floating segmented bar of lenses, with the full catalogue behind "Lenses".
// Mirrors the reference's toolbar; Kenya's unit of selection is the county, not the state.

import { esc } from "../format.js";

export const TOOLBAR = [
  { id: "terrain", label: "Terrain", icon: "⛰️" },
  { id: "population", label: "Population", icon: "👥" },
  { id: "gcp_total", label: "Income", icon: "🪙" },
  { id: "landcover", label: "Land cover", icon: "🌿" },
  { id: "elevation", label: "Elevation", icon: "▲" },
  { id: "cropland_pct", label: "Cropland", icon: "🌾" },
];

const IN_BAR = new Set(TOOLBAR.map((t) => t.id));

let POP = null;
let BAR = null;

export function buildToolbar(root, { lenses, groups, onPick }) {
  BAR = root.querySelector("#toolbar");
  POP = root.querySelector("#lens-pop");
  if (!BAR || !POP) return;

  const groupTitle = new Map((groups ?? []).map((g) => [g.id, g.title]));
  const all = [{ id: "terrain", title: "Painted terrain", group: null }, ...lenses];

  BAR.innerHTML =
    TOOLBAR.map(
      (t) =>
        `<button class="tb-item" data-id="${esc(t.id)}" title="${esc(t.label)}">` +
        `<i aria-hidden="true">${t.icon}</i><span>${esc(t.label)}</span></button>`,
    ).join("") +
    `<button class="tb-item tb-more" data-id="__more" title="All lenses">` +
    `<i aria-hidden="true">▤</i><span>Lenses</span><span class="chev">▾</span></button>`;

  POP.innerHTML = all
    .map(
      (l) =>
        `<button class="lp-item" data-id="${esc(l.id)}">` +
        `<span>${esc(l.title)}</span>` +
        `<span class="lp-group">${esc(groupTitle.get(l.group) ?? "Base")}</span></button>`,
    )
    .join("");

  BAR.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-id]");
    if (!btn) return;
    if (btn.dataset.id === "__more") {
      POP.hidden = !POP.hidden;
      return;
    }
    POP.hidden = true;
    onPick(btn.dataset.id);
  });

  POP.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-id]");
    if (!btn) return;
    POP.hidden = true;
    onPick(btn.dataset.id);
  });

  document.addEventListener("click", (e) => {
    if (POP.hidden) return;
    if (POP.contains(e.target) || BAR.contains(e.target)) return;
    POP.hidden = true;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") POP.hidden = true;
  });
}

export function setToolbarActive(id) {
  if (!BAR) return;
  for (const btn of BAR.querySelectorAll("[data-id]")) {
    const bid = btn.dataset.id;
    if (bid === "__more") {
      btn.classList.toggle("active", !IN_BAR.has(id) && id !== "__more");
    } else {
      btn.classList.toggle("active", bid === id);
    }
  }
  if (POP) {
    for (const btn of POP.querySelectorAll("[data-id]")) {
      btn.classList.toggle("active", btn.dataset.id === id);
    }
  }
}

/** Toolbar lens ids, in order — used for the 1–6 keyboard shortcuts. */
export const toolbarIds = TOOLBAR.map((t) => t.id);
