// Lens catalogue access — reads web/data/catalog.json (metadata only, no values).

import { LANDCOVER_COLORS, RAMPS, paletteFor, rampColor, toRGB } from "../color.js";

let CATALOG = null;

export async function loadCatalog() {
  if (!CATALOG) {
    CATALOG = await (await fetch("data/catalog.json")).json();
  }
  return CATALOG;
}

export function lenses() {
  return CATALOG?.lenses ?? [];
}

export function lensById(id) {
  return lenses().find((l) => l.id === id) ?? null;
}

export function nation() {
  return CATALOG?.nation ?? {};
}

export function groups() {
  return CATALOG?.groups ?? [];
}

// Ramp for a lens: categorical lenses carry their own published legend
// (land cover); everything else is a sequential ramp chosen by group.
export function rampFor(lens) {
  if (lens.ramp === "categorical" && Array.isArray(lens.legend)) {
    const codes = lens.legend.map((e) => e.code);
    return {
      categorical: true,
      legend: lens.legend,
      stops: null,
      colorFor: (code) =>
        LANDCOVER_COLORS[code] ??
        LANDCOVER_COLORS[codes.reduce((b, k) => (Math.abs(k - code) < Math.abs(b - code) ? k : b), codes[0])],
    };
  }
  return { categorical: false, legend: null, stops: RAMPS[paletteFor(lens)] ?? RAMPS.terrain, colorFor: null };
}

// Kenya's cells are wildly skewed: population runs 269 -> 2.0M (three orders of magnitude), and half
// the country records 0% cropland while the rest climbs to 100%. A linear ramp puts 90% of the cells
// in its first fifth and the map reads as one flat colour, so each lens picks a domain that uses the
// whole ramp. The legend states which one, and the ends still show the real min/max.
const LOG_GROUPS = new Set(["people", "economy"]);

export const scaleKindFor = (lens) => (LOG_GROUPS.has(lens?.group ?? "") ? "log" : "quantile");

export const scaleNoteFor = (lens) =>
  scaleKindFor(lens) === "log" ? "log scale" : "quantile scale — equal cells per step";

// Returns t(value) -> [0, 1] for a lens, plus the legend note describing the domain.
export function makeScale(lens, values) {
  const kind = scaleKindFor(lens);
  if (kind === "log") {
    const lo = Math.log10(1 + Math.max(0, lens.min ?? 0));
    const hi = Math.log10(1 + Math.max(0, lens.max ?? 1));
    const span = Math.max(1e-9, hi - lo);
    return (v) => (Math.log10(1 + Math.max(0, v)) - lo) / span;
  }
  // Quantile: sort the known values once and place each value at its rank. Ties share a rank, so a
  // lens where half the cells are exactly 0 puts all of them on the floor instead of smearing them.
  const sorted = values.filter((v) => v != null).sort((a, b) => a - b);
  const n = sorted.length;
  if (!n) return (v) => (v - (lens.min ?? 0)) / Math.max(1e-9, (lens.max ?? 1) - (lens.min ?? 0));
  const lo = sorted[0];
  const hi = sorted[n - 1];
  return (v) => {
    if (v <= lo) return 0;
    if (v >= hi) return 1;
    // upper bound index of v, so ties land together
    let a = 0, b = n;
    while (a < b) {
      const m = (a + b) >> 1;
      if (sorted[m] <= v) a = m + 1;
      else b = m;
    }
    return (a - 1) / Math.max(1, n - 1);
  };
}

// Value -> [r, g, b]; null (unknown) stays null so the map can draw its own
// "no data" colour. Never maps unknown to the ramp floor.
export function valueRGB(lens, ramp, value, scale) {
  if (value == null) return null;
  if (ramp.categorical) return toRGB(ramp.colorFor(Math.round(value)));
  const t = scale ? scale(value) : 0;
  return rampColor(ramp.stops, Math.min(1, Math.max(0, t)));
}
