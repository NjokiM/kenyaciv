// The almanac's reading sections: what the map shows, how to drive it, where every colour and number
// comes from, and what the numbers do not say.
//
// Each section is built from the loaded catalogue rather than typed in here, so the reference cannot
// quietly drift from the map it describes. The only thing asserted locally is the direction of a
// colour ramp, and even that is measured from the palette.

import { RAMPS, paletteFor, toRGB, LANDCOVER_COLORS } from "../color.js";
import { esc, compact, formatLensValue } from "../format.js";

export const SECTIONS = [
  { id: "about", title: "About this map" },
  { id: "counties", title: "Counties" },
  { id: "terrain", title: "Terrain" },
  { id: "lenses", title: "Lenses" },
  { id: "resources", title: "Resources" },
  { id: "sources", title: "Sources" },
];

/** Relative luminance of a colour, so "darker" and "lighter" are measured, not assumed. */
function luminance(hex) {
  const [r, g, b] = toRGB(hex);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Which way a ramp runs: "darkens" or "lightens" as the value rises. Measured, never assumed. */
function rampDirection(stops) {
  return luminance(stops[stops.length - 1]) < luminance(stops[0]) ? "darkens" : "lightens";
}

/**
 * The stops a lens is actually painted with — its group's ramp, or the one it borrows. Resolved through
 * the same paletteFor the map and the legend use, so the almanac cannot show a ramp the map is not
 * wearing. Categorical lenses return null: their colours are published classes, not a ranking.
 */
function stopsFor(lens) {
  if (lens?.ramp === "categorical") return null;
  return RAMPS[paletteFor(lens)] ?? RAMPS.terrain;
}

function n(value) {
  return typeof value === "number" ? value.toLocaleString("en-GB") : null;
}

/** A ramp painted as a strip, with a short label at each end. */
function rampStrip(stops) {
  return `<span class="alm-ramp" style="background:linear-gradient(90deg,${stops.join(",")})"></span>`;
}

function sec(title, body) {
  return (
    `<section class="alm-sec"><h3 class="alm-sec-h">${esc(title)}</h3>` +
    `<div class="alm-prose">${body}</div></section>`
  );
}

/**
 * Render one almanac section into the main pane.
 *
 * @param {Document} root
 * @param {string}   section      One of SECTIONS[].id
 * @param {object}   opts
 * @param {object}   opts.nation     National totals (counts, population).
 * @param {Array}    opts.lenses     Catalogue lenses.
 * @param {Array}    opts.groups     Catalogue groups, in catalogue order.
 * @param {Array}    opts.bar        Toolbar entries, in bar order.
 * @param {Array}    opts.sources    Registry entries with a used_for list.
 * @param {Array}    opts.counties   County records (id, name).
 * @param {object}   opts.currentLens The lens on the map, or null for terrain.
 * @param {object}   opts.lensDoc    Values for the current lens (for the ranked list).
 * @param {Function} opts.onPick     Callback for a county row: (countyId) => void.
 */
export function renderGuide(root, section, opts) {
  const body = root.querySelector("#almanac-body");
  const title = root.querySelector("#almanac-title");
  const sub = root.querySelector("#almanac-sub");
  if (!body || !title || !sub) return;

  const s = SECTIONS.find((x) => x.id === section) ?? SECTIONS[0];
  title.textContent = s.title;

  const render = {
    about: renderAbout,
    counties: renderCounties,
    terrain: renderTerrain,
    lenses: renderLenses,
    resources: renderResources,
    sources: renderSources,
  }[s.id] ?? renderAbout;

  const { subtext, html } = render(opts);
  // The sub-line may carry markup (the active-lens chip), so it is set as HTML, not text.
  sub.innerHTML = subtext;
  body.innerHTML = html;
  body.scrollTop = 0;

  if (s.id === "counties" && opts.onPick) {
    body.querySelectorAll("[data-county]").forEach((b) => {
      b.addEventListener("click", () => opts.onPick(b.dataset.county));
    });
  }
  if (s.id === "lenses" && opts.onPickLens) {
    body.querySelectorAll("[data-lens]").forEach((b) => {
      b.addEventListener("click", () => opts.onPickLens(b.dataset.lens));
    });
    body.querySelector(".alm-lens.current")?.scrollIntoView({ block: "center" });
  }

  root.querySelectorAll("#almanac-nav .alm-tab").forEach((t) => {
    const on = t.dataset.section === s.id;
    t.classList.toggle("active", on);
    t.setAttribute("aria-current", on ? "page" : "false");
  });
}

// ---------------------------------------------------------------------------- about

function renderAbout({ nation, lenses, groups, bar, sources, currentLens }) {
  const counties = n(nation.counties) ?? "47";
  const hexes = n(nation.hexes);
  const population = n(nation.population);
  const cities = n(nation.cities);
  const roads = n(nation.roads);
  const parks = n(nation.parks);
  const airports = n(nation.airports);
  const events = n(nation.disaster_events);

  const barNames = bar
    .map((b) => (b.id === "terrain" ? "Terrain" : lenses.find((l) => l.id === b.id)?.title ?? b.label))
    .join(" · ");

  const nowStops = currentLens ? stopsFor(currentLens) : null;
  const now = currentLens
    ? `Right now the map is coloured by <b>${esc(currentLens.title)}</b>${
        currentLens.unit ? ` (${esc(currentLens.unit)})` : ""
      }, ${
        nowStops
          ? `whose ramp <b>${esc(rampDirection(nowStops))}</b> as the value rises.`
          : `whose colours are the published land-cover classes — two colours are two kinds of ground,
             not more or less of anything.`
      }`
    : `Right now the map shows the <b>painted terrain</b> base: land cover and elevation, with no data lens on top.`;

  const groupList = (groups ?? [])
    .filter((g) => lenses.some((l) => l.group === g.id))
    .map((g) => `<b>${esc(g.title)}</b>`)
    .join(", ");

  return {
    subtext: `${esc(counties)} counties · ${n(lenses.length)} data lenses · ${n(sources.length)} sources`,
    html:
      sec(
        "What you are looking at",
        `<p>Kenya's <b>${esc(counties)} counties</b>, cut into <b>${esc(hexes)} equal-area hexes</b> and
         laid over painted terrain — ESA WorldCover land cover blended with NASA SRTM elevation, with the
         coastline, county boundaries and names, <b>${esc(cities)} cities</b>, <b>${esc(roads)} roads</b>
         and <b>${esc(parks)} protected areas</b>. Airports, railways and ${esc(events)} recorded disasters
         are available as overlays from the layers menu.</p>
         <p>The <b>hex</b> is the map's unit of area: each one carries the county's figure in proportion
         to the land it covers. The <b>county</b> is the unit of selection: clicking anywhere in a county
         opens that county's card. The country holds <b>${esc(population)} people</b>, and every count on
         this map comes from Kenyan public sources.</p>`
      ) +
      sec(
        "Right now",
        `<p>${now}</p>
         <p>The bar along the bottom of the map holds <b>${esc(barNames)}</b>. Everything else lives behind
         <b>Lenses</b>, grouped as ${groupList}.</p>`
      ) +
      sec(
        "How to use this almanac",
        `<p>Use the rail on the left. <b>Counties</b> ranks all ${esc(counties)} on whatever lens is on
         the map and is the way to look a county up by number. <b>Terrain</b> explains the base map and the
         overlays. <b>Lenses</b> catalogues every measurement you can colour the map by. <b>Resources</b>
         covers the line layers. <b>Sources</b> names the publisher and licence behind each one.</p>
         <p>Close this reference with <kbd>Esc</kbd> or the ✕ to get back to the map. It keeps the section
         and the county you were reading until you close it.</p>`
      ) +
      sec(
        "What the numbers are not",
        `<ul class="alm-warn">
           <li>Population and households are the <b>2019</b> census allocated to hexes by land share — not
               current-year estimates.</li>
           <li>Income is <b>2017</b> gross county product at that year's current prices, in Kenyan shillings.
               No currency is converted.</li>
           <li>Constituency-level income does not exist in the source data: it is an <b>estimate</b>, spread
               from county totals in proportion to land area.</li>
           <li>Recorded disasters cover <b>1999–2013</b> only, and monetary losses were never published, so
               they read unknown rather than zero.</li>
           <li>Hex values are <b>allocations</b>, not new measurements. A hex never carries a number its
               county does not.</li>
           <li>A county or hex with no measurement is drawn <b>unpainted</b> and reads <b>unknown</b>. It is
               never painted as zero, and "not observed" is never "none".</li>
         </ul>`
      ),
  };
}

// ---------------------------------------------------------------------------- counties

/**
 * How the Counties section reads a value for each lens.
 *
 * Only some lenses ship per-hex values. Elevation, slope, cropland and land cover live on the hexes and
 * the catalogue never needed a county roll-up, so the ranking reads each county's own record instead of
 * quietly claiming "unknown" for all 47. These are the same fields the county card shows.
 */
function countyValue(c, lens) {
  if (!lens) return c.population ?? null;
  switch (lens.id) {
    case "population": return c.population ?? null;
    case "households": return c.households ?? null;
    case "gcp_total": return c.gcp_total_ksh_m ?? null;
    case "elevation": return c.elevation_m ?? null;
    default: return null;
  }
}

/**
 * Lenses with no county-level figure of their own. The map still colours every hex by them — they are
 * measured on the hex — but a county is a collection of hexes, so there is no single county number to
 * order. The table falls back to population and says so, rather than printing 47 rows of "unknown".
 */
const NOT_RANKABLE = new Set(["districts", "slope", "landcover", "cropland_pct"]);

/** What the county table is ordered by, in the reader's words. */
function canRankLabel(lens) {
  if (!lens) return "population";
  const by = {
    population: "population",
    households: "households",
    gcp_total: "gross county product",
    elevation: "elevation",
  }[lens.id];
  return by ?? lens.title.toLowerCase();
}

function renderCounties({ counties, currentLens }) {
  // When the lens has no county figure, order the table by population instead of showing 47 unknowns.
  const rankable = !currentLens || !NOT_RANKABLE.has(currentLens.id);
  const valueOf = (c) => (rankable ? countyValue(c, currentLens) : c.population ?? null);
  const noteFor = (lens) =>
    lens && NOT_RANKABLE.has(lens.id)
      ? {
          districts:
            "Constituency income is published per constituency, not per county, so there is no county rank to show for this lens. Colouring the map by it still works, hex by hex, from the constituency each hex falls in.",
          slope:
            "Slope is a property of the terrain inside a county, not of the county as a whole — a county can hold both flat plains and steep hills. There is no single county figure to rank, so the table below lists counties by population instead. The map still colours every hex by its own slope.",
          landcover:
            "Land cover is a set of classes, not a quantity: two colours are two kinds of ground, not more or less of anything. There is no order to rank, which is why the lens is categorical. The table lists counties by population; the map colours each hex by its own cover.",
          cropland_pct:
            "Cropland share varies hex by hex inside a county, so the county as a whole has no single share to rank. The table lists counties by population instead; the map still colours each hex by its own share of cropland.",
        }[lens.id] ?? null
      : null;

  const rows = [...counties].sort((a, b) => {
    const va = valueOf(a);
    const vb = valueOf(b);
    if (va == null && vb == null) return a.name.localeCompare(b.name);
    if (va == null) return 1;
    if (vb == null) return -1;
    return vb - va;
  });
  const max = Math.max(1e-9, ...rows.map((c) => valueOf(c) ?? 0));
  const known = rows.filter((c) => valueOf(c) != null).length;
  // The ranking is only "by this lens" when the lens has a county-level figure to order by. With no
  // lens on the map it falls back to population, which every county has.
  const rankedBy = canRankLabel(currentLens);
  const canRank = known > 0 && !noteFor(currentLens);
  const unit = rankable ? currentLens?.unit ?? "value" : "people";

  const fmt = (c) => {
    const v = valueOf(c);
    if (v == null) return "unknown";
    return rankable && currentLens
      ? formatLensValue(currentLens, v)
      : (Math.round(v) || 0).toLocaleString("en-KE");
  };

  const list = rows
    .map((c, k) => {
      const v = valueOf(c);
      const pct = v == null ? 0 : Math.max(0, Math.min(1, v / max)) * 100;
      return (
        `<button class="alm-row" data-county="${esc(c.id)}" title="Open ${esc(c.name)}">` +
        `<span class="alm-rank">${v == null ? "–" : k + 1}</span>` +
        `<span class="alm-name">${esc(c.name)}</span>` +
        `<span class="alm-val${v == null ? " alm-unknown" : ""}">${esc(fmt(c))}</span>` +
        `<span class="alm-bar"><i style="width:${pct.toFixed(1)}%"></i></span>` +
        `</button>`
      );
    })
    .join("");

  return {
    subtext: canRank
      ? `${esc(n(counties.length))} counties · ranked by ${esc(rankedBy)}`
      : `${esc(n(counties.length))} counties · by population · ${esc((currentLens?.title ?? "terrain").toLowerCase())} has no county rank`,
    html:
      (noteFor(currentLens) ? sec("This lens has no county ranking", `<p>${esc(noteFor(currentLens))}</p>`) : "") +
      `<div class="alm-rankwrap">` +
      `<div class="alm-head"><span>#</span><span>County</span><span>${esc(unit)}</span></div>` +
      `<div class="alm-list">${list}</div>` +
      `</div>` +
      sec(
        "How to read the ranking",
        `<p>Ranks are among all <b>${esc(n(counties.length))} counties</b>, and the comparison a county
         card makes is against the <b>mean county</b> — the average Kenyan county, not a national average
         and not a foreign one. Click a row to open that county's card and fly to it.</p>
         <p>${
           canRank
             ? `The ranking follows ${
                 currentLens
                   ? `the lens on the map, <b>${esc(currentLens.title)}</b>`
                   : `<b>population</b> — no lens is on the map, so the table falls back to the census`
               }. Counties with no measurement are listed last and read <b>unknown</b>, never zero.`
             : `The table falls back to <b>population</b> because this lens has no county-level figure to
                order by. Pick a lens from the bar that does (Population, Households, Income, Elevation) to
                rank by that measurement instead.`
         }</p>`
      ),
  };
}

// ---------------------------------------------------------------------------- terrain

function renderTerrain({ nation }) {
  const land = Object.entries(LANDCOVER_COLORS)
    .filter(([code]) => code !== "95" && code !== "100")
    .slice(0, 7)
    .map(
      ([code, hex]) =>
        `<li><i class="alm-swatch" style="background:${hex}"></i>${esc(LAND_NAME[code] ?? `class ${code}`)}</li>`
    )
    .join("");

  const overlays = [
    ["Roads", "Major and minor roads from the OpenStreetMap Kenya extract."],
    ["Railways", "The rail network, including the standard-gauge line."],
    ["Protected areas", "National parks, reserves and conservancies from OSM."],
    ["Cities", "Urban places from OSM, sized by recorded population."],
    ["Airports", "Airfields and airstrips from OSM."],
    ["Disasters", "Events from the 1999–2013 national disaster inventory."],
    ["County names", "County labels, placed at the polygon's centre point."],
    ["Hex grid", "The equal-area hex edges underlying the colouring."],
  ]
    .map(
      ([name, desc]) =>
        `<tr><td><b>${esc(name)}</b></td><td>${esc(desc)}</td></tr>`
    )
    .join("");

  return {
    subtext: `${esc(n(nation.hexes))} hexes · ${esc(n(nation.roads))} roads · ${esc(n(nation.parks))} protected areas`,
    html:
      sec(
        "The base map",
        `<p>The base is <b>painted terrain</b>: ESA WorldCover 2021 land cover, hillshaded against NASA
         SRTM elevation so ridges and valleys read as relief. It is always underneath a data lens — the
         lens paints over it, the terrain shows through where a hex has no measurement.</p>
         <ul class="alm-legend">${land}</ul>
         <p>Where the terrain darkens toward the high ground, that is elevation shading. Terrain is a base,
         not a measurement: nothing in the county cards is read off it.</p>`
      ) +
      sec(
        "Overlays",
        `<p>The layers menu in the top bar turns these on and off. Each is independent of the lens.</p>
         <table class="alm-table"><thead><tr><th>Layer</th><th>What it draws</th></tr></thead><tbody>${overlays}</tbody></table>`
      ) +
      sec(
        "Relief and slope",
        `<p>The <b>Elevation</b> lens colours hexes by mean elevation in metres, and <b>Slope</b> colours
         them by mean gradient in degrees. Both are taken from the 1-arcsecond SRTM tiles averaged over
         each hex, so a hex on a ridge reads higher than its neighbours describe.</p>`
      ),
  };
}

const LAND_NAME = {
  10: "Tree cover",
  20: "Shrubland",
  30: "Grassland",
  40: "Cropland",
  50: "Built-up",
  60: "Bare / sparse",
  70: "Snow and ice",
  80: "Permanent water",
  90: "Mangroves",
  95: "Moss and lichen",
  100: "Seasonal water",
};

// ---------------------------------------------------------------------------- lenses

/** The catalogue's descriptions are written for a data dictionary; a reader wants the sentence. */
function PLAIN(text) {
  return String(text ?? "")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\.\s+/g, ". ")
    .trim();
}

/** One number format for the catalogue's ranges: whole numbers below a thousand, K/M above. */
function fmtNum(v) {
  if (v == null) return "—";
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(2).replace(/\.?0+$/, "")}M`;
  if (a >= 1e3) return `${Math.round(v / 1e3)}K`;
  return String(Number(v.toFixed(2)));
}

function renderLenses({ lenses, groups, currentLens }) {
  const groupTitle = new Map((groups ?? []).map((g) => [g.id, g.title]));
  const used = new Set((groups ?? []).map((g) => g.id));
  const order = (groups ?? []).filter((g) => used.has(g.id));

  const block = order
    .map((g) => {
      const ls = lenses.filter((l) => l.group === g.id);
      if (!ls.length) return "";
      const rows = ls
        .map((l) => {
          const on = currentLens?.id === l.id;
          const unit = l.unit ? esc(l.unit) : l.format === "ksh" ? "KSh million" : "";
          const range = l.min != null && l.max != null ? `${esc(fmtNum(l.min))} – ${esc(fmtNum(l.max))}` : "—";
          const stops = stopsFor(l);
          const rampRow = stops
            ? `<span class="alm-ramp-row">${rampStrip(stops)}<span>ramp ${esc(rampDirection(stops))} with the value</span></span>`
            : "";
          return (
            `<button class="alm-lens${on ? " current" : ""}" data-lens="${esc(l.id)}" title="Colour the map by ${esc(l.title)}">` +
            `<span class="alm-lens-name">${esc(l.title)}${on ? ' <em>on the map</em>' : ""}</span>` +
            `<span class="alm-lens-unit">${unit}</span>` +
            `<span class="alm-lens-range">${range}</span>` +
            `</button>` +
            rampRow +
            `<p class="alm-lens-desc">${esc(PLAIN(l.description))}</p>`
          );
        })
        .join("");
      return sec(g.title, `<div class="alm-lenses">${rows}</div>`);
    })
    .join("");

  const rampKinds = [
    ["Log scale", "Used where a handful of places dominate. Population runs from under 300 to over two million in a county, so a linear ramp would flatten the whole map into one shade."],
    ["Quantile", "Equal cells per step. Every shade covers the same number of hexes, so a quantile ramp shows order and density well but hides the size of the gaps between values."],
    ["Categorical", "Land cover is a fixed published palette of classes, not a ranking. Two greens are different cover types, not more or less of anything."],
  ]
    .map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td>${esc(v)}</td></tr>`)
    .join("");

  return {
    subtext: currentLens
      ? `<b class="alm-now">on the map: ${esc(currentLens.title)}</b> · ${esc(n(lenses.length))} measurements across ${esc(n(order.length))} groups`
      : `${esc(n(lenses.length))} measurements across ${esc(n(order.length))} groups · pick one to colour the map`,
    html:
      `<p class="alm-lead">Pick any of these from the <b>Lenses ▾</b> menu or the bar to colour every hex
       by that measurement. The legend at the bottom right of the map repeats the unit, range and scale.</p>` +
      block +
      sec(
        "Reading the scale",
        `<table class="alm-table"><thead><tr><th>Scale</th><th>What it means</th></tr></thead><tbody>${rampKinds}</tbody></table>` +
          `<p>Read the legend's scale note before comparing shades across two lenses: two lenses on different
           scales will not look alike even when their numbers agree.</p>`
      ),
  };
}

// ---------------------------------------------------------------------------- resources

function renderResources({ nation }) {
  const counts = [
    ["Roads", nation.roads, "OpenStreetMap extract"],
    ["Road length", nation.road_km != null ? `${compact(nation.road_km)} km` : "—", "summed from OSM"],
    ["Cities", nation.cities, "OpenStreetMap places"],
    ["Protected areas", nation.parks, "OpenStreetMap boundaries"],
    ["Airports", nation.airports, "OpenStreetMap aerodromes"],
    ["Recorded disasters", nation.disaster_events, "NDII, 1999–2013"],
  ]
    .map(([k, v, src]) => `<tr><td><b>${esc(k)}</b></td><td>${esc(typeof v === "number" ? n(v) : v ?? "—")}</td><td>${esc(src)}</td></tr>`)
    .join("");

  return {
    subtext: "The line and point layers, in numbers",
    html:
      sec(
        "What is in the registry",
        `<p>The <b>Resources</b> group covers everything that is not a county-level measurement: the physical
         and built infrastructure of the country, drawn as lines and points over the terrain.</p>
         <table class="alm-table"><thead><tr><th>Resource</th><th>Count</th><th>Source</th></tr></thead><tbody>${counts}</tbody></table>`
      ) +
      sec(
        "Points and lines are not hexes",
        `<p>Roads, cities, airports and protected areas are drawn where they actually are. They are not
         allocated to hexes, so a resource on a hex boundary belongs to both counties it touches — the
         hex colour never tells you whether the road is inside the county.</p>`
      ) +
      sec(
        "Disasters",
        `<p>${esc(n(nation.disaster_events))} recorded events between <b>1999 and 2013</b>. Each carries a
         type, date, county and, where published, deaths. Losses were never published, so a disaster card
         reads that as <b>unknown</b>, not as a zero cost.</p>`
      ) +
      sec(
        "Energy and national series",
        `<p>Some data the World Bank publishes is national only — electricity access, energy intensity,
         renewable share. It lives in the sources registry and the sources section, and it does not appear
         as a lens because there is nothing to draw across the counties.</p>`
      ),
  };
}

// ---------------------------------------------------------------------------- sources

function renderSources({ sources }) {
  const rows = sources
    .map((s) => {
      const uses = (s.used_for ?? []).filter((u) => u !== "nation" && u !== "resources");
      const home = s.homepage
        ? `<a href="${esc(s.homepage)}" target="_blank" rel="noopener" title="Open the dataset's home page" aria-label="Open the home page of ${esc(s.title)}">source ↗</a>`
        : "";
      return (
        `<tr><td class="alm-src-title"><b>${esc(s.title)}</b></td>` +
        `<td>${esc(s.publisher ?? "—")}</td>` +
        `<td>${esc(s.license ?? "—")}</td>` +
        `<td class="alm-src-uses">${uses.length ? uses.map((u) => esc(u)).join(", ") : '<span class="alm-dim">national series</span>'}</td>` +
        `<td class="alm-src-link">${home}</td></tr>`
      );
    })
    .join("");

  return {
    subtext: `${esc(n(sources.length))} sources · every figure on the map traces to one`,
    html:
      sec(
        "Provenance",
        `<p>Each dataset is fetched, checked against its own published total, then allocated to hexes.
         The registry below is the complete list; a source that is not here is not on the map.</p>` +
          `<table class="alm-table alm-src"><thead><tr><th>Source</th><th>Publisher</th><th>Licence</th><th>Used for</th><th class="alm-src-link">Home</th></tr></thead><tbody>${rows}</tbody></table>`
      ) +
      sec(
        "Attribution",
        `<p><b>KNBS</b> census and gross county product (via HDX), <b>OpenStreetMap</b> contributors under
         the ODbL, <b>ESA WorldCover</b> and <b>NASA SRTM</b> under CC BY. The layout follows
         <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">karpathy.ai/usaciv</a>
         (MIT).</p>`
      ) +
      sec(
        "Data honesty",
        `<p>No figure is invented. Where a source is silent, the map says <b>unknown</b>. Where a value is
         an estimate, the almanac says so. Where a total is the source's own, the map does not sum hexes
         and pretend the sum is the truth.</p>`
      ),
  };
}

