// Canvas map: flat 2D hex map in the visual language of karpathy.ai/usaciv (MIT).
//
// World space is map km (y down, from world.json); the camera maps it to CSS px. The map is flat by design —
// no extrusion, no tilt — and reads as a painted strategy map: natural land-cover colours, north-west
// hill-shading from SRTM elevation, hairline hex grid, gold national border, parchment county names.

import { css, mix, shade, desaturate } from "../color.js";
import {
  terrainColor, waterColor, isWater, shadeLand, computeHillShade, paintTerrainDetail,
} from "./terrain.js";
import {
  drawSea, drawParks, drawRoads, drawMarkers, drawCountyNames, drawCityBanners, drawWaterLabels, drawScaleBar,
} from "./art.js";

// Reference palette (karpathy.ai/usaciv).
const OCEAN_DEEP = "#0d2a47";
const GRID_INK = "rgba(16,11,5,0.28)";
const COUNTY_LINE = "rgba(26,18,9,0.62)";
const NATION_LINE = "rgba(236,208,142,0.85)";
const NO_DATA = [85, 83, 77];
const FOREIGN_TINT = [70, 82, 96];

export class MapView {
  constructor(canvas, world, grid, hexes, projection) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.world = world;
    this.grid = grid;
    this.hexes = hexes;
    this.projection = projection;
    this.colors = new Array(hexes.length).fill(undefined);
    this.mode = "terrain"; // "terrain" | lens id
    this.showLabels = true;
    this.showGrid = true;
    this.onHover = null;
    this.onClick = null;
    this.zoom = 1;
    this.zoomMin = 0.7;
    this.zoomMax = 8;
    this.onViewChange = null;
    this._overlays = { roads: true, rail: true, airports: false, parks: true, cities: true, hazards: false };
    this._data = {};
    this._drag = null;
    this._hover = -1;
    this.selectedCounty = null;
    this._countyEdgeCache = new Map();

    this.shadeK = computeHillShade(grid, hexes);
    this._classify();

    const land = hexes.filter((h) => h.county_id != null).map((h) => [grid.cx(h.id), grid.cy(h.id)]);
    const xs = land.map((p) => p[0]), ys = land.map((p) => p[1]);
    this._land = {
      minX: Math.min(...xs) - grid.R, maxX: Math.max(...xs) + grid.R,
      minY: Math.min(...ys) - grid.R, maxY: Math.max(...ys) + grid.R,
    };
    this._land.cx = (this._land.minX + this._land.maxX) / 2;
    this._land.cy = (this._land.minY + this._land.maxY) / 2;
    this._focus = { x: this._land.cx, y: this._land.cy };

    this._resize();
    canvas.addEventListener("mousedown", (e) => this._down(e));
    window.addEventListener("mousemove", (e) => this._move(e));
    window.addEventListener("mouseup", (e) => this._up(e));
    canvas.addEventListener("wheel", (e) => this._wheel(e), { passive: false });
    canvas.addEventListener("dblclick", (e) => this._dblclick(e));
    // Touch: pinch to zoom, drag to pan. One finger pans, two fingers zoom about their midpoint.
    canvas.addEventListener("touchstart", (e) => this._touchStart(e), { passive: false });
    canvas.addEventListener("touchmove", (e) => this._touchMove(e), { passive: false });
    canvas.addEventListener("touchend", (e) => this._touchEnd(e), { passive: false });
    new ResizeObserver(() => { this._resize(); this.draw(); }).observe(canvas);
  }

  // Classify every hex once: Kenya land, Kenyan water, foreign land (neighbours), open sea.
  _classify() {
    const { hexes } = this;
    const n = hexes.length;
    this.kind = new Uint8Array(n); // 0 = sea, 1 = Kenya land, 2 = Kenyan water, 3 = foreign land
    this._countyHexes = new Map(); // county id -> hex indices, for the selection wash
    this._buildBorders();
    for (let i = 0; i < n; i++) {
      const h = hexes[i];
      const water = isWater(h);
      if (h.county_id != null) {
        this.kind[i] = water ? 2 : 1;
        let arr = this._countyHexes.get(h.county_id);
        if (!arr) this._countyHexes.set(h.county_id, (arr = []));
        arr.push(i);
      } else {
        // Neighbouring land stays unpainted: the bbox sample of our neighbours is patchy, and a half-gray
        // fringe on the sea reads as a rendering bug. Kenya floats on its own navy, like an island map.
        this.kind[i] = 0;
      }
    }
  }

  // Border segments: county boundaries (thin dark) and the national border (gold).
  _buildBorders() {
    const { grid, hexes } = this;
    const county = [];
    const nation = [];
    const edgeCorners = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 0]];
    for (let i = 0; i < hexes.length; i++) {
      const h = hexes[i];
      if (h.county_id == null) continue;
      const cx = grid.cx(i), cy = grid.cy(i);
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(i, d);
        const other = j >= 0 ? hexes[j] : null;
        const otherCounty = other?.county_id ?? null;
        if (otherCounty === h.county_id) continue;
        const [a, b] = edgeCorners[d];
        const p = grid.corners[a], q = grid.corners[b];
        const seg = [cx + p[0], cy + p[1], cx + q[0], cy + q[1]];
        if (otherCounty == null) nation.push(seg);
        else county.push(seg);
      }
    }
    this._countyLines = county;
    this._nationLines = nation;
  }

  /** Edges of one county (geoboundaries id), rebuilt lazily and cached. */
  _countyLinesFor(countyId) {
    this._countyEdgeCache ??= new Map();
    let segs = this._countyEdgeCache.get(countyId);
    if (segs) return segs;
    const { grid, hexes } = this;
    const edgeCorners = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 0]];
    segs = [];
    for (let i = 0; i < hexes.length; i++) {
      if (hexes[i].county_id !== countyId) continue;
      const cx = grid.cx(i), cy = grid.cy(i);
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(i, d);
        const other = j >= 0 ? hexes[j] : null;
        if ((other?.county_id ?? null) === countyId) continue;
        const [a, b] = edgeCorners[d];
        const p = grid.corners[a], q = grid.corners[b];
        segs.push([cx + p[0], cy + p[1], cx + q[0], cy + q[1]]);
      }
    }
    this._countyEdgeCache.set(countyId, segs);
    return segs;
  }

  _resize() {
    const dpr = Math.min(2, window.devicePixelRatio || 1); // capped: a dpr-3 phone's 1170x2532 backing store costs more than it buys
    const r = this.canvas.getBoundingClientRect();
    this.canvas.width = Math.max(1, Math.round(r.width * dpr));
    this.canvas.height = Math.max(1, Math.round(r.height * dpr));
    this.dpr = dpr;
    this.cw = r.width;
    this.ch = r.height;
    this._fit();
  }

  _fit() {
    const top = 56;   // top bar
    const bottom = 64; // floating lens toolbar
    const side = Math.min(54, Math.max(18, this.cw * 0.03));
    const w = this._land.maxX - this._land.minX;
    const h = this._land.maxY - this._land.minY;
    this.fitScale = Math.min((this.cw - 2 * side) / w, (this.ch - top - bottom) / h);
    this.scale = this.fitScale * this.zoom;
    this._camera = {
      x: this._focus.x - this.cw / (2 * this.scale),
      y: this._focus.y - (top + (this.ch - top - bottom) / 2) / this.scale,
    };
    // fitScale changed with the viewport, so the old centre may now be out of bounds.
    this._clampView();
  }

  // world km -> css px
  _px(x, y) {
    return [(x - this._camera.x) * this.scale, (y - this._camera.y) * this.scale];
  }

  // css px -> world km
  _world(px, py) {
    return [px / this.scale + this._camera.x, py / this.scale + this._camera.y];
  }

  _local(e) {
    const r = this.canvas.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  }

  _down(e) {
    this._drag = { x: e.clientX, y: e.clientY, camX: this._camera.x, camY: this._camera.y, moved: false };
  }

  _move(e) {
    if (this._drag) {
      const dx = e.clientX - this._drag.x, dy = e.clientY - this._drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) this._drag.moved = true;
      if (this._drag.moved) {
        this._camera.x = this._drag.camX - dx / this.scale;
        this._camera.y = this._drag.camY - dy / this.scale;
        this._clampView();
        this.canvas.style.cursor = "grabbing";
        this.draw();
        return;
      }
    }
    const [px, py] = this._local(e);
    const [wx, wy] = this._world(px, py);
    const i = this.grid.cellAt(wx, wy);
    this._hover = i;
    this.onHover?.(i >= 0 ? this.hexes[i] : null, e);
    this.draw();
  }

  _up(e) {
    if (!this._drag) return;
    const dragged = this._drag.moved;
    this._drag = null;
    this.canvas.style.cursor = "crosshair";
    if (dragged) return;
    const [px, py] = this._local(e);
    const [wx, wy] = this._world(px, py);
    const i = this.grid.cellAt(wx, wy);
    if (i >= 0) this.onClick?.(this.hexes[i]);
  }

  /** Keep the view inside the world: the projection's minimum x plus a border, so Kenya never drifts away. */
  _clampView() {
    const m = 40; // km of dark sea allowed past the west edge
    const x0 = (this.projection.minX ?? this._land.minX) - m;
    const x1 = this._land.maxX + m;
    const y0 = this._land.minY - m;
    const y1 = this._land.maxY + m;
    const spanX = this.cw / this.scale, spanY = this.ch / this.scale;
    // If the view is wider than the world at this zoom, centre it instead of clamping to a side.
    this._camera.x = spanX >= x1 - x0 ? (x0 + x1) / 2 - spanX / 2 : Math.min(x1 - spanX, Math.max(x0, this._camera.x));
    this._camera.y = spanY >= y1 - y0 ? (y0 + y1) / 2 - spanY / 2 : Math.min(y1 - spanY, Math.max(y0, this._camera.y));
    this._focus.x = this._camera.x + spanX / 2;
    this._focus.y = this._camera.y + spanY / 2;
  }

  /** Notify listeners (the zoom readout) that the view moved. */
  _announce() { this.onViewChange?.(this.zoom); }

  /**
   * Set the zoom and keep the world point under (ax, ay) css px fixed there. One primitive behind the wheel,
   * the +/− buttons, double-click, pinch and the keyboard, so every path behaves the same.
   */
  _apply(z, ax = this.cw / 2, ay = this.ch / 2) {
    const z2 = Math.min(this.zoomMax, Math.max(this.zoomMin, z));
    if (z2 === this.zoom) return;
    const [wx, wy] = this._world(ax, ay);
    this.zoom = z2;
    this.scale = this.fitScale * this.zoom;
    this._camera.x = wx - ax / this.scale;
    this._camera.y = wy - ay / this.scale;
    this._clampView();
    this._announce();
    this.draw();
  }

  /** Zoom by a factor about the viewport centre (buttons, keyboard). */
  zoomBy(factor) { this._apply(this.zoom * factor); }
  zoomIn() { this.zoomBy(1.5); }
  zoomOut() { this.zoomBy(1 / 1.5); }
  canZoomIn() { return this.zoom < this.zoomMax - 1e-9; }
  canZoomOut() { return this.zoom > this.zoomMin + 1e-9; }

  /** Nudge the camera by a fraction of the viewport (arrow keys / WASD). */
  pan(dxPx, dyPx) {
    this._camera.x += dxPx / this.scale;
    this._camera.y += dyPx / this.scale;
    this._clampView();
    this.draw();
  }

  _dblclick(e) {
    const [px, py] = this._local(e);
    this._apply(this.zoom * 2, px, py);
  }

  _wheel(e) {
    e.preventDefault();
    const [px, py] = this._local(e);
    // Normalise the three deltaMode flavours (pixel, line, page) so a trackpad and a mouse both feel right.
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? this.ch : 1;
    const dy = e.deltaY * unit;
    this._apply(this.zoom * Math.exp(-dy * 0.0018), px, py);
  }

  _touchStart(e) {
    const ts = [...e.touches];
    if (ts.length === 1) {
      this._drag = { x: ts[0].clientX, y: ts[0].clientY, camX: this._camera.x, camY: this._camera.y, moved: false };
      this._pinch = null;
    } else if (ts.length >= 2) {
      const [a, b] = ts;
      const r = this.canvas.getBoundingClientRect();
      this._drag = null;
      this._pinch = {
        d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY),
        zoom: this.zoom,
        ax: (a.clientX + b.clientX) / 2 - r.left,
        ay: (a.clientY + b.clientY) / 2 - r.top,
      };
    }
  }

  _touchMove(e) {
    e.preventDefault();
    const ts = [...e.touches];
    if (ts.length >= 2 && this._pinch) {
      const [a, b] = ts;
      const d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (!this._pinch.d) return;
      const r = this.canvas.getBoundingClientRect();
      this._apply(this._pinch.zoom * (d / this._pinch.d), (a.clientX + b.clientX) / 2 - r.left, (a.clientY + b.clientY) / 2 - r.top);
    } else if (ts.length === 1 && this._drag) {
      const dx = ts[0].clientX - this._drag.x, dy = ts[0].clientY - this._drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 6) this._drag.moved = true;
      if (this._drag.moved) {
        this._camera.x = this._drag.camX - dx / this.scale;
        this._camera.y = this._drag.camY - dy / this.scale;
        this._clampView();
        this.draw();
      }
    }
  }

  _touchEnd(e) {
    if (e.touches.length === 0) {
      // A tap that never became a drag selects the hex under it.
      if (this._drag && !this._drag.moved) {
        const t = e.changedTouches[0];
        if (t) {
          const r = this.canvas.getBoundingClientRect();
          const [wx, wy] = this._world(t.clientX - r.left, t.clientY - r.top);
          const i = this.grid.cellAt(wx, wy);
          if (i >= 0) this.onClick?.(this.hexes[i]);
        }
      }
      this._drag = null;
      this._pinch = null;
    } else if (e.touches.length === 1) {
      const t = e.touches[0];
      this._pinch = null;
      this._drag = { x: t.clientX, y: t.clientY, camX: this._camera.x, camY: this._camera.y, moved: true };
    }
  }

  reset() {
    this.zoom = 1;
    this._focus = { x: this._land.cx, y: this._land.cy };
    this._fit();
    this._announce();
    this.draw();
  }

  /** Centre the camera on a world-space point (county centroid or city) at a given zoom. */
  focusOn(x, y, zoom = 2.6) {
    this.zoom = Math.min(this.zoomMax, Math.max(this.zoomMin, zoom));
    this.scale = this.fitScale * this.zoom;
    const top = 56, bottom = 64;
    this._camera = {
      x: x - this.cw / (2 * this.scale),
      y: y - (top + (this.ch - top - bottom) / 2) / this.scale,
    };
    this._focus = { x, y };
    this._clampView();
    this._announce();
    this.draw();
  }

  /** Centre a county and zoom so it fills a comfortable share of the viewport. */
  focusCounty(countyId, pad = 2.2) {
    const idx = this._countyHexes.get(countyId);
    if (!idx?.length) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const i of idx) {
      const x = this.grid.cx(i), y = this.grid.cy(i);
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    const R = this.grid.R;
    const w = maxX - minX + 2 * R;
    const h = maxY - minY + 2 * R;
    const top = 56, bottom = 64;
    const zoom = Math.min(this.cw / (w * pad), (this.ch - top - bottom) / (h * pad)) / this.fitScale;
    this.focusOn((minX + maxX) / 2, (minY + maxY) / 2, Math.min(8, Math.max(1.5, zoom)));
  }

  /** Highlight a county by its geoboundaries id ("KE-30"), or null to clear. */
  setSelected(countyId) {
    this.selectedCounty = countyId ?? null;
    this.draw();
  }

  setTerrain() {
    this.mode = "terrain";
    this._fillSig = null;
    this.draw();
  }

  setLensColors(colors, id, sig = "") {
    this.colors = colors;
    this.mode = id;
    this._lensSig = sig;
    this._fillSig = null;
    this.draw();
  }

  setData(name, data) {
    this._data[name] = data;
    this._fillSig = null;
    this._countyEdgeCache?.clear();
    this.draw();
  }
  setOverlay(name, on) { this._overlays[name] = on; this.draw(); }
  setLabels(on) { this.showLabels = on; this.draw(); }
  setGrid(on) { this.showGrid = on; this.draw(); }

  /**
   * Coalesce draws into one animation frame. touchmove fires at 60-120 Hz and each event used to
   * trigger a full country redraw; now every caller just marks the frame dirty and the browser
   * renders once per refresh. draw() is safe to call any number of times between frames.
   */
  draw() {
    if (!this.ctx || !this._camera) return;
    if (this._rafPending) return;
    this._rafPending = true;
    requestAnimationFrame(() => {
      this._rafPending = false;
      this._render();
    });
  }

  _render() {
    if (!this.ctx || !this._camera) return;
    const { ctx, dpr } = this;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this._visCache = null; // one visible-hex computation per frame, shared by hexes/grid/borders/overlay
    drawSea(ctx, this.cw, this.ch, OCEAN_DEEP);
    this._drawHexes();
    this._drawGrid();
    this._drawBorders();
    drawParks(this);
    drawRoads(this);
    drawMarkers(this);
    drawCountyNames(this);
    drawCityBanners(this);
    drawWaterLabels(this);
    drawScaleBar(ctx, this.cw, this.ch, this.scale);
    this._drawOverlay();
    this._visCache = null;
  }

  _hexPath(cx, cy, R) {
    const { ctx } = this;
    ctx.beginPath();
    this._hexSubpath(cx, cy, R);
  }

  /** Append one hex to the current path — for batching many hexes into a single fill/stroke. */
  _hexSubpath(cx, cy, R) {
    const { ctx } = this;
    this.grid.corners.forEach(([dx, dy], k) => {
      const px = cx + dx * R, py = cy + dy * R;
      k === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
    });
    ctx.closePath();
  }

  /** The hexes currently on screen. Computed once per frame (see _render) and shared by every pass. */
  _visible() {
    if (this._visCache) return this._visCache;
    const vis = this.grid.range(
      this._camera.x, this._camera.y, this._camera.x + this.cw / this.scale, this._camera.y + this.ch / this.scale,
    );
    const out = [];
    for (let row = vis.r0; row <= vis.r1; row++) {
      for (let col = vis.c0; col <= vis.c1; col++) {
        const i = row * this.grid.cols + col;
        if (i >= this.hexes.length) continue;
        const cx = (this.grid.cx(i) - this._camera.x) * this.scale;
        const cy = (this.grid.cy(i) - this._camera.y) * this.scale;
        if (cx < -2 * this.grid.R * this.scale || cy < -2 * this.grid.R * this.scale) continue;
        if (cx > this.cw + 2 * this.grid.R * this.scale || cy > this.ch + 2 * this.grid.R * this.scale) continue;
        out.push(i);
      }
    }
    this._visCache = out;
    return out;
  }

  _drawHexes() {
    const { ctx } = this;
    // grid.corners are already radius-scaled, so the path factor is the pixel scale, not the radius.
    const R = this.scale * 1.012; // slight overlap removes hairline seams
    const fills = this._fills();
    for (const i of this._visible()) {
      if (this.kind[i] === 0) continue; // open sea: the navy background shows through
      const cx = (this.grid.cx(i) - this._camera.x) * this.scale;
      const cy = (this.grid.cy(i) - this._camera.y) * this.scale;
      ctx.fillStyle = fills[i];
      this._hexPath(cx, cy, R);
      ctx.fill();
      if (this.mode === "terrain" && this.kind[i] === 1) {
        paintTerrainDetail(ctx, this.hexes[i], i, cx, cy, this.grid.R * this.scale);
      }
    }
  }

  /** Per-hex fill colours for the current mode, computed once and cached. */
  _fills() {
    const sig = this.mode === "terrain" ? "terrain" : `lens:${this.mode}:${this._lensSig ?? ""}`;
    if (this._fillSig === sig && this._fillCache) return this._fillCache;
    const n = this.hexes.length;
    const out = new Array(n).fill("transparent");
    for (let i = 0; i < n; i++) {
      const kind = this.kind[i];
      if (kind === 0) continue;
      const h = this.hexes[i];
      let rgb;
      if (this.mode === "terrain") {
        if (kind === 2) {
          rgb = waterColor(h, false);
        } else {
          rgb = shadeLand(terrainColor(h), this.shadeK[i], i);
          if (kind === 3) {
            // Foreign land: fog of war, the reference's treatment of neighbouring countries.
            rgb = mix(shade(desaturate(rgb, 0.6), -0.3), FOREIGN_TINT, 0.25);
          }
        }
      } else {
        if (kind !== 1) continue; // a lens paints Kenyan counties, not the whole bbox
        const c = this.colors[i];
        if (c === undefined) continue;
        rgb = c == null ? NO_DATA : shade(c, this.shadeK[i] * 0.6);
      }
      out[i] = css(rgb);
    }
    this._fillSig = sig;
    this._fillCache = out;
    return out;
  }

  /** Hairline hex grid, only once the cells are big enough to read as a grid. */
  _drawGrid() {
    if (!this.showGrid) return;
    const Rpx = this.grid.R * this.scale;
    if (Rpx < 10) return;
    const { ctx } = this;
    ctx.save();
    ctx.beginPath();
    for (const i of this._visible()) {
      if (this.kind[i] !== 1) continue; // open water and lakes read as one surface, without the grid
      const cx = (this.grid.cx(i) - this._camera.x) * this.scale;
      const cy = (this.grid.cy(i) - this._camera.y) * this.scale;
      const c = this.grid.corners;
      ctx.moveTo(cx + c[5][0] * this.scale, cy + c[5][1] * this.scale);
      for (const k of [0, 1, 2]) ctx.lineTo(cx + c[k][0] * this.scale, cy + c[k][1] * this.scale);
    }
    ctx.lineJoin = "miter";
    ctx.lineCap = "butt";
    ctx.strokeStyle = `rgba(0,0,0,${Math.min(0.14, (Rpx - 10) * 0.012)})`;
    ctx.lineWidth = Math.min(1.1, Math.max(0.5, (Rpx - 10) * 0.05));
    ctx.stroke();
    ctx.restore();
  }

  _drawBorders() {
    const { ctx } = this;
    const s = this.scale;
    const stroke = (segs, style, width) => {
      if (!segs.length) return;
      ctx.beginPath();
      for (const seg of segs) {
        const [ax, ay] = this._px(seg[0], seg[1]);
        const [bx, by] = this._px(seg[2], seg[3]);
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx, by);
      }
      ctx.strokeStyle = style;
      ctx.lineWidth = width;
      ctx.stroke();
    };
    ctx.save();
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    stroke(this._countyLines, COUNTY_LINE, Math.max(0.7, Math.min(1.8, this.grid.R * s * 0.06)));
    stroke(this._nationLines, "rgba(20,14,6,0.5)", Math.max(2.2, Math.min(4.5, this.grid.R * s * 0.16)));
    stroke(this._nationLines, NATION_LINE, Math.max(1.1, Math.min(2.4, this.grid.R * s * 0.085)));
    ctx.restore();
  }

  /** Build a path from world-space border segments. */
  _segPath(segs) {
    const { ctx } = this;
    ctx.beginPath();
    for (const seg of segs) {
      const [ax, ay] = this._px(seg[0], seg[1]);
      const [bx, by] = this._px(seg[2], seg[3]);
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
    }
  }

  /**
   * Selection: neighbours dim, the county takes a pale wash, and its border becomes a dashed gold edge
   * with an outer glow — the reference's treatment of a chosen state, applied to a Kenyan county.
   */
  _drawOverlay() {
    const { ctx } = this;
    const s = this.scale;
    const Rpx = this.grid.R * s;
    const sel = this.selectedCounty;

    if (sel != null) {
      // Both washes are one shared path filled once each — 4,212 beginPath/fill pairs per frame
      // were pure overhead; the pixels are identical.
      ctx.save();
      ctx.fillStyle = "rgba(5,12,20,0.20)";
      ctx.beginPath();
      for (const i of this._visible()) {
        if (this.kind[i] === 0 || this.hexes[i].county_id === sel) continue;
        this._hexSubpath((this.grid.cx(i) - this._camera.x) * s, (this.grid.cy(i) - this._camera.y) * s, s * 1.012);
      }
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.fillStyle = "rgba(247,232,190,0.20)";
      ctx.beginPath();
      for (const i of this._countyHexes.get(sel) ?? []) {
        const cx = (this.grid.cx(i) - this._camera.x) * s;
        const cy = (this.grid.cy(i) - this._camera.y) * s;
        if (cx < -Rpx * 2 || cy < -Rpx * 2 || cx > this.cw + Rpx * 2 || cy > this.ch + Rpx * 2) continue;
        this._hexSubpath(cx, cy, s * 1.012);
      }
      ctx.fill();
      ctx.restore();

      const segs = this._countyLinesFor(sel);
      ctx.save();
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      this._segPath(segs);
      ctx.strokeStyle = "rgba(8,14,22,0.55)";
      ctx.lineWidth = Math.max(4, Rpx * 0.22);
      ctx.stroke();

      this._segPath(segs);
      ctx.shadowColor = "rgba(232,192,90,0.85)";
      ctx.shadowBlur = Math.max(6, Math.min(18, Rpx * 0.55));
      ctx.strokeStyle = "#e8c05a";
      ctx.lineWidth = Math.max(2, Rpx * 0.10);
      ctx.setLineDash([Math.max(5, Rpx * 0.40), Math.max(3.5, Rpx * 0.28)]);
      ctx.stroke();
      ctx.restore();
    }

    if (this._hover >= 0 && this.kind[this._hover] !== 0) {
      const i = this._hover;
      const cx = (this.grid.cx(i) - this._camera.x) * s;
      const cy = (this.grid.cy(i) - this._camera.y) * s;
      this._hexPath(cx, cy, s * 0.96);
      ctx.strokeStyle = "rgba(255,240,200,0.85)";
      ctx.lineWidth = 1.8;
      ctx.stroke();
    }
  }
}

