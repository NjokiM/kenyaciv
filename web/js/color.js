// Colour helpers — mirrors the palette rules in the pipeline docs.

export function parseHex(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

// Colour values travel as either a parsed [r, g, b] or a "#rrggbb" string (the RAMPS palette).
// Everything downstream funnels through this so a hex string never reaches pixel arithmetic.
export const toRGB = (c) => (typeof c === "string" ? parseHex(c) : c);

export const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

export const css = (c, a = 1) => {
  const [r, g, b] = toRGB(c);
  return a >= 1 ? `rgb(${r | 0},${g | 0},${b | 0})` : `rgba(${r | 0},${g | 0},${b | 0},${a})`;
};

// k > 0 lightens toward white, k < 0 darkens toward black (Karpathy's usaciv shading).
export const shade = (c, k) =>
  k >= 0 ? mix(c, [255, 255, 255], k) : mix(c, [0, 0, 0], -k);

export function desaturate(c, t) {
  const g = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
  return mix(c, [g, g, g], t);
}

export function rampColor(stops, t) {
  t = Math.min(1, Math.max(0, t));
  const f = t * (stops.length - 1);
  const k = Math.min(stops.length - 2, Math.floor(f));
  return mix(toRGB(stops[k]), toRGB(stops[k + 1]), f - k);
}

export const smoothstep = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// Sequential ramps; hue carries the meaning, not brightness alone.
//
// Three cartographic rules hold every ramp here to the same standard:
//   1. Grey and near-black mean "no data", never a value. No ramp may end near UNKNOWN_COLOR, or the
//      lowest reading would be indistinguishable from a county that was never measured.
//   2. Green means vegetation. A land-cover or crop reading may be green; an economic one may not, or a
//      wealthy county would read as fertile.
//   3. Warm ramps (cream -> gold -> orange -> red) mean magnitude. This is the choropleth convention for
//      income and product, and it survives greyscale because each ramp is monotonic in luminance.
export const RAMPS = {
  people: ["#f7f0d8", "#e2b23a", "#c96f2e", "#8f2d2d"],
  economy: ["#eef3e2", "#9ac36a", "#4c9462", "#1f5c50"],
  terrain: ["#1c2333", "#3e5a76", "#7d9bb0", "#d8cbb0", "#f2ead8"],
  nature: ["#f2d7c4", "#d88a5c", "#a34a4a", "#5c2330"],
  infrastructure: ["#dce7f2", "#89a8c9", "#4a6f9e", "#253c5e"],
  // YlGn: pale cream-green is a true 0% cropland, not a gap; deep green is the most cropped land.
  // Luminance 247 -> 204 -> 140 -> 77, so the rank survives greyscale and colour-vision deficiency.
  agriculture: ["#f5f9e6", "#b7d98a", "#5aa05f", "#1f5c3a"],
  // YlOrRd: the income convention. The dark end #8f2d2d sits at luminance 66, forty-two units clear of
  // UNKNOWN_COLOR (24), so the poorest county never reads as unmeasured.
  income: ["#fff7d6", "#f7c25c", "#e07b39", "#8f2d2d"],
};

// A lens may borrow a palette by name instead of wearing its group's. Only colour is overridden: the
// scale still follows the lens's own group, so cropland stays on a quantile scale (half the cells are
// exactly 0) and income stays on a log scale (a few counties carry most of the GDP). The map, the
// legend and the almanac all resolve through paletteFor, so no surface can describe a ramp the map is
// not wearing.
export const LENS_PALETTE = {
  cropland_pct: "agriculture",
  gcp_total: "income",
};

/** The palette a lens is drawn with: its own group's, unless it borrows another. */
export const paletteFor = (lens) => LENS_PALETTE[lens?.id] ?? lens?.group ?? "terrain";

// ESA WorldCover class colours (published class palette, fixed codes).
export const LANDCOVER_COLORS = {
  10: "#006400", 20: "#ffbb22", 30: "#ffff4c", 40: "#f096ff", 50: "#fa0000",
  60: "#b4b4b4", 70: "#f0f0f0", 80: "#0064c8", 90: "#0096c8", 95: "#00cf75", 100: "#fae6a0",
};

export const UNKNOWN_COLOR = "#14181f"; // null = no data, never a low value
