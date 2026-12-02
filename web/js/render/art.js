// Cartographic finishing: sea, protected areas, road hierarchy, county names, city plates, water labels, scale bar.
// The language follows karpathy.ai/usaciv (MIT): bronze-and-gold city plates in serif small caps, parchment
// county names with a dark halo, a restrained road hierarchy and italic sea labels.

const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
const SANS = '-apple-system, "Segoe UI", system-ui, sans-serif';

// Frame metals for the city plates: [top, middle, bottom] of the bronze edge.
const BRONZE = ["#ecd08a", "#a8833f", "#4f3a1b"];
const GOLD = ["#fff4c4", "#e6bd55", "#8d6418"];

function rounded(ctx, x, y, w, h, r) {
  r = Math.min(r, h / 2, w / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

export function drawSea(ctx, cw, ch, ocean = "#0d2a47") {
  const g = ctx.createLinearGradient(0, 0, cw, ch);
  g.addColorStop(0, ocean);
  g.addColorStop(0.6, "#0b2340");
  g.addColorStop(1, "#091e37");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, cw, ch);
}

export function drawParks(view) {
  if (!view._overlays.parks) return;
  const { ctx } = view;
  ctx.save();
  const s = view.scale;
  ctx.fillStyle = "rgba(30,52,30,0.22)";
  ctx.strokeStyle = "rgba(236,208,142,0.28)";
  ctx.lineWidth = Math.max(0.7, Math.min(1.4, s * 0.4));
  for (const p of view._data.infrastructure?.parks ?? []) {
    for (const ring of p.rings ?? []) {
      if (ring.length < 3) continue;
      ctx.beginPath();
      ring.forEach(([x, y], k) => {
        const [px, py] = view._px(x, y);
        k === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      });
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
  }
  ctx.restore();
}

export function drawRoads(view) {
  const { ctx } = view;
  const infra = view._data.infrastructure;
  if (!infra) return;
  const kinds = new Map();
  for (const r of infra.roads ?? []) {
    if (!kinds.has(r.kind)) kinds.set(r.kind, []);
    kinds.get(r.kind).push(r);
  }
  const s = view.scale;
  // A restrained hierarchy: casings under a thin gold line, detail appearing only as you zoom in.
  const groups = [
    { show: view._overlays.roads, kinds: ["motorway", "trunk", "primary"], w: Math.max(0.8, Math.min(2.2, s * 0.9)), casing: "rgba(16,12,6,0.55)", line: "rgba(232,196,118,0.72)" },
    { show: view._overlays.roads && s > 1.1, kinds: ["secondary"], w: Math.max(0.6, Math.min(1.2, s * 0.4)), casing: null, line: "rgba(214,192,142,0.4)" },
    { show: view._overlays.rail, kinds: ["rail"], w: Math.max(0.7, Math.min(1.3, s * 0.45)), casing: null, line: "rgba(170,186,204,0.45)", dash: [3.5, 2.5] },
  ];
  // Inline world->px: px = x*s - ox. One ox/oy pair per frame beats a destructure per point.
  const ox = view._camera.x * s;
  const oy = view._camera.y * s;
  const camL = view._camera.x, camT = view._camera.y;
  const camR = camL + view.cw / s, camB = camT + view.ch / s;
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const g of groups) {
    if (!g.show) continue;
    const paths = g.kinds.flatMap((k) => kinds.get(k) ?? []);
    if (g.casing) {
      ctx.setLineDash([]);
      ctx.strokeStyle = g.casing;
      ctx.lineWidth = g.w + 1.2;
      ctx.beginPath();
      for (const r of paths) addPath(ctx, r, ox, oy, s, camL, camT, camR, camB);
      ctx.stroke();
    }
    ctx.setLineDash(g.dash ?? []);
    ctx.strokeStyle = g.line;
    ctx.lineWidth = g.w;
    ctx.beginPath();
    for (const r of paths) addPath(ctx, r, ox, oy, s, camL, camT, camR, camB);
    ctx.stroke();
  }
  ctx.restore();
}

/**
 * Append one road to the frame's shared path, culled by a cached world-space bounding box: a road whose
 * box is entirely off-camera contributes nothing. One stroke() per style group per frame, not one per road —
 * 4,400 individual strokes were 53 of the 161 ms a phone-sized frame cost.
 */
function addPath(ctx, r, ox, oy, s, camL, camT, camR, camB) {
  let box = r._bbox;
  if (!box) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const [x, y] of r.points) {
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
    box = r._bbox = [minX, minY, maxX, maxY];
  }
  if (box[2] < camL || box[0] > camR || box[3] < camT || box[1] > camB) return;
  const pts = r.points;
  ctx.moveTo(pts[0][0] * s - ox, pts[0][1] * s - oy);
  for (let k = 1; k < pts.length; k++) ctx.lineTo(pts[k][0] * s - ox, pts[k][1] * s - oy);
}

export function drawMarkers(view) {
  const { ctx } = view;
  if (view._overlays.airports) {
    for (const a of view._data.infrastructure?.airports ?? []) {
      const [px, py] = view._px(a.x, a.y);
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = a.kind === "international" ? "#ecd08e" : "#c3ccd6";
      ctx.fillRect(-2, -2, 4, 4);
      ctx.restore();
    }
  }
  if (view._overlays.hazards) {
    for (const e of view._data.hazards?.events ?? []) {
      if (e.x == null) continue;
      const [px, py] = view._px(e.x, e.y);
      ctx.strokeStyle = "rgba(224,110,80,0.75)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(px, py, 2.6, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
}

// ---- county names ---------------------------------------------------------------------------------------------

// Parchment lettering in serif capitals, rotated to the county's rough axis, de-cluttered. Small counties drop
// out before big ones when there is no room; the name of the county under the cursor always survives.
export function drawCountyNames(view) {
  if (!view.showLabels) return;
  const { ctx } = view;
  const Rpx = view.grid.R * view.scale;
  const alpha = Math.min(1, Math.max(0, (Rpx - 4) / 6));
  if (alpha <= 0.01) return;
  const px = Math.min(26, Math.max(11, Rpx * 0.9));
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  const spaced = "letterSpacing" in ctx;
  // Where the city plates will land: a county name that runs under a plate is deleted by it, so keep out.
  const cityBoxes = [...(view._data.cities?.cities ?? [])]
    .filter((c) => c.population != null)
    .sort((a, b) => b.population - a.population)
    .slice(0, Rpx > 16 ? 40 : 16)
    .map((c) => {
      const [mx, my] = view._px(c.x, c.y);
      return [mx - 62, my - 38, mx + 62, my - 1];
    });
  const counties = [...(view._data.counties?.counties ?? [])]
    .filter((c) => c.population != null && Array.isArray(c.centroid))
    .sort((a, b) => (b.population ?? 0) - (a.population ?? 0));
  const placed = [];
  const hovered = view._hover >= 0 ? view.hexes[view._hover]?.county_id : null;

  for (const c of counties) {
    const [lon, lat] = c.centroid;
    const [pxx, pyy] = view._px(...view.projection.forward(lon, lat));
    if (pxx < -80 || pyy < -30 || pxx > view.cw + 80 || pyy > view.ch + 30) continue;
    const text = String(c.name).toUpperCase();
    const size = px;
    ctx.font = `${size.toFixed(1)}px ${SERIF}`;
    const gap = size * 0.28;
    const tw = measureSpaced(ctx, text, gap);
    const angle = countyAngle(view, c);
    const cosA = Math.abs(Math.cos(angle)), sinA = Math.abs(Math.sin(angle));
    const bw = (tw * cosA + size * sinA) / 2 + 4, bh = (tw * sinA + size * cosA) / 2 + 4;
    const box = [pxx - bw, pyy - bh, pxx + bw, pyy + bh];
    const isHovered = c.id === hovered;
    if (!isHovered) {
      if (placed.some((p) => box[0] < p[2] && p[0] < box[2] && box[1] < p[3] && p[1] < box[3])) continue;
      if (cityBoxes.some((b) => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3])) continue;
    }
    placed.push(box);
    ctx.save();
    ctx.translate(pxx, pyy);
    ctx.rotate(angle);
    ctx.globalAlpha = alpha;
    ctx.font = `${size.toFixed(1)}px ${SERIF}`;
    ctx.lineWidth = Math.max(2, size * 0.16);
    ctx.strokeStyle = "rgba(10,7,3,0.72)";
    ctx.fillStyle = isHovered ? "#fff6cf" : "rgba(248,238,212,0.94)";
    if (spaced) {
      ctx.letterSpacing = `${gap.toFixed(1)}px`;
      ctx.strokeText(text, gap / 2, 0);
      ctx.fillText(text, gap / 2, 0);
      ctx.letterSpacing = "0px";
    } else {
      ctx.strokeText(text, 0, 0);
      ctx.fillText(text, 0, 0);
    }
    ctx.restore();
  }
  ctx.restore();
}

function measureSpaced(ctx, text, gap) {
  let w = 0;
  for (const ch of text) w += ctx.measureText(ch).width;
  return w + gap * Math.max(0, text.length - 1);
}

// A county's label angle: the spread of its hexes, clamped to ±32° so names stay readable.
const angleCache = new WeakMap();
function countyAngle(view, county) {
  let map = angleCache.get(view);
  if (!map) {
    map = new Map();
    angleCache.set(view, map);
  }
  let a = map.get(county.id);
  if (a !== undefined) return a;
  const pts = [];
  for (let i = 0; i < view.hexes.length; i++) {
    if (view.hexes[i].county_id === county.id) pts.push([view.grid.cx(i), view.grid.cy(i)]);
  }
  if (pts.length < 3) {
    a = 0;
  } else {
    let mx = 0, my = 0;
    for (const [x, y] of pts) { mx += x; my += y; }
    mx /= pts.length; my /= pts.length;
    let sxx = 0, sxy = 0, syy = 0;
    for (const [x, y] of pts) {
      const dx = x - mx, dy = y - my;
      sxx += dx * dx; sxy += dx * dy; syy += dy * dy;
    }
    sxx /= pts.length; sxy /= pts.length; syy /= pts.length;
    const th = 0.5 * Math.atan2(2 * sxy, sxx - syy);
    const l1 = 0.5 * (sxx + syy + Math.sqrt((sxx - syy) ** 2 + 4 * sxy * sxy));
    const l2 = 0.5 * (sxx + syy - Math.sqrt((sxx - syy) ** 2 + 4 * sxy * sxy));
    let ang = Math.abs(l1) > 1e-6 && Math.abs(l2 / l1) < 0.55 ? th : 0;
    if (ang > Math.PI / 2) ang -= Math.PI;
    if (ang < -Math.PI / 2) ang += Math.PI;
    const lim = (32 * Math.PI) / 180;
    a = Math.max(-lim, Math.min(lim, ang));
  }
  map.set(county.id, a);
  return a;
}

// ---- city plates ----------------------------------------------------------------------------------------------

// Capital first, then the biggest cities, de-cluttered. A plate is a bronze-edged plaque: the population in a
// gold cap, the city name in serif small caps, and (at close zoom) a pointer tick pointing at the city.
export function drawCityBanners(view) {
  if (!view._overlays.cities) return;
  const { ctx } = view;
  const Rpx = view.grid.R * view.scale;
  const zoomed = view.zoom > 1.6;
  const cities = [...(view._data.cities?.cities ?? [])]
    .filter((c) => c.population != null)
    .sort((a, b) => {
      const ca = a.name === "Nairobi" ? 1 : 0, cb = b.name === "Nairobi" ? 1 : 0;
      return cb - ca || b.population - a.population;
    })
    .slice(0, zoomed ? 40 : Rpx > 10 ? 20 : 12);
  if (!cities.length) return;
  const h = zoomed ? 21 : 18;
  const popFont = `700 ${zoomed ? 11 : 10}px ${SANS}`;
  const nameFont = `${zoomed ? 12 : 10.5}px ${SERIF}`;
  const placed = [];
  ctx.save();
  ctx.textBaseline = "middle";
  for (const c of cities) {
    const [pxx, pyy] = view._px(c.x, c.y);
    if (pxx < -90 || pyy < -30 || pxx > view.cw + 40 || pyy > view.ch + 30) continue;
    const pop = c.population >= 1e6 ? `${(c.population / 1e6).toFixed(2)}M` : `${Math.round(c.population / 1e3)}K`;
    ctx.font = popFont;
    const capW = Math.max(zoomed ? 42 : 36, ctx.measureText(pop).width + 12);
    ctx.font = nameFont;
    const name = c.name.toUpperCase();
    const nameW = measureSpaced(ctx, name, 0.8);
    const w = capW + nameW + 18;
    const x = pxx - w / 2;
    const y = pyy - h - 8; // above the city, pointer reaching down to it
    const box = [x - 2, y - 2, x + w + 2, y + h + 9];
    if (placed.some(([qx, qy, qw, qh]) => box[0] < qx + qw && box[0] + (box[2] - box[0]) > qx && box[1] < qy + qh && box[1] + (box[3] - box[1]) > qy)) continue;
    placed.push([box[0], box[1], box[2] - box[0], box[3] - box[1]]);

    // Pointer.
    ctx.beginPath();
    ctx.moveTo(pxx - 4, y + h);
    ctx.lineTo(pxx, y + h + 6);
    ctx.lineTo(pxx + 4, y + h);
    ctx.closePath();
    ctx.fillStyle = "#2a1d0c";
    ctx.fill();
    ctx.strokeStyle = BRONZE[1];
    ctx.lineWidth = 1;
    ctx.stroke();

    // Plate body: dark bronze gradient with a metal rim.
    const g = ctx.createLinearGradient(0, y, 0, y + h);
    g.addColorStop(0, "#3c2c15");
    g.addColorStop(0.5, "#2a1d0c");
    g.addColorStop(1, "#1b1207");
    rounded(ctx, x, y, w, h, 3);
    ctx.fillStyle = g;
    ctx.fill();
    const rim = ctx.createLinearGradient(0, y, 0, y + h);
    rim.addColorStop(0, BRONZE[0]);
    rim.addColorStop(0.55, BRONZE[1]);
    rim.addColorStop(1, BRONZE[2]);
    ctx.strokeStyle = rim;
    ctx.lineWidth = 1.4;
    ctx.stroke();

    // Population cap, in gold with a brighter top edge.
    const capGrad = ctx.createLinearGradient(0, y + 1, 0, y + h - 1);
    capGrad.addColorStop(0, GOLD[0]);
    capGrad.addColorStop(0.5, GOLD[1]);
    capGrad.addColorStop(1, GOLD[2]);
    rounded(ctx, x + 1.4, y + 1.6, capW - 1.5, h - 3, 2);
    ctx.fillStyle = capGrad;
    ctx.fill();
    ctx.fillStyle = "#231708";
    ctx.font = popFont;
    ctx.textAlign = "center";
    ctx.fillText(pop, x + capW / 2, y + h / 2 + 0.5);

    // City name in parchment small caps.
    ctx.textAlign = "left";
    ctx.font = nameFont;
    ctx.fillStyle = "#f6e7bf";
    ctx.fillText(name, x + capW + 7, y + h / 2 + 0.5);
  }
  ctx.restore();
}

// ---- sea labels + scale -----------------------------------------------------------------------------------------

// Panel rectangles the map must not draw captions under. Read from the DOM at most once a second:
// draw() runs on every hover, and a forced layout per frame is not worth it.
let _panelBoxes = [];
let _panelBoxesAt = 0;
function panelBoxes() {
  const now = performance.now();
  if (now - _panelBoxesAt < 1000) return _panelBoxes;
  _panelBoxesAt = now;
  _panelBoxes = ["#topbar", "#legend", "#info", "#almanac", "#toolbar"]
    .map((sel) => document.querySelector(sel))
    .filter((el) => el && !el.hidden && el.offsetParent !== null)
    .map((el) => {
      const r = el.getBoundingClientRect();
      return [r.left, r.top, r.right, r.bottom];
    });
  return _panelBoxes;
}

export function drawWaterLabels(view) {
  const { ctx } = view;
  const spots = [
    ["LAKE TURKANA", 36.15, 3.35],
    ["LAKE VICTORIA", 33.72, -0.75],
    ["INDIAN OCEAN", 41.3, -2.9],
  ];
  const boxes = panelBoxes();
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const [name, lon, lat] of spots) {
    const [pxx, pyy] = view._px(...view.projection.forward(lon, lat));
    if (pxx < 20 || pyy < 40 || pxx > view.cw - 20 || pyy > view.ch - 30) continue;
    // Skip a caption whose baseline falls inside a panel — half a placename under the legend is worse
    // than none.
    const half = name.length * 4.4;
    if (boxes.some((b) => pxx + half > b[0] && pxx - half < b[2] && pyy + 8 > b[1] && pyy - 8 < b[3])) continue;
    ctx.font = `italic 12px ${SERIF}`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "2.5px";
    ctx.fillStyle = "rgba(196,222,238,0.6)";
    ctx.fillText(name, pxx, pyy);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  }
  ctx.restore();
}

export function drawScaleBar(ctx, cw, ch, scale) {
  const km = scale > 2.4 ? 25 : scale > 1.4 ? 50 : scale > 0.7 ? 100 : 250;
  const w = km * scale;
  const x = cw - w - 24, y = ch - 26;
  ctx.save();
  ctx.strokeStyle = "rgba(236,208,142,0.75)";
  ctx.fillStyle = "rgba(236,208,142,0.75)";
  ctx.lineWidth = 1.1;
  // Alternating two-tone bar, like a printed map scale.
  ctx.fillRect(x, y - 5, w / 2, 4);
  ctx.strokeRect(x, y - 5, w, 4);
  ctx.font = `11px ${SERIF}`;
  ctx.textAlign = "center";
  ctx.fillText(`${km} km`, x + w / 2, y - 12);
  ctx.restore();
}
