// Almanac: every county ranked by the active lens, one row each.
// Counties with no measurement sort to the bottom and read "unknown" — never zero.

import { esc, int, formatLensValue, compact } from "../format.js";
import { renderGuide } from "./guide.js";

export function renderAlmanac(root, { counties, lens, lensDoc, onPick, guide }) {
  const title = root.querySelector("#almanac-title");
  const sub = root.querySelector("#almanac-sub");
  const body = root.querySelector("#almanac-body");
  if (!title || !sub || !body) return;

  const values = lensDoc?.county_values ?? null;
  const valueOf = (c) => (lens ? values?.[c.id] : c.population) ?? null;

  // The guide is regenerated on every render so the lens it describes is always the lens on screen.
  // Its <details> wrapper lives in the markup and is never replaced, so the reader's open/closed
  // choice survives a lens change.
  if (guide) renderGuide(root, { ...guide, currentLens: lens });

  title.textContent = lens ? lens.title : "Population";
  const known = counties.filter((c) => valueOf(c) != null);
  const missing = counties.length - known.length;
  sub.textContent =
    `${counties.length} counties · ranked by ${lens ? lens.title.toLowerCase() : "population"}` +
    (missing ? ` · ${missing} with no measurement` : "");

  const head = root.querySelector("#almanac-list-head");
  if (head) head.textContent = `Every county, by ${lens ? lens.title.toLowerCase() : "population"}`;

  const rows = [...counties].sort((a, b) => {
    const va = valueOf(a), vb = valueOf(b);
    if (va == null && vb == null) return a.name.localeCompare(b.name);
    if (va == null) return 1;
    if (vb == null) return -1;
    return vb - va;
  });
  const max = Math.max(1e-9, ...rows.map((c) => valueOf(c) ?? 0));

  body.innerHTML =
    `<div class="alm-head"><span>#</span><span>County</span><span>${esc(lens ? lens.unit ?? "value" : "people")}</span></div>` +
    rows
      .map((c, k) => {
        const v = valueOf(c);
        const shown = v == null ? "unknown" : lens ? formatLensValue(lens, v) : int(v);
        const pct = v == null ? 0 : Math.max(0, Math.min(1, v / max)) * 100;
        return (
          `<button class="alm-row" data-county="${esc(c.id)}" title="${esc(c.name)}">` +
          `<span class="alm-rank">${v == null ? "–" : k + 1}</span>` +
          `<span class="alm-name">${esc(c.name)}</span>` +
          `<span class="alm-val${v == null ? " alm-unknown" : ""}">${esc(shown)}</span>` +
          (v == null ? "" : `<span class="alm-bar"><i style="width:${pct.toFixed(1)}%"></i></span>`) +
          `</button>`
        );
      })
      .join("");

  body.querySelectorAll("[data-county]").forEach((btn) => {
    btn.addEventListener("click", () => onPick(btn.dataset.county));
  });
}
