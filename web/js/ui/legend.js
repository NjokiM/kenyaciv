// Legend panel: terrain key, categorical land cover, or a sequential data ramp.

import { css } from "../color.js";
import { esc, formatLensValue } from "../format.js";
import { rampFor, scaleNoteFor } from "./lenses.js";
import { LAND_NAMES, terrainSwatch } from "../render/terrain.js";

const UNKNOWN_SWATCH = "#1b2633";

function unknownRow() {
  return `<div class="unknown"><i style="background:${UNKNOWN_SWATCH}"></i>unknown — not measured, never zero</div>`;
}

export function renderLegend(root, lens, values = null) {
  const body = root.querySelector("#legend-body");
  const title = root.querySelector("#legend-title");
  const source = root.querySelector("#legend-source");

  if (!lens) {
    title.textContent = "Terrain";
    const items = [
      [10, LAND_NAMES[10]], [30, LAND_NAMES[30]], [40, LAND_NAMES[40]],
      [50, LAND_NAMES[50]], [80, LAND_NAMES[80]],
    ];
    body.innerHTML = items
      .map(([code, label]) => `<div class="cat"><i style="background:${terrainSwatch(code)}"></i>${esc(label)}</div>`)
      .join("") +
      `<div class="cat"><i style="background:#7a7967"></i>Highlands above 2,000 m</div>` +
      `<div class="cat"><i style="background:#e9e6d9"></i>Snow above 3,200 m</div>` +
      unknownRow();
    source.textContent = "ESA WorldCover 2021 · SRTM 30 m elevation";
    return;
  }

  title.textContent = lens.title;
  const ramp = rampFor(lens);
  if (ramp.categorical) {
    // Only key the classes this dataset actually assigns: ESA WorldCover has eleven, Kenya's cells
    // use eight, and a legend entry for a class that never appears sends the reader hunting for snow
    // that the 10 km grid never classified.
    const present = values
      ? new Set(Object.values(values).filter((v) => v != null).map((v) => Math.round(v)))
      : null;
    const entries = present ? ramp.legend.filter((e) => present.has(e.code)) : ramp.legend;
    body.innerHTML = entries
      .map((e) => `<div class="cat"><i style="background:${css(ramp.colorFor(e.code))}"></i>${esc(e.label)}</div>`)
      .join("") +
      (present && entries.length < ramp.legend.length
        ? `<div class="ramp-note">${entries.length} of ${ramp.legend.length} classes present</div>`
        : "") +
      unknownRow();
  } else {
    const lo = formatLensValue(lens, lens.min);
    const hi = formatLensValue(lens, lens.max);
    const stops = ramp.stops.map((c, i) => `${css(c)} ${(i / (ramp.stops.length - 1)) * 100}%`).join(", ");
    body.innerHTML =
      `<div class="ramp" style="background:linear-gradient(90deg,${stops})"></div>` +
      `<div class="ramp-labels"><span>${esc(lo)}</span><span>${esc(hi)}</span></div>` +
      `<div class="ramp-unit">${esc((lens.unit || "").trim())}</div>` +
      `<div class="ramp-note">${esc(scaleNoteFor(lens))}</div>` +
      unknownRow();
  }
  source.textContent = lens.source_label || lens.source_id || "";
}
