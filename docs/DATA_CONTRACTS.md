# Data contracts

Every dataset in `web/data/` is validated against a schema in
`pipeline/core/contracts.py` before it is written. If a dataset does not
validate, the build fails loudly instead of shipping a map that lies.

## The three rules

1. **Unknown is `null`.** Not measured, not published, not applicable → `null`.
   `0` means *measured, and it is zero*. The UI renders `null` as "unknown"
   (grey, hatched) so a reader never mistakes a gap for a value.
2. **Units are declared.** Every numeric field names its unit in the schema:
   `people`, `households`, `KSh million`, `USD`, `km2`, `m`, `degrees`,
   `index`, `map km`, `lens unit`.
3. **Provenance is mandatory.** Any record carrying a number carries a
   `source_id` that resolves to an entry in the source registry
   (`web/data/sources.json`), which in turn resolves to a file in
   `data/raw/<source_id>/` and its `manifest.json` where a download was
   retained. Prepass-only sources (SRTM, WorldCover) are documented in
   `docs/VALIDATION.md` instead.

## Datasets

| File | Top-level keys | Record | What it holds |
|---|---|---|---|
| `world.json` | `meta`, `projection`, `grid`, `bounds` | – | Albers parameters, hex grid parameters, country bounds |
| `counties.json` | `meta`, `counties` | county | The 47 counties: geometry, population, GCP, hazards |
| `hexes.json` | `meta`, `hexes` | hex | Every hex: position, county assignment, terrain |
| `cities.json` | `meta`, `cities` | city | Cities and towns with population where published |
| `lenses.json` | `meta`, `lenses` | lens | Map lenses: unit, domain, per-hex values |
| `infrastructure.json` | `meta`, `roads`, `airports`, `parks` | road / airport | Highways, airports, protected areas |
| `hazards.json` | `meta`, `events`, `by_county` | event | Natural disaster events (KNBS NDII) |
| `districts.json` | `meta`, `districts` | district | Sub-counties with GCP specialisation |
| `catalog.json` | `meta`, `groups`, `lenses`, `nation` | lens | UI lens catalog, groups and 11 national headline figures |
| `sources.json` | `sources` | – | Source registry: publisher, licence, url, retrieval info |

`nation.json` and `resources.json` are not emitted in v1; the national figures
(e.g. `population`, `gcp_total`, `road_km`) live in `catalog.json → nation`.

## County record

```json
{
  "id": "KE-30",
  "name": "Nairobi",
  "slug": "nairobi",
  "code": "47",
  "area_km2": 707.32,
  "centroid": [36.864405, -1.292745],
  "bbox": [36.65987, -1.44406, 37.104515, -1.160461],
  "population": 4397073,
  "population_male": 2192452,
  "population_female": 2204376,
  "households": 1506888,
  "pop_density_per_km2": 6247,
  "gcp_total_ksh_m": 1492323,
  "gcp_sectors": {"Agriculture, forestry and fishing": 4102, "FISIM": -168283},
  "hazards": null,
  "elevation_m": 1732.0,
  "source_id": "knbs_census_2019"
}
```

`gcp_sectors` keeps the sector names exactly as KNBS publishes them (including
`FISIM`, which is negative by definition and is stored as published, not
clamped to zero).

## Hex record

```json
{
  "id": 1187, "col": 17, "row": 33,
  "x": 294.6, "y": 495.0,
  "lon": 37.0241, "lat": -0.5239,
  "county_id": "KE-30",
  "county_share": 1.0,
  "elevation_m": 1612.0,
  "slope_deg": 4.2,
  "landcover": {"built_up": 0.31},
  "source_id": "srtm_1arcsec"
}
```

* `county_id` is the county containing the hex **centre**.
* `county_share` is the share of the hex area inside that county (area-weighted
  fallback for hexes that straddle a boundary). `null` when the hex is
  completely outside Kenya.
* `lon`/`lat` are the inverse projection of the hex centre.

## Lens record

```json
{
  "id": "gcp_total",
  "title": "Gross County Product",
  "group": "economy",
  "unit": "KSh million",
  "format": "ksh",
  "description": "KNBS 2017 Gross County Product at current prices (KSh million)",
  "source_id": "knbs_gcp_2017",
  "source_label": "KNBS Gross County Product 2017",
  "min": 22.69,
  "max": 692814.76,
  "values": {"1187": 692814.76, "1188": null},
  "county_values": {"KE-30": 1492323},
  "national": 7524709.0
}
```

`values` maps hex id (as a string, because JSON object keys are strings) to a
number or `null`.

## Coordinate spaces

* **lon/lat** — WGS84 degrees, the space the source data lives in.
* **map km** — Albers equal-area conic (standard parallels −4° and +4°, central
  meridian 38° E), shifted so the top-left of the map is (0, 0) and **y points
  down**, like screen coordinates. Hexes, roads and cities are all stored in
  map km.
* The browser mirrors the projection and the hex grid in `web/js/geo.js` and
  `web/js/hex.js`; both files are checked against the Python originals by
  `tests/test_hexgrid.py`.

## Files in `data/raw/`

```
data/raw/<source_id>/
    manifest.json      url, sha256, bytes, retrieved (per file)
    <the raw files>
```

`data/raw/` and `data/interim/` are git-ignored: they are big and reproducible
from the registry. `web/data/` *is* committed (10 JSON files), so the map
renders from a clone without running the pipeline.

## Prepass boundary

The runtime pipeline imports **only the standard library**. Three datasets need
work the runtime should not do — a resumable multi-GB tile download, a 350 MB
PBF parse, and 900 MB GeoTIFF plates — so each is handled by a one-off script
under `tools/`. Only one of them needs a decoder that is not in the stdlib:

| Script | Input | Output | Decoder |
|---|---|---|---|
| `tools/fetch_srtm.sh` | AWS `elevation-tiles-prod` skadi SRTM `.hgt.gz` tiles | `data/raw/srtm_1arcsec/*.hgt.gz`, cached as downloaded | `curl` + `gzip` (stdlib) |
| `tools/prep_srtm.py` | the cached skadi tiles | `tests/fixtures/srtm_sample.txt`; tile inventory and integrity checks (`--list`, `--validate`, `--stats`) | `gzip` + `array` (stdlib) |
| `tools/prep_osm.py` | Geofabrik `kenya-latest.osm.pbf` | `data/raw/osm_geofabrik/*.json` | `osmium` (pip, one-off only) |
| `tools/prep_worldcover.py` | ESA WorldCover COG plates | `data/interim/worldcover_coarse.txt` (one character per cell, ~600 m) | `urllib` + `zlib` COG overview reads (stdlib) |

SRTM has no intermediate text file: `pipeline/sources/terrain.py` decodes the
cached `.hgt.gz` tiles directly, a few at a time, so the whole grid stays
memory-flat. `pipeline/sources/worldcover.py` reads the coarse text raster.
Anything the runtime pipeline reads is text or JSON it can parse itself.
