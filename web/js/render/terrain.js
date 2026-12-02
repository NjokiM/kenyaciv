// Terrain painting — a Karpathy-style strategy-map base drawn from ESA WorldCover shares and SRTM elevation.
// Every colour comes from data already in hexes.json; no invented geography.
//
// The visual language follows karpathy.ai/usaciv (MIT, © Andrej Karpathy): a flat 2D hex map, natural land-cover
// colours, and north-west hill-shading from the elevation grid (light from the upper left), never an extruded slab.

import { mix, parseHex, css, shade } from "../color.js";
import { hash01 } from "../hex.js";

// Land-cover colours, keyed by ESA WorldCover class. Muted, map-like greens and tans so the chrome
// (navy / gold / parchment) stays the loudest thing on screen.
const LAND = {
  10: "#4a6b34", // tree cover
  20: "#a2935c", // shrubland
  30: "#9cb055", // grassland
  40: "#c6ba5f", // cropland
  50: "#8c8780", // built-up
  60: "#b9ab94", // bare / sparse
  70: "#e8eef2", // snow and ice
  80: "#2d6d97", // permanent water
  90: "#4f7f68", // herbaceous wetland
  95: "#467a63", // mangroves
  100: "#8f9668", // moss and lichen
};

const ROCK = parseHex("#8e8b7b");
const SNOW = parseHex("#e9e6d9");
const UNKNOWN = parseHex("#2a2f36");
const WATER = parseHex("#2d6d97");
const DEEP_WATER = parseHex("#1b4266");

export const LAND_NAMES = {
  10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland",
  50: "Built-up", 60: "Bare / sparse", 70: "Snow and ice", 80: "Water",
  90: "Wetland", 95: "Mangroves", 100: "Moss and lichen",
};

export function shares(hex) {
  const raw = hex?.landcover;
  if (!raw || typeof raw !== "object") return null;
  const out = Object.entries(raw)
    .map(([k, v]) => [Number(k), Number(v)])
    .filter(([k, v]) => LAND[k] && Number.isFinite(v) && v > 0);
  if (!out.length) return null;
  const total = out.reduce((s, [, v]) => s + v, 0);
  return total > 0 ? out.map(([k, v]) => [k, v / total]) : null;
}

export function dominantCover(hex) {
  const s = shares(hex);
  if (!s) return null;
  return s.reduce((best, cur) => (cur[1] > best[1] ? cur : best))[0];
}

/** A hex is water when most of its WorldCover footprint is permanent water (class 80). */
export function isWater(hex) {
  return dominantCover(hex) === 80;
}

/** Blend cover shares, then let altitude push the highlands toward rock and snow. */
export function terrainColor(hex) {
  const s = shares(hex);
  const e = hex.elevation_m;
  if (!s) {
    // A gap in the WorldCover plate still has SRTM elevation: paint land, never a hole.
    if (e == null) return UNKNOWN.slice();
    if (e > 3200) return SNOW.slice();
    if (e > 2200) return ROCK.slice();
    if (e > 1300) return mix(parseHex("#46694c"), parseHex("#8e8b7b"), Math.min(0.6, (e - 1300) / 1900));
    return mix(parseHex("#6e7c4a"), parseHex("#a2935c"), Math.min(0.8, e / 1300));
  }
  let c = [0, 0, 0];
  for (const [code, w] of s) {
    const p = parseHex(LAND[code]);
    c = [c[0] + p[0] * w, c[1] + p[1] * w, c[2] + p[2] * w];
  }
  if (e != null) {
    if (e > 3200) c = mix(c, SNOW, Math.min(0.85, (e - 3200) / 1100 + 0.35));
    else if (e > 2200) c = mix(c, ROCK, Math.min(0.7, (e - 2200) / 1300));
    else if (e > 1300) c = mix(c, parseHex("#3f5f42"), Math.min(0.35, (e - 1300) / 2600));
  }
  return c;
}

/** Kenyan water: one calm tone. Elevation over lakes is sparse SRTM noise, not depth, so it never tints water. */
export function waterColor() {
  return WATER.slice();
}

/**
 * North-west hill-shading, one factor per hex (negative = darker, positive = lighter).
 * Same idea as the reference: compare each cell's elevation with its east/west and north/south neighbours and
 * light the slopes that face the upper left. Missing elevation is treated as absent data, never as sea level.
 */
export function computeHillShade(grid, hexes) {
  const n = hexes.length;
  const out = new Float32Array(n);
  const elev = hexes.map((h) => (h.elevation_m == null ? null : h.elevation_m));
  const R = grid.R;
  const W = grid.W;
  for (let i = 0; i < n; i++) {
    const z = elev[i];
    if (z == null) continue; // no data: leave this cell unshaded rather than pretending it is sea level
    const at = (d) => {
      const j = grid.neighbour(i, d);
      if (j < 0) return null;
      return elev[j] == null ? null : elev[j];
    };
    const e = at(0), w = at(3), nw = at(4), ne = at(5), se = at(1), sw = at(2);
    // East-west slope across the cell.
    let dzx = 0;
    if (e != null && w != null) dzx = e - w;
    else if (e != null) dzx = (e - z) * 2;
    else if (w != null) dzx = (z - w) * 2;
    // North-south slope: north neighbours are NW/NE, south neighbours SE/SW.
    const northVals = [nw, ne].filter((v) => v != null);
    const southVals = [se, sw].filter((v) => v != null);
    const north = northVals.length ? northVals.reduce((a, b) => a + b, 0) / northVals.length : z;
    const south = southVals.length ? southVals.reduce((a, b) => a + b, 0) / southVals.length : z;
    // Metres per kilometre; the sign is flipped so that a slope facing up-left reads bright.
    const illum = dzx / (2 * W) + (south - north) / (3 * R);
    out[i] = Math.max(-0.3, Math.min(0.3, illum * 0.022));
  }
  return out;
}

/** Apply the hill-shade and a whisper of per-cell grain to a land colour. */
export function shadeLand(rgb, shadeK, i) {
  const grain = (hash01(i, 7) - 0.5) * 0.05;
  return shade(rgb, shadeK + grain);
}

/** Small repeated motifs give the terrain texture without a visible honeycomb. */
export function paintTerrainDetail(ctx, hex, i, cx, cy, R) {
  // At country scale the hexes are 7 px across: motifs there are pure moire. Texture is a zoom reward.
  if (R < 9.5) return;
  const cover = dominantCover(hex);
  if (cover == null) return;
  const e = hex.elevation_m;
  const h = (salt) => hash01(i, salt);
  ctx.save();
  ctx.lineWidth = Math.max(0.5, R * 0.075);
  ctx.lineCap = "round";

  if (cover === 10 || cover === 95) {
    ctx.strokeStyle = "rgba(18,42,27,0.5)";
    for (let k = 0; k < 2; k++) {
      const x = cx + (h(11 + k) - 0.5) * R * 0.9;
      const y = cy + (h(21 + k) - 0.5) * R * 0.85;
      const s = R * 0.19;
      ctx.beginPath();
      ctx.moveTo(x, y - s);
      ctx.lineTo(x + s * 0.8, y + s * 0.7);
      ctx.lineTo(x - s * 0.8, y + s * 0.7);
      ctx.closePath();
      ctx.stroke();
    }
  } else if (cover === 40) {
    ctx.strokeStyle = "rgba(112,84,38,0.42)";
    for (let k = 0; k < 2; k++) {
      const x = cx + (h(31 + k) - 0.5) * R * 0.9;
      const y = cy + (h(41 + k) - 0.5) * R * 0.8;
      ctx.beginPath();
      ctx.moveTo(x - R * 0.24, y - R * 0.1);
      ctx.lineTo(x + R * 0.24, y - R * 0.1);
      ctx.moveTo(x - R * 0.24, y + R * 0.16);
      ctx.lineTo(x + R * 0.24, y + R * 0.16);
      ctx.stroke();
    }
  } else if (cover === 30 || cover === 20 || cover === 60) {
    ctx.fillStyle = "rgba(72,64,36,0.34)";
    for (let k = 0; k < 2; k++) {
      const x = cx + (h(51 + k) - 0.5) * R * 1.0;
      const y = cy + (h(61 + k) - 0.5) * R * 0.9;
      ctx.fillRect(x, y, R * 0.11, R * 0.11);
    }
  } else if (cover === 90) {
    ctx.strokeStyle = "rgba(213,238,244,0.42)";
    const y = cy + (h(71) - 0.5) * R * 0.5;
    ctx.beginPath();
    ctx.moveTo(cx - R * 0.35, y);
    ctx.quadraticCurveTo(cx, y - R * 0.16, cx + R * 0.35, y);
    ctx.stroke();
  } else if (cover === 50) {
    ctx.fillStyle = "rgba(22,28,38,0.5)";
    ctx.fillRect(cx - R * 0.16, cy - R * 0.16, R * 0.32, R * 0.32);
  }

  // Alpine peaks: SRTM above 2,600 m, drawn as pale triangles over the cover.
  if (e != null && e > 2600 && h(81) > 0.25) {
    const x = cx + (h(82) - 0.5) * R * 0.7;
    const y = cy + (h(83) - 0.5) * R * 0.6;
    const s = R * (e > 3600 ? 0.34 : 0.24);
    ctx.fillStyle = "rgba(238,236,224,0.78)";
    ctx.strokeStyle = "rgba(70,76,79,0.5)";
    ctx.beginPath();
    ctx.moveTo(x, y - s);
    ctx.lineTo(x + s * 0.9, y + s * 0.65);
    ctx.lineTo(x - s * 0.9, y + s * 0.65);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
  ctx.restore();
}

export const terrainSwatch = (code) => css(parseHex(LAND[code] ?? "#888888"));
