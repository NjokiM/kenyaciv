// County card: the reference's floating detail panel, with Kenya's numbers.
// Ranks are among the 47 counties; comparisons are against the mean county, not a foreign average.

import { esc, int, compact, kshFromMillions } from "../format.js";

let COUNTY = null;
let HAZARDS = null;
let STATS = null;

export function setData({ counties, hazards }) {
  COUNTY = counties;
  HAZARDS = hazards;
  STATS = buildStats(counties.counties);
}

function buildStats(counties) {
  const rank = (key) => {
    const arr = counties.filter((c) => c[key] != null).sort((a, b) => b[key] - a[key]);
    const map = new Map();
    arr.forEach((c, i) => map.set(c.id, i + 1));
    return { map, n: arr.length };
  };
  const mean = (key) => {
    const vals = counties.map((c) => c[key]).filter((v) => v != null);
    return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  };
  return {
    population: rank("population"),
    gcp: rank("gcp_total_ksh_m"),
    density: rank("pop_density_per_km2"),
    households: rank("households"),
    meanPopulation: mean("population"),
    meanHouseholds: mean("households"),
    meanDensity: mean("pop_density_per_km2"),
    meanGcp: mean("gcp_total_ksh_m"),
  };
}

const ksh = kshFromMillions;

export function show(root, countyId) {
  const panel = root.querySelector("#info");
  if (!countyId || !COUNTY) {
    panel.hidden = true;
    return;
  }
  const c = COUNTY.counties.find((x) => x.id === countyId);
  if (!c) {
    panel.hidden = true;
    return;
  }
  const haz = HAZARDS?.by_county?.[c.id] ?? null;
  const S = STATS;

  root.querySelector("#info-title").textContent = c.name;
  root.querySelector("#info-sub").textContent =
    `${c.id} · code ${c.code ?? "—"} · ${compact(c.area_km2)} km²` +
    (haz ? ` · ${haz.events} recorded disasters` : "");

  const pop = c.population;
  root.querySelector("#info-pop").innerHTML =
    pop == null
      ? "Population unknown — not measured"
      : `👥 <b>${esc(int(pop))}</b> people · ${esc(int(c.households) ?? "unknown")} households`;

  const ratio = pop != null && S.meanPopulation ? pop / S.meanPopulation : null;
  root.querySelector("#info-delta").innerHTML =
    ratio == null
      ? ""
      : `<span class="${ratio >= 1 ? "up" : "down"}">${ratio >= 1 ? "▲" : "▼"}</span> ` +
        `${Math.abs((ratio - 1) * 100).toFixed(0)}% ${ratio >= 1 ? "above" : "below"} the mean county ` +
        `(${esc(compact(S.meanPopulation))} people)`;

  // ---- rank tiles ---------------------------------------------------------------------------------------------
  const tiles = [
    { icon: "👥", label: "Population", v: compact(pop), r: S.population.map.get(c.id), n: S.population.n },
    { icon: "🪙", label: "GCP", v: c.gcp_total_ksh_m == null ? null : ksh(c.gcp_total_ksh_m), r: S.gcp.map.get(c.id), n: S.gcp.n },
    { icon: "🏘", label: "Density", v: c.pop_density_per_km2 == null ? null : compact(c.pop_density_per_km2), r: S.density.map.get(c.id), n: S.density.n },
    { icon: "🏠", label: "Households", v: compact(c.households), r: S.households.map.get(c.id), n: S.households.n },
  ];
  root.querySelector("#info-ranks").innerHTML = tiles
    .map(
      (t) =>
        `<div class="rank-tile"><span class="rt-icon" aria-hidden="true">${t.icon}</span>` +
        `<span class="rt-val">${t.v == null ? "–" : esc(t.v)}</span>` +
        `<span class="rt-label">${esc(t.label)}</span>` +
        `<span class="rt-rank">${t.r ? `#${t.r} of ${t.n}` : "unranked"}</span></div>`,
    )
    .join("");

  // ---- people & land ------------------------------------------------------------------------------------------
  const rows = [
    ["Population (2019)", int(pop), S.meanPopulation == null ? null : `mean ${compact(S.meanPopulation)}`],
    ["Households", int(c.households), S.meanHouseholds == null ? null : `mean ${compact(S.meanHouseholds)}`],
    [
      "Density",
      c.pop_density_per_km2 == null ? null : `${Math.round(c.pop_density_per_km2)} /km²`,
      S.meanDensity == null ? null : `mean ${compact(S.meanDensity)}`,
    ],
    ["Gross county product 2017", ksh(c.gcp_total_ksh_m), S.meanGcp == null ? null : `mean ${ksh(S.meanGcp)}`],
    [
      "GCP per person",
      c.gcp_total_ksh_m != null && pop ? `KSh ${compact((c.gcp_total_ksh_m * 1e6) / pop)}` : null,
      null,
    ],
    ["Mean elevation", c.elevation_m == null ? null : `${Math.round(c.elevation_m)} m`, null],
    ["Area", `${compact(c.area_km2)} km²`, null],
    ["Recorded disasters", haz ? int(haz.events) : null, haz && haz.deaths != null ? `${int(haz.deaths)} deaths` : null],
  ];
  root.querySelector("#info-rows").innerHTML =
    `<h3 class="sec">People &amp; land</h3>` +
    rows
      .map(
        ([label, value, cmp]) =>
          `<div class="row"><span class="r-label">${esc(label)}</span>` +
          `<span class="r-val">${value == null ? "unknown" : esc(value)}</span>` +
          `<span class="r-cmp">${cmp == null ? "" : esc(cmp)}</span></div>`,
      )
      .join("");

  // ---- sector mix ---------------------------------------------------------------------------------------------
  const sectors = Object.entries(c.gcp_sectors ?? {})
    .filter(([, v]) => v != null)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8);
  const maxSector = Math.max(1e-9, ...sectors.map(([, v]) => Math.max(0, v)));
  const total = c.gcp_total_ksh_m || sectors.reduce((s, [, v]) => s + Math.max(0, v), 0);
  root.querySelector("#info-sectors").innerHTML = sectors.length
    ? `<h3 class="sec">GCP by sector · where the economy works</h3>` +
      sectors
        .map(([name, v]) => {
          const pct = total ? (v / total) * 100 : 0;
          const width = Math.max(0, Math.min(100, (Math.max(0, v) / maxSector) * 100));
          return (
            `<div class="sector"><span class="s-name" title="${esc(name)}">${esc(name)}</span>` +
            `<span class="s-val">${esc(ksh(v))} · ${pct.toFixed(0)}%</span>` +
            `<span class="s-bar"><i style="width:${width.toFixed(1)}%"></i></span></div>`
          );
        })
        .join("")
    : "";

  // ---- disasters ----------------------------------------------------------------------------------------------
  const types = Object.entries(haz?.by_type ?? {}).sort((a, b) => b[1] - a[1]);
  root.querySelector("#info-hazards").innerHTML = types.length
    ? `<h3 class="sec">Disasters · recorded events</h3>` +
      types
        .slice(0, 6)
        .map(
          ([k, v]) =>
            `<div class="row"><span class="r-label">${esc(k.toLowerCase())}</span>` +
            `<span class="r-val">${esc(int(v))}</span></div>`,
        )
        .join("")
    : "";

  root.querySelector("#info-note").textContent = haz
    ? "Monetary losses are not published per event in the disaster inventory — shown as unknown, never zero."
    : "";

  panel.hidden = false;
}
