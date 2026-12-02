// Number formatting. Money is KSh as published by KNBS — never converted.

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e9) return (n / 1e9).toFixed(a >= 1e10 ? 1 : 2) + "B";
  if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 1 : 2) + "M";
  if (a >= 1e3) return (n / 1e3).toFixed(a >= 1e4 ? 0 : 1).replace(/\.0$/, "") + "K";
  return String(Math.round(n));
}

// KSh values arrive in millions (KNBS publishes KSh million); render the real magnitude.
export function kshFromMillions(m) {
  if (m == null) return null;
  const v = m * 1e6;
  const a = Math.abs(v);
  if (a >= 1e12) return `KSh ${(v / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `KSh ${(v / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `KSh ${(v / 1e6).toFixed(0)}M`;
  return `KSh ${compact(v)}`;
}

// Lens format codes (see pipeline.build.catalog.RAMPS and the lens `format` field).
export function formatLensValue(lens, v) {
  if (v == null) return null; // caller decides how to show "unknown"
  switch (lens.format) {
    case "ksh": return kshFromMillions(v);
    case "percent": return v.toFixed(1) + "%";
    case "area": return compact(v) + " km²";
    case "int": return Math.round(v).toLocaleString("en-KE");
    default: return Number(v.toFixed(2)).toLocaleString("en-KE");
  }
}

export const int = (n) => (n == null ? null : Math.round(n).toLocaleString("en-KE"));

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
