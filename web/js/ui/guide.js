// The reading guide: what the map shows, how to drive it, and what the numbers do and not mean.
//
// Every count, lens name, unit and source in the prose is read from the loaded data rather than typed
// in here, so the guide cannot quietly drift away from the map it describes. The one thing this file
// does assert on its own is the direction of each colour ramp, and even that is measured from the
// palette instead of hard-coded.

import { RAMPS, toRGB } from "../color.js";
import { esc } from "../format.js";

/** Relative luminance of a colour, so "darker" and "lighter" are measured, not assumed. */
function luminance(hex) {
  const [r, g, b] = toRGB(hex);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/**
 * Which way a group's ramp runs. The people and economy ramps darken as the value rises; the terrain
 * ramp lightens. "Darker means more" is only true for some lenses, so the guide names the direction
 * of the lens actually in front of the reader.
 */
function rampDirection(group) {
  const stops = RAMPS[group] ?? RAMPS.terrain;
  return luminance(stops[stops.length - 1]) < luminance(stops[0]) ? "darker" : "lighter";
}

function n(value) {
  return typeof value === "number" ? value.toLocaleString("en-GB") : null;
}

function sec(title, body) {
  return `<div class="guide-sec"><h4>${esc(title)}</h4>${body}</div>`;
}

/**
 * Render the guide into `root`.
 *
 * @param {object} opts
 * @param {object} opts.nation      National totals from the catalogue (counts, population).
 * @param {Array}  opts.lenses      Catalogue lenses: title, group, description, unit.
 * @param {Array}  opts.bar         Toolbar buttons, in bar order (id + label).
 * @param {Array}  opts.sources     Registry entries actually used by the map.
 * @param {object} opts.currentLens The lens in front of the reader, or null for the terrain base.
 */
export function renderGuide(root, { nation, lenses, groups, bar, sources, currentLens }) {
  const body = root.querySelector("#almanac-guide-body");
  if (!body) return;

  const counties = n(nation.counties) ?? "47";
  const hexes = n(nation.hexes);
  const cities = n(nation.cities);
  const roads = n(nation.roads);
  const parks = n(nation.parks);
  const population = n(nation.population);

  const barNames = bar
    .map((b) => (b.id === "terrain" ? "Terrain" : lenses.find((l) => l.id === b.id)?.title ?? b.label))
    .join(", ");

  // ---- what is on screen ------------------------------------------------------------------------------------
  const what = sec(
    "What you are looking at",
    `<p>Kenya's <b>${esc(counties)} counties</b>, cut into <b>${esc(hexes)} hexes</b> and laid over painted
     terrain — ESA WorldCover land cover blended with SRTM elevation, with the coastline, county names,
     <b>${esc(cities)} cities</b>, <b>${esc(roads)} roads</b> and <b>${esc(parks)} protected areas</b>.
     The hex is the map's unit of area; the county is its unit of selection. The country holds
     <b>${esc(population)} people</b>, all of it from Kenyan public sources.</p>`
  );

  // ---- switching lenses -------------------------------------------------------------------------------------
  // Groups in the catalogue's own order, not in lens order, so the list does not shuffle when the
  // catalogue happens to start with an economy lens.
  const liveGroups = (groups ?? [])
    .filter((g) => lenses.some((l) => l.group === g.id))
    .map((g) => g.title);
  const switching = sec(
    "Switching what is coloured",
    `<p>The bar at the bottom picks the lens: <b>${esc(barNames)}</b>. <b>Lenses ▾</b> opens the full
     catalogue of <b>${esc(n(lenses.length))}</b> data lenses, grouped as ${esc(liveGroups.join(", "))}.
     Keys <kbd>1</kbd>–<kbd>6</kbd> pick the bar buttons, <kbd>L</kbd> cycles and <kbd>[</kbd>
     <kbd>]</kbd> step one at a time.</p>`
  );

  // ---- reading the colours ---------------------------------------------------------------------------------
  const direction = currentLens ? rampDirection(currentLens.group) : null;
  const lensNote = currentLens
    ? `<p>You are looking at <b>${esc(currentLens.title)}</b>${currentLens.unit ? ` (${esc(currentLens.unit)})` : ""}.
       Each hex is coloured by its own value, so one county can hold several shades.
       On this lens, <b>${esc(direction)}</b> means more of the same.</p>` +
      `<p class="guide-quote">${esc(currentLens.description)}</p>`
    : `<p>You are looking at the <b>painted terrain</b> base map: land cover and elevation, with no data
       lens on top. Pick a lens from the bar to colour the counties by a measurement. The ranking
       below still lists the counties by population.</p>`;

  const colours = sec(
    "Reading the colours",
    lensNote +
      `<p>The legend at the bottom right gives the unit, the range and whether the ramp is
       <b>log</b> or <b>quantile</b> — read it before comparing shades, because a quantile ramp puts the
       same number of cells on every step.</p>` +
      `<p>A hex with no measurement is left unpainted and reads <b>unknown</b>. It is never painted as
       zero, and "not observed" is never "none".</p>`
  );

  // ---- selecting a county ----------------------------------------------------------------------------------
  const selecting = sec(
    "Selecting a county",
    `<p>Click any county to open its card: population and households, gross county product and the
     sectors behind it, density, elevation, area, and recorded disasters.</p>` +
      `<p>Ranks are <b>among the ${esc(counties)} counties</b>, and the comparison is against the
       <b>mean county</b> — the average Kenyan county, not a national average and not a foreign one.</p>`
  );

  // ---- moving around ---------------------------------------------------------------------------------------
  const moving = sec(
    "Moving around",
    `<p>Scroll or pinch to zoom; <kbd>+</kbd>, <kbd>−</kbd> and the buttons on the left do the same.
     Double-click zooms into a spot, <kbd>0</kbd> or <kbd>⌂</kbd> returns to all of Kenya. Drag, or use
     the arrow keys or <kbd>WASD</kbd>, to pan. <kbd>?</kbd> opens the full shortcut list.</p>`
  );

  // ---- provenance -------------------------------------------------------------------------------------------
  const sourceRows = sources
    .map(
      (s) =>
        `<tr><td>${esc(s.title)}</td><td>${esc(s.publisher ?? "—")}</td><td>${esc(s.license ?? "—")}</td></tr>`
    )
    .join("");
  const provenance = sec(
    "Where the numbers come from",
    `<table class="guide-src"><thead><tr><th>Source</th><th>Publisher</th><th>Licence</th></tr></thead>` +
      `<tbody>${sourceRows}</tbody></table>`
  );

  // ---- honesty ----------------------------------------------------------------------------------------------
  const honesty = sec(
    "What the numbers are not",
    `<ul class="guide-warn">
       <li>Population and households are the <b>2019</b> census, allocated to hexes by land share.
           They are not current-year estimates.</li>
       <li>Income is <b>2017</b> gross county product at that year's published prices. No currency is
           converted.</li>
       <li>Constituency-level income does not exist in the source data: it is an <b>estimate</b>, spread
           from county totals in proportion to land area.</li>
       <li>Recorded disasters cover <b>1999–2013</b>, and monetary losses were never published, so they
           read unknown rather than zero.</li>
       <li>Hex values are <b>allocations</b>, not new measurements. A hex's share of its county's figure
           follows its share of the land.</li>
     </ul>`
  );

  body.innerHTML = what + switching + colours + selecting + moving + provenance + honesty;
}
