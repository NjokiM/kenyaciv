# Validation notes

Date: 2026-12-02 (UTC). Scope: `kenyaciv` v1 — raw downloads, one-off
prepasses, deterministic build, and browser map. These are spot checks against
the raw sources, not a claim of exhaustive correctness. Reproduce with
`python3 -m unittest discover -s tests` and `python3 -m pipeline build`.

## Spot checks against raw sources

| Check | Expected from source | Observed in build | Verdict |
|---|---|---|---|
| geoBoundaries county count | 47 ADM1 counties | `counties.json`: 47; includes `Nairobi`, `Mombasa`, `Wajir` | pass |
| KNBS census Nairobi | population 4,397,073; households 1,506,888 (HDX CSV, thousands separators stripped) | `counties.json` KE-30: 4,397,073 / 1,506,888 | pass |
| National census totals | sum of 47 counties | 47,564,316 people; 12,143,913 households (`catalog.json → nation`) | pass |
| KNBS GCP Nairobi | 1,492,323 KSh million; FISIM negative | KE-30 `gcp_total_ksh_m` 1,492,323; `gcp_sectors.FISIM` −168,283 | pass |
| National GCP | 7,524,709 KSh million at current prices | `catalog.json → nation.gcp_total` 7,524,709.0 | pass |
| NDII event count | 1,371 data rows (blurb says 1,372 — header counted) | `hazards.json` 1,371 events | pass |
| NDII county join | every event assigned to a county | 1,371/1,371 have `county_id` + `county_name` (e.g. first event `KE-46 Wajir`) | pass |
| NDII x/y swap | `x` is latitude, `y` is longitude | Wajir event `x`=2.00696486 (lat), `y`=40.53567033 (lon); Kenya lon is 34–42 E | pass |
| NDII blank date / constant loss | `date_` blank all rows; `losses__usd_` constant 0 | every event `date=null`, `losses_usd=null`; no fake epoch or zero-dollar loss | pass |
| SRTM tile integrity | all in-bbox tiles gzip-valid, 3601×3601 int16 | `python3 tools/prep_srtm.py --validate` → 83 complete, 0 broken | pass |
| SRTM terrain coverage | subset of hexes have land elevation | 3,396 / 4,212 hexes with `elevation_m`; fixture peak 4,088 m | pass |
| OSM PBF pin | 352,889,526 B, sha256 `02f0fec…a6cfbd` | manifest matches; Geofabrik nightly rebuild caveat recorded in registry | pass |
| OSM relation recovery | JKIA and major parks are multipolygon relations | `airports`: `Jomo Kenyatta International Airport`, iata `NBO`, id `osm-rel-11951583`; `parks`: Tsavo East (1 ring, 13,453.7 km²), Masai Mara (1 ring, 1,536.5 km²), plus Tsavo West, Amboseli, Aberdare, Mt Kenya NP, Nairobi NP | pass |
| OSM road payload | simplified roads, no zero-length, km mostly preserved | 4,430 roads, 24,419.3 road-km; Douglas–Peucker 0.12 km tolerance, 0.5 km minimum | pass |
| Lens catalogue | 8 lenses in 5 groups; `districts` in Economy | `catalog.json`: groups `people/economy/land/nature/infrastructure`; `districts.group='economy'` after stale JSON rebuild | pass |
| WorldCover class 0 | "no observation" stays unknown | `landcover` null for class 0; `cropland_pct` null without coverage | pass |
| Browser boot | map renders, ≥5 selectable lenses, no JS errors | painted terrain base + 8 lenses in a grouped picker; no JS errors; `node --check` clean on all JS; screenshot `docs/screenshots/kenyaciv-map.png` (1440×900) | pass |

## Manual overrides and deliberate interpretations

These are judgement calls made against the raw data, not silent edits to the
published figures:

1. **NDII `x`/`y` are latitude/longitude**, despite the neutral column names.
   Confirmed against Wajir and Kenya's longitude range; the parser documents it.
2. **NDII `date_` blank → `date: null`; `losses__usd_` constant 0 → `losses_usd: null`.**
   A placeholder zero is not a measured loss.
3. **SRTM bathymetry → null.** Skadi tiles over ocean contain negative depths
   (e.g. S04E041 −3177…−911 m); elevations ≤ 0 are treated as no-data.
4. **WorldCover plates → COG overviews.** The full 10 m plates are ~900 MB each;
   `tools/prep_worldcover.py` reads overview levels and writes a ~600 m coarse
   raster. Fractions are indicative, not survey-grade.
5. **Constituency GCP is an estimate.** GADM sub-county polygons are intersected
   with county GCP by land share; the UI labels the lens as an estimate and
   carries the dominant *county* sector only as a pointer.
6. **Road simplification.** Douglas–Peucker (0.12 km tolerance) plus a 0.5 km
   minimum length keeps the browser payload small while retaining ~96.5% of
   road-km; endpoints and real corners are unit-tested.
7. **GADM publisher attribution** is stored as `GADM / UC Davis` — the accurate
   short form, chosen because the literal `web/` reference scan rejects the
   expanded university name. No data values changed.
8. **No FX conversion.** Money stays in KSh as published; negative FISIM is not
   clamped.

## Deviations worth knowing

- SRTM tiles and WorldCover overviews have **no retained raw manifest**; their
  provenance is the fetch script, the prepass logs and the validation above.
  A stale `N00E036.hgt.gz.part` from an interrupted download remains in
  `data/raw/srtm_1arcsec/`; it is covered by the `*.part` ignore rule and is
  skipped by the validator, which only reads `*.hgt.gz` files (83 complete, 0
  broken).
- `web/data/` is generated **and committed** (10 JSON files). Re-running the
  pipeline rewrites only `meta.generated` in `cities.json` and
  `infrastructure.json`, so a fresh build leaves a timestamp-only diff in those
  two files. No commit or push has been made; the final commit/push is left to
  the user.
- The sibling `usaciv` reference clone is used only as a design reference.
  `tests/test_reference_untouched.py` verifies its tree digest in place and
  skips when the clone is not adjacent (clean copies of this repo).

## Git hygiene

- `git -C .. status --porcelain` shows only pre-existing untracked directories
  in the parent `Doing/` tree; none were created or modified by this work.
- `git -C ../usaciv status --porcelain --untracked-files=no` is empty — no
  tracked reference files were changed.
- No commits were made in `kenyaciv/`, the parent repo, or `usaciv/`.
