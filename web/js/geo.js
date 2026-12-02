// Albers equal-area projection for Kenya, in map km with y down.
// Mirrors pipeline/core/geo.py exactly – keep the two in sync.
// Parameters come from web/data/world.json so the browser never hard-codes them.

const R_EARTH_KM = 6371.0088;
const rad = (d) => (d * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export function makeAlbers({ lat1, lat2, lat0, lon0 }) {
  const p1 = rad(lat1), p2 = rad(lat2), p0 = rad(lat0);
  const lon0r = rad(lon0);
  const n = (Math.sin(p1) + Math.sin(p2)) / 2;
  const c = Math.cos(p1) ** 2 + 2 * n * Math.sin(p1);
  const rho0 = (R_EARTH_KM * Math.sqrt(c - 2 * n * Math.sin(p0))) / n;

  return {
    n, c, rho0, lon0: lon0r,
    forward(lon, lat) {
      const rho = (R_EARTH_KM * Math.sqrt(c - 2 * n * Math.sin(rad(lat)))) / n;
      const theta = n * (rad(lon) - lon0r);
      return [rho * Math.sin(theta), rho0 - rho * Math.cos(theta)];
    },
    inverse(x, y) {
      const dy = rho0 - y;
      const rho = Math.hypot(x, dy);
      const theta = Math.atan2(x, dy);
      const s = (c - (rho * n / R_EARTH_KM) ** 2) / (2 * n);
      return [deg(lon0r + theta / n), deg(Math.asin(clamp(s, -1, 1)))];
    },
  };
}

// lon/lat -> map km (top-left origin, y down), with the same margin convention
// as the Python MapProjection.
export function makeProjection({ min_x, max_y, margin = 0, albers }) {
  const a = makeAlbers(albers);
  return {
    albers: a, min_x, max_y, margin,
    forward(lon, lat) {
      const [x, y] = a.forward(lon, lat);
      return [x - min_x + margin, max_y - y + margin];
    },
    inverse(x, y) {
      return a.inverse(x + min_x - margin, max_y + margin - y);
    },
    toJSON() {
      return { min_x, max_y, margin, albers: { ...albers } };
    },
  };
}
