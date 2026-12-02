// Almanac: the label above the reading pane. The sections themselves live in guide.js, generated from
// the loaded catalogue so the reference describes the map on screen rather than a copy that can drift.
//
// State (which section, which county was last read) belongs to main.js; this module only writes.

import { renderGuide, SECTIONS } from "./guide.js";

/**
 * Paint one almanac section.
 *
 * @param {Document} root
 * @param {object}   opts
 * @param {string}   opts.section  Section id (SECTIONS[].id).
 * @param {object}   opts.guide    Live data: nation, lenses, groups, bar, sources, counties, currentLens, lensDoc.
 * @param {Function} opts.onPick   Open a county card: (countyId) => void.
 * @param {Function} opts.onPickLens Colour the map by a lens id.
 */
export function renderAlmanac(root, { section, guide, onPick, onPickLens }) {
  const valid = SECTIONS.some((s) => s.id === section) ? section : SECTIONS[0].id;
  renderGuide(root, valid, { ...guide, onPick, onPickLens });
}

export { SECTIONS, renderGuide };
