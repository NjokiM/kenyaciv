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

// Sequential ramps per lens group; hue carries the meaning, not brightness alone.
export const RAMPS = {
  people: ["#f7f0d8", "#e2b23a", "#c96f2e", "#8f2d2d"],
  economy: ["#eef3e2", "#9ac36a", "#4c9462", "#1f5c50"],
  terrain: ["#1c2333", "#3e5a76", "#7d9bb0", "#d8cbb0", "#f2ead8"],
  nature: ["#f2d7c4", "#d88a5c", "#a34a4a", "#5c2330"],
  infrastructure: ["#dce7f2", "#89a8c9", "#4a6f9e", "#253c5e"],
};

// ESA WorldCover class colours (published class palette, fixed codes).
export const LANDCOVER_COLORS = {
  10: "#006400", 20: "#ffbb22", 30: "#ffff4c", 40: "#f096ff", 50: "#fa0000",
  60: "#b4b4b4", 70: "#f0f0f0", 80: "#0064c8", 90: "#0096c8", 95: "#00cf75", 100: "#fae6a0",
};

export const UNKNOWN_COLOR = "#14181f"; // null = no data, never a low value
