// kenyaciv — boot the map, wire the lens toolbar, national stat strip, search, legend and county card.

import { makeProjection } from "./geo.js";
import { makeGrid } from "./hex.js";
import { MapView } from "./render/map.js";
import { dominantCover, LAND_NAMES } from "./render/terrain.js";
import { loadCatalog, lenses, lensById, nation, groups, valueRGB, rampFor, makeScale } from "./ui/lenses.js";
import { renderLegend } from "./ui/legend.js";
import { show as showInfo, setData as setInfoData } from "./ui/infoPanel.js";
import { renderKpis, wireSearch, wireShare, wireHelp } from "./ui/topbar.js";
import { buildToolbar, setToolbarActive, toolbarIds, TOOLBAR } from "./ui/toolbar.js";
import { renderAlmanac, SECTIONS } from "./ui/almanac.js";
import { toast } from "./ui/toast.js";
import { esc, formatLensValue } from "./format.js";

const $ = (sel) => document.querySelector(sel);
const loadJSON = async (name) => (await fetch(`data/${name}`)).json();

async function main() {
  const [world, hexesDoc, counties, cities, infrastructure, hazards, catalog, lensDoc, sourcesDoc] = await Promise.all([
    loadJSON("world.json"), loadJSON("hexes.json"), loadJSON("counties.json"),
    loadJSON("cities.json"), loadJSON("infrastructure.json"), loadJSON("hazards.json"),
    loadCatalog(), loadJSON("lenses.json"), loadJSON("sources.json"),
  ]);

  const projection = makeProjection({ ...world.projection });
  // The projection starts world x at 0 (margin included), so there is no negative west edge to allow the
  // camera to drift past; clamp at 0 unless the projection actually places land west of it.
  projection.minX = Math.min(0, world.projection.min_x + (world.projection.margin ?? 0));
  const grid = makeGrid(world.grid);
  const view = new MapView($("#map"), world, grid, hexesDoc.hexes, projection);
  view.setData("counties", counties);
  view.setData("cities", cities);
  view.setData("infrastructure", infrastructure);
  view.setData("hazards", hazards);
  setInfoData({ counties, hazards });

  // ---- chrome: national totals, share, help ----
  // Each KPI chip is a control: clicking it opens the almanac at the section that explains the number,
  // and the GCP chip also colours the map by income so the stat and the map agree.
  renderKpis(document, nation(), {
    onOpen: (section, lens) => {
      almanacSection = section;
      if (lens) applyMode(lens);
      setAlmanac(true);
    },
  });
  wireShare(toast, () => {
    const url = new URL(location.href);
    url.hash = currentLens ? currentLens.id : "terrain";
    if (selectedCounty) url.searchParams.set("county", selectedCounty);
    else url.searchParams.delete("county");
    return url.toString();
  });
  wireHelp();

  const LENS_VALUES = new Map(lensDoc.lenses.map((l) => [l.id, l]));
  let currentLens = null;
  let selectedCounty = null;

  // ---- county / city focus ----
  function selectCounty(id, { focus = false } = {}) {
    selectedCounty = id ?? null;
    view.setSelected(id);
    showInfo(document, id);
    layoutRightRail();
    if (focus) view.focusCounty(id);
  }

  function selectCity(city) {
    view.focusOn(city.x, city.y, Math.max(2.8, view.zoom));
    if (city.county_id) selectCounty(city.county_id);
  }

  // ---- lens modes: terrain is the base map, lenses are data overlays ----
  function applyMode(id) {
    if (id === "terrain" || !lensById(id)) {
      currentLens = null;
      view.setTerrain();
      renderLegend(document, null);
      setToolbarActive("terrain");
      history.replaceState(null, "", "#terrain");
    } else {
      const lens = lensById(id);
      currentLens = lens;
      const values = LENS_VALUES.get(id)?.values ?? {};
      const ramp = rampFor(lens);
      const scale = makeScale(lens, Object.values(values));
      const colors = hexesDoc.hexes.map((h) => valueRGB(lens, ramp, values[String(h.id)], scale));
      view.setLensColors(colors, id);
      renderLegend(document, lens, values);
      setToolbarActive(id);
      history.replaceState(null, "", `#${id}`);
    }
    if (!$("#almanac").hidden) renderAlmanacNow();
  }

  // Which almanac section is open. Kept across a close so reopening returns you to where you were.
  let almanacSection = SECTIONS[0].id;

  function renderAlmanacNow() {
    renderAlmanac(document, {
      section: almanacSection,
      onPick: (id) => { setAlmanac(false); selectCounty(id, { focus: true }); },
      onPickLens: (id) => { setAlmanac(false); applyMode(id); },
      guide: {
        nation: nation(),
        lenses: lenses(),
        groups: groups(),
        bar: TOOLBAR,
        sources: (sourcesDoc.sources ?? []).filter((s) => (s.used_for ?? []).length),
        counties: counties.counties,
        currentLens,
        lensDoc: currentLens ? LENS_VALUES.get(currentLens.id) : null,
      },
    });
  }

  function setAlmanac(open) {
    const panel = $("#almanac");
    panel.hidden = !open;
    $("#btn-almanac").setAttribute("aria-pressed", String(open));
    document.body.classList.toggle("almanac-open", open);
    if (open) {
      $("#info").hidden = true;
      selectedCounty = null;
      view.setSelected(null);
      renderAlmanacNow();
    }
    layoutRightRail();
  }

  // The section rail: one reading pane, swapped in place.
  $("#almanac-nav").addEventListener("click", (e) => {
    const tab = e.target.closest("[data-section]");
    if (!tab) return;
    almanacSection = tab.dataset.section;
    // The pane scrolls itself: it brings the active lens into view when the catalogue opens.
    renderAlmanacNow();
  });

  buildToolbar(document, { lenses: lenses(), groups: groups(), onPick: applyMode });

  wireSearch({
    counties,
    cities,
    onPick: (item) => {
      if (item.kind === "county") selectCounty(item.id, { focus: true });
      else if (item.city) selectCity(item.city);
    },
  });

  // ---- overlays ----
  for (const name of ["roads", "rail", "airports", "parks", "cities", "hazards"]) {
    const box = $(`#ov-${name}`);
    view.setOverlay(name, box.checked);
    box.addEventListener("change", () => view.setOverlay(name, box.checked));
  }
  const labels = $("#ov-labels");
  view.setLabels(labels.checked);
  labels.addEventListener("change", () => view.setLabels(labels.checked));
  const gridBox = $("#ov-grid");
  view.setGrid(gridBox.checked);
  gridBox.addEventListener("change", () => view.setGrid(gridBox.checked));

  // ---- hover ----
  const tip = $("#tooltip");
  view.onHover = (hex, e) => {
    if (!hex || hex.county_id == null) {
      tip.hidden = true;
      return;
    }
    const county = counties.counties.find((c) => c.id === hex.county_id);
    let inner = `<div class="tt-name">${esc(county?.name ?? "unknown county")}</div>`;
    if (currentLens) {
      const v = LENS_VALUES.get(currentLens.id)?.values?.[String(hex.id)];
      const shown = formatLensValue(currentLens, v);
      inner += shown == null
        ? `<div class="tt-unknown">unknown — not measured</div>`
        : `<div class="tt-val">${esc(shown)}</div>`;
    } else {
      const code = dominantCover(hex);
      inner +=
        `<div class="tt-val">${code ? esc(LAND_NAMES[code] ?? "land cover") : "unknown cover"}</div>` +
        (hex.elevation_m != null ? `<div class="tt-sub">${Math.round(hex.elevation_m)} m elevation</div>` : "");
    }
    tip.innerHTML = inner;
    tip.hidden = false;
    tip.style.left = `${e.clientX + 14}px`;
    tip.style.top = `${e.clientY + 14}px`;
  };

  view.onClick = (hex) => {
    setAlmanac(false);
    selectCounty(hex?.county_id ?? null);
  };
  $("#info-close").addEventListener("click", () => {
    selectedCounty = null;
    view.setSelected(null);
    showInfo(document, null);
    layoutRightRail();
  });

  // ---- right rail: the legend shares the county card's column, so it stacks under the card ----
  // The legend belongs bottom-right, just above the (canvas-drawn) scale bar. The county card and the
  // help card also anchor top-right, and a tall card would otherwise cover it. So whenever one is visible
  // the legend becomes a block below that card's actual height. The rail is only tall enough for both when
  // the card is capped (CSS: max-height calc(100% - 13.5rem), i.e. a column that fits a card plus a legend);
  // `#rail-space` is an invisible sibling of that fixed height, so the card and the legend share it exactly.
  const RAIL_CARDS = ["#info", "#help"];
  const GAP = 10;
  function layoutRightRail() {
    const legend = $("#legend");
    if (!legend) return;
    const cards = typeof RAIL_CARDS === "undefined" ? [] : RAIL_CARDS;
    const card = cards.map((sel) => $(sel)).find((el) => el && !el.hidden);
    const reset = () => {
      legend.style.top = "";
      legend.style.maxHeight = "";
      legend.classList.remove("stacked");
    };
    if (!card) return reset();

    // Spare room in the rail column below the card, with the toolbar and the scale bar kept clear.
    const toolbarTop = $("#toolbar").getBoundingClientRect().top;
    const bottomLimit = Math.min(toolbarTop, $("#rail-space").getBoundingClientRect().bottom) - GAP;
    const top = card.getBoundingClientRect().bottom + GAP;
    const room = bottomLimit - top;

    // If the card cannot be capped in this column (short viewport), the legend keeps its own place.
    if (!card.getClientRects().length || room < 96) return reset();

    legend.style.top = `${Math.round(top)}px`;
    legend.style.maxHeight = `${Math.round(room)}px`;
    legend.classList.add("stacked");
  }
  const railObserver = new ResizeObserver(() => layoutRightRail());
  for (const sel of [...RAIL_CARDS, "#rail-space"]) {
    const el = $(sel);
    if (el) railObserver.observe(el);
  }
  window.addEventListener("resize", layoutRightRail);

  // ---- panels ----
  $("#btn-almanac").addEventListener("click", () => setAlmanac($("#almanac").hidden));
  $("#almanac-close").addEventListener("click", () => setAlmanac(false));

  // ---- zoom: floating control, readout, keyboard and double-click all drive MapView ----
  const zoomStep = $("#zoom-step");
  function updateZoomChrome() {
    zoomStep.textContent = `×${view.zoom.toFixed(view.zoom < 10 ? 1 : 0)}`;
    zoomStep.title = `Zoom ${view.zoom.toFixed(2)}× of the all-Kenya view`;
    $("#zoom-in").disabled = !view.canZoomIn();
    $("#zoom-out").disabled = !view.canZoomOut();
    $("#zoom-home").disabled = Math.abs(view.zoom - 1) < 0.02;
  }
  view.onViewChange = updateZoomChrome;
  $("#zoom-in").addEventListener("click", () => view.zoomIn());
  $("#zoom-out").addEventListener("click", () => view.zoomOut());
  $("#zoom-home").addEventListener("click", () => view.reset());
  updateZoomChrome();

  const PAN_STEP = 120; // css px per arrow key
  document.addEventListener("keydown", (e) => {
    const tag = (e.target?.tagName ?? "").toLowerCase();
    const typing = tag === "input" || tag === "textarea" || tag === "select";
    if (typing) return;
    if (e.key === "Escape") {
      setAlmanac(false);
      showInfo(document, null);
      selectedCounty = null;
      view.setSelected(null);
      return;
    }
    // Zoom: + / = / PageUp in, - / _ / PageDown out, 0 back to the country.
    if (e.key === "+" || e.key === "=" || e.key === "PageUp") { view.zoomIn(); e.preventDefault(); return; }
    if (e.key === "-" || e.key === "_" || e.key === "PageDown") { view.zoomOut(); e.preventDefault(); return; }
    if (e.key === "0") { view.reset(); e.preventDefault(); return; }
    // Pan: arrows and WASD.
    const pan = { ArrowLeft: [-1, 0], a: [-1, 0], ArrowRight: [1, 0], d: [1, 0], ArrowUp: [0, -1], w: [0, -1], ArrowDown: [0, 1], s: [0, 1] };
    const dir = pan[e.key] ?? pan[e.key?.toLowerCase()];
    if (dir) { view.pan(dir[0] * PAN_STEP, dir[1] * PAN_STEP); e.preventDefault(); return; }
    const n = Number(e.key);
    if (Number.isInteger(n) && n >= 1 && n <= toolbarIds.length) {
      applyMode(toolbarIds[n - 1]);
    }
  });

  applyMode(location.hash.slice(1) || "terrain");
  const deepCounty = new URLSearchParams(location.search).get("county");
  if (deepCounty && counties.counties.some((c) => c.id === deepCounty)) {
    selectCounty(deepCounty, { focus: true });
  }
}

main().catch((err) => {
  document.body.insertAdjacentHTML(
    "afterbegin",
    `<pre style="color:#d9b365;padding:2rem;font:12px monospace;white-space:pre-wrap">kenyaciv failed to start: ${esc(String(err?.stack ?? err))}</pre>`,
  );
});
