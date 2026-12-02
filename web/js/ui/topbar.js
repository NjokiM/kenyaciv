// Top bar: the national KPI strip, county/city search, share and help.
// Values come straight from the catalog's `nation` block — published totals, never estimates.

import { esc, compact, int } from "../format.js";

// Each KPI is a control, not a label: clicking it opens the almanac at the section that explains the
// number, so the ribbon behaves like the almanac's own tabs. `onOpen` comes from main.js, which owns
// which section is showing. No second copy of any fact — the tooltip text is the KPI's own title.
const KPIS = [
  { icon: "👥", value: (n) => compact(n.population), title: "Population — KNBS 2019 Census", section: "counties" },
  { icon: "🏠", value: (n) => compact(n.households), title: "Households — KNBS 2019 Census", section: "counties" },
  { icon: "🪙", value: (n) => `KSh ${(n.gcp_total / 1e6).toFixed(1)}T`, title: "Gross County Product 2017 — KNBS, sum of 47 counties", section: "lenses", lens: "gcp_total" },
  { icon: "🗺️", value: (n) => int(n.counties), title: "Counties — 47 under the 2010 Constitution", section: "counties" },
  { icon: "🛣️", value: (n) => `${compact(n.road_km)} km`, title: "Road and rail length — OpenStreetMap Geofabrik extract", section: "resources" },
  { icon: "🌳", value: (n) => int(n.parks), title: "Protected areas — OpenStreetMap / KWS boundaries", section: "resources" },
  { icon: "⚠️", value: (n) => int(n.disaster_events), title: "Recorded disaster events — NDII inventory", section: "resources" },
];

export function renderKpis(root, nation, { onOpen } = {}) {
  const host = root.querySelector("#kpis");
  if (!host || !nation) return;
  host.innerHTML = KPIS
    .map((k) => {
      const v = k.value(nation);
      if (v == null) return "";
      const label = `<i aria-hidden="true">${k.icon}</i><b>${esc(v)}</b>`;
      return onOpen
        ? `<button type="button" class="kpi" data-section="${k.section}"${k.lens ? ` data-lens="${k.lens}"` : ""} title="${esc(k.title)}" aria-label="${esc(k.title)} — open in the almanac">${label}</button>`
        : `<span class="kpi" title="${esc(k.title)}">${label}</span>`;
    })
    .join("");
  if (onOpen) {
    host.onclick = (e) => {
      const kpi = e.target.closest("[data-section]");
      if (!kpi) return;
      onOpen(kpi.dataset.section, kpi.dataset.lens ?? null);
    };
  }
}

// ---- search --------------------------------------------------------------------------------------------------

export function wireSearch({ counties, cities, onPick }) {
  const wrap = document.querySelector("#search-wrap");
  const input = document.querySelector("#search");
  const box = document.querySelector("#search-results");
  if (!wrap || !input || !box) return;

  let items = [];
  let active = -1;

  const norm = (s) => String(s ?? "").toLowerCase();

  function find(q) {
    q = q.trim().toLowerCase();
    if (!q) return [];
    const out = [];
    for (const c of counties.counties) {
      const n = norm(c.name);
      if (n.startsWith(q)) out.push({ kind: "county", id: c.id, name: c.name, score: 0 });
      else if (n.includes(q)) out.push({ kind: "county", id: c.id, name: c.name, score: 1 });
    }
    for (const c of cities.cities) {
      if (!c.name) continue;
      const n = norm(c.name);
      if (n.startsWith(q)) out.push({ kind: "city", id: c.id, name: c.name, city: c, score: 2 });
      else if (n.includes(q)) out.push({ kind: "city", id: c.id, name: c.name, city: c, score: 3 });
    }
    out.sort((a, b) => a.score - b.score || a.name.length - b.name.length);
    return out.slice(0, 8);
  }

  function render() {
    if (!items.length) {
      box.innerHTML = input.value.trim() ? `<div class="sr-empty">No county or city matches</div>` : "";
      box.hidden = !input.value.trim();
      return;
    }
    box.innerHTML = items
      .map(
        (it, k) =>
          `<div class="sr-item${k === active ? " active" : ""}" role="option" data-k="${k}">` +
          `<span class="sr-name">${esc(it.name)}</span>` +
          `<span class="sr-type">${it.kind}</span></div>`,
      )
      .join("");
    box.hidden = false;
  }

  function choose(k) {
    const it = items[k];
    if (!it) return;
    onPick(it);
    input.value = "";
    items = [];
    active = -1;
    box.hidden = true;
    input.blur();
  }

  input.addEventListener("input", () => {
    items = find(input.value);
    active = items.length ? 0 : -1;
    render();
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!items.length) return;
      e.preventDefault();
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      render();
    } else if (e.key === "Enter") {
      if (active >= 0) { e.preventDefault(); choose(active); }
    } else if (e.key === "Escape") {
      input.value = "";
      items = [];
      box.hidden = true;
      input.blur();
    }
  });

  box.addEventListener("mousedown", (e) => {
    const row = e.target.closest("[data-k]");
    if (!row) return;
    e.preventDefault();
    choose(Number(row.dataset.k));
  });

  input.addEventListener("blur", () => { setTimeout(() => { box.hidden = true; }, 120); });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target?.tagName ?? "").toLowerCase();
    const typing = tag === "input" || tag === "textarea" || tag === "select";
    if (e.key === "/" && !typing) {
      e.preventDefault();
      input.focus();
      input.select();
    }
  });
}

// ---- share ---------------------------------------------------------------------------------------------------

export async function wireShare(toast, buildUrl) {
  const btn = document.querySelector("#btn-share");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    const url = buildUrl ? buildUrl() : location.href;
    try {
      await navigator.clipboard.writeText(url);
      toast("Link copied to the clipboard");
    } catch {
      // Clipboard API needs a secure context; fall back to a selectable prompt.
      window.prompt("Copy this link:", url);
    }
  });
}

// ---- help ----------------------------------------------------------------------------------------------------

export function wireHelp() {
  const btn = document.querySelector("#btn-help");
  const card = document.querySelector("#help");
  const close = document.querySelector("#help-close");
  if (!btn || !card) return;
  const toggle = (on) => { card.hidden = on === undefined ? !card.hidden : !on; };
  btn.addEventListener("click", () => toggle());
  close?.addEventListener("click", () => toggle(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") toggle(false);
  });
}
