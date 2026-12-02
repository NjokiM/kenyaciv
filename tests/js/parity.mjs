// Parity check: the browser's JS geometry must agree with the Python fixture.
// Run: node tests/js/parity.mjs
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { makeAlbers, makeProjection } from "../../web/js/geo.js";
import { makeGrid } from "../../web/js/hex.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const fx = JSON.parse(readFileSync(path.join(here, "..", "fixtures", "geo_hex_parity.json"), "utf8"));

const projection = makeProjection(fx.projection);
const grid = makeGrid(fx.grid);
const near = (a, b, eps, what) => {
  if (!(Math.abs(a - b) <= eps)) throw new Error(`${what}: JS ${a} != Python ${b} (eps ${eps})`);
};

const a = makeAlbers(fx.projection.albers);
const ar = fx.projection.albers;
near(a.n, (Math.sin(ar.lat1 * Math.PI / 180) + Math.sin(ar.lat2 * Math.PI / 180)) / 2, 1e-12, "albers.n");
near(a.rho0, (6371.0088 * Math.sqrt(a.c - 2 * a.n * Math.sin(ar.lat0 * Math.PI / 180))) / a.n, 1e-6, "albers.rho0");

for (const [i, c] of fx.cases.entries()) {
  const [x, y] = projection.forward(c.lon, c.lat);
  near(x, c.x, 1e-6, `case ${i} forward x`);
  near(y, c.y, 1e-6, `case ${i} forward y`);

  const index = grid.cellAt(x, y);
  if (index !== c.index) throw new Error(`case ${i}: JS hex ${index} != Python hex ${c.index}`);

  if (c.index >= 0) {
    near(grid.cx(index), c.center[0], 1e-6, `case ${i} center x`);
    near(grid.cy(index), c.center[1], 1e-6, `case ${i} center y`);
    if (grid.colRow === undefined) {
      // cx/cy already encode the expected row/col; check neighbour symmetry too.
      const n = grid.neighbour(index, 3);
      if (n >= 0) {
        const opposite = grid.neighbour(n, 0);
        if (opposite !== index) throw new Error(`case ${i}: neighbour symmetry broken`);
      }
    }
  }

  const [lon, lat] = projection.inverse(c.x, c.y);
  near(lon, c.lon, 1e-8, `case ${i} inverse lon`);
  near(lat, c.lat, 1e-8, `case ${i} inverse lat`);
}

console.log(`JS/Python parity OK: ${fx.cases.length} cases, ${fx.grid.cols}x${fx.grid.rows} grid`);
