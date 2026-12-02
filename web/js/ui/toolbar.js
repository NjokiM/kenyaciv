// Bottom toolbar: a floating segmented bar of lenses, with the full catalogue behind "Lenses".
// Mirrors the reference's toolbar; Kenya's unit of selection is the county, not the state.

import { esc } from "../format.js";
import { RAMPS, paletteFor, toRGB, LANDCOVER_COLORS } from "../color.js";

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

// --- Hover tooltips ---------------------------------------------------------
// The ribbon icons report on hover: title, group, ramp, unit, range, source.
// Every fact comes from the lens record itself (source_label, group_title, ...)
// so the tooltip cannot drift from the almanac, which reads the same records.
// Hover/focus only: touch devices skip the tooltip entirely — a mouseenter
// firing just before a tap would flash garbage mid-click, and the almanac is
// one tap away.

let TIP = null;

function tipRoot() {
  if (!TIP) {
    TIP = document.createElement("div");
    TIP.className = "tb-tip";
    TIP.setAttribute("role", "tooltip");
    TIP.hidden = true;
    document.body.appendChild(TIP);
  }
  return TIP;
}

/** Whole-number below a thousand, K/M above — matches the almanac's ranges. */
function fmtNum(v) {
  if (v == null) return "—";
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(2).replace(/\.?0+$/, "")}M`;
  if (a >= 1e3) return `${Math.round(v / 1e3)}K`;
  return String(Number(v.toFixed(2)));
}

/** One sentence of the catalogue description — the tooltip hints, the almanac explains. */
function firstSentence(lens) {
  const s = String(lens?.description ?? "").replace(/`/g, "");
  const cut = s.indexOf(". ");
  return (cut === -1 ? s : s.slice(0, cut + 1)).trim();
}

/** Ramp strip + direction, resolved through paletteFor so the tooltip shows the ramp the map wears. */
function rampRowFor(lens) {
  if (lens?.id === "terrain") {
    return `<span class="tb-tip-dir">a painted base, not a measurement — lenses paint over it</span>`;
  }
  if (lens?.ramp === "categorical") {
    const classes = Object.entries(LANDCOVER_COLORS)
      .filter(([code]) => code !== "95" && code !== "100")
      .slice(0, 7)
      .map(([, hex]) => `<i style="background:${hex}"></i>`)
      .join("");
    return `<span class="tb-tip-ramp">${classes}</span><span class="tb-tip-dir">published classes — kinds of ground, not a ranking</span>`;
  }
  const stops = RAMPS[paletteFor(lens)] ?? RAMPS.terrain;
  const lum = (hex) => {
    const [r, g, b] = toRGB(hex);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const dark = lum(stops[stops.length - 1]) < lum(stops[0]);
  return (
    `<span class="tb-tip-ramp" style="background:linear-gradient(90deg,${stops.join(",")})"></span>` +
    `<span class="tb-tip-dir">ramp ${dark ? "darkens" : "lightens"} with the value</span>`
  );
}

function showTip(btn, lens, groupTitle) {
  if (!lens) return;
  const tip = tipRoot();
  const range =
    lens.min != null && lens.max != null ? `${fmtNum(lens.min)} – ${fmtNum(lens.max)}` : "—";
  tip.innerHTML =
    `<span class="tb-tip-h"><i aria-hidden="true">${esc(TOOLBAR.find((t) => t.id === btn.dataset.id)?.icon ?? "")}</i>` +
    `<b>${esc(lens.title)}</b></span>` +
    `<span class="tb-tip-g">${esc(groupTitle ?? "Base map")}</span>` +
    rampRowFor(lens) +
    `<span class="tb-tip-meta"><span>${esc(lens.unit ?? "")}</span><span>${esc(range)}</span></span>` +
    `<span class="tb-tip-src">${esc(lens.source_label ?? "")}</span>` +
    `<span class="tb-tip-desc">${esc(firstSentence(lens))}</span>`;
  tip.hidden = false;
  const r = btn.getBoundingClientRect();
  const tr = tip.getBoundingClientRect();
  const left = Math.max(8, Math.min(window.innerWidth - tr.width - 8, r.left + r.width / 2 - tr.width / 2));
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.max(8, Math.round(r.top - tr.height - 8))}px`;
}

function hideTip() {
  if (TIP) TIP.hidden = true;
}


export function buildToolbar(root, { lenses, groups, onPick }) {
  BAR = root.querySelector("#toolbar");
  POP = root.querySelector("#lens-pop");
  if (!BAR || !POP) return;

  const groupTitle = new Map((groups ?? []).map((g) => [g.id, g.title]));
  const all = [{ id: "terrain", title: "Painted terrain", group: null }, ...lenses];

  BAR.innerHTML =
    TOOLBAR.map(
      (t) =>
        `<button class="tb-item" data-id="${esc(t.id)}" aria-label="${esc(t.label)}">` +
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

  // Ribbon tooltips: each bar button reports its lens on hover or keyboard focus.
  const lensById = new Map(lenses.map((l) => [l.id, l]));
  BAR.querySelectorAll(".tb-item[data-id]:not([data-id='__more'])").forEach((btn) => {
    // Terrain has no catalogue record: it is the painted base, described locally.
    const lens =
      lensById.get(btn.dataset.id) ??
      (btn.dataset.id === "terrain"
        ? {
            id: "terrain",
            title: "Painted terrain",
            group_title: "Base map",
            ramp: "categorical",
            unit: "land cover + elevation",
            source_label: "ESA WorldCover 2021 · NASA SRTM",
            description:
              "Land cover hillshaded against elevation — the base every lens paints over. Terrain is a base, not a measurement.",
          }
        : null);
    if (!lens) return;
    btn.addEventListener("mouseenter", () => showTip(btn, lens, lens.group_title));
    btn.addEventListener("focus", () => showTip(btn, lens, lens.group_title));
    btn.addEventListener("mouseleave", hideTip);
    btn.addEventListener("blur", hideTip);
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
