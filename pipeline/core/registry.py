"""Canonical source registry.

One entry per dataset, with the URL that was actually verified during recon,
the licence the publisher states, and an honest status:

* ``ready``         – a single file the stdlib fetcher can download and parse.
* ``needs-prepass`` – needs one-off work before the runtime pipeline can read
                      it: OSM needs ``osmium`` to decode the PBF; SRTM and
                      WorldCover are decoded by the stdlib (cached skadi tiles
                      read directly; COG overviews pulled by
                      ``tools/prep_worldcover.py``).
* ``optional``      – useful context but not required for the v1 map.

The URL for each entry was checked with HEAD/GET on 2026-12-01. The three HDX
files were downloaded and verified byte-for-byte against earlier recon copies
before being registered here.
"""

from __future__ import annotations

from .source import SourceInfo

GEO_URL = (
    "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/"
    "releaseData/gbOpen/KEN/ADM1/geoBoundaries-KEN-ADM1_simplified.geojson"
)
# GitHub's raw.githubusercontent serves git-lfs pointers for this repo; the
# media.githubusercontent URL serves the real bytes (861,584 B).

SOURCES: dict[str, SourceInfo] = {s.id: s for s in (
    SourceInfo(
        id="geoboundaries_adm1",
        title="Kenya county boundaries (ADM1)",
        publisher="geoBoundaries (WMGeoLab)",
        homepage="https://www.geoboundaries.org/",
        license="CC BY 4.0",
        description="47 simplified county polygons; properties shapeName and shapeISO (KE-xx).",
        used_for=["counties", "hexes"],
        status="ready",
        url=GEO_URL,
        rel_path="geoBoundaries-KEN-ADM1_simplified.geojson",
        retrieval_notes="Use media.githubusercontent.com; raw.githubusercontent.com returns a git-lfs pointer.",
    ),
    SourceInfo(
        id="gadm_kenya",
        title="GADM Kenya ADM1/ADM2 boundaries",
        publisher="GADM / UC Davis",
        homepage="https://gadm.org/data.html",
        license="CC BY-NC-SA 4.0 (academic/non-commercial use)",
        description="County (level 1) and sub-county (level 2) polygons and names.",
        used_for=["districts", "counties"],
        status="needs-prepass",
        retrieval_notes="JSON is distributed as .zip. URLs: https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_KEN_1.json.zip (106,226 B) and gadm41_KEN_2.json.zip (239,835 B).",
    ),
    SourceInfo(
        id="knbs_census_2019",
        title="Kenya 2019 Population and Housing Census – county totals",
        publisher="KNBS via Humanitarian Data Exchange (HDX)",
        homepage="https://data.humdata.org/dataset/kenya-population-per-county-from-census-report-2019",
        license="CC0 1.0 (Public Domain)",
        description="Per-county population, households, land area and density from the 2019 census.",
        used_for=["counties", "population", "households"],
        status="ready",
        url=(
            "https://data.humdata.org/dataset/fa58ed8d-1daa-48b6-bae1-19746c32c85f/resource/"
            "82f909ce-7358-48da-9639-8fe9c3318251/download/2019-population_census-report-per-county.csv"
        ),
        rel_path="census_county.csv",
        retrieval_notes="Numbers contain thousands separators and spaces; parse with a tolerant numeric helper.",
    ),
    SourceInfo(
        id="knbs_gcp_2017",
        title="Gross County Product by economic activity, 2017 (current prices)",
        publisher="KNBS via Humanitarian Data Exchange (HDX)",
        homepage="https://data.humdata.org/dataset/kenya-gross-county-product-gcp-by-economic-activities-per-county",
        license="CC BY 4.0",
        description="47 county rows plus the national total; 19 ISIC-style sectors, KSh million.",
        used_for=["counties", "gcp", "districts"],
        status="ready",
        url=(
            "https://data.humdata.org/dataset/5d7595e8-d66e-49b3-8715-66eedd87a170/resource/"
            "f549cb0f-a7ba-4086-967d-4ad8347b1ab0/download/"
            "gross-county-product-gcp-by-economic-activities-2017_current-prices-.xlsx"
        ),
        rel_path="gcp_2017_current_prices.xlsx",
        retrieval_notes="Parse with stdlib zipfile + xml.etree (no openxl). FISIM is legitimately negative.",
    ),
    SourceInfo(
        id="ndii_disasters",
        title="National Natural Disaster Inventory (1999–2013)",
        publisher="National Disaster Management Unit / KNBS via HDX",
        homepage="https://data.humdata.org/dataset/kenya-natural-disaster-inventory-mapped-by-event-type-1999-2013",
        license="CC0 1.0 (Public Domain)",
        description="1,372 events: event type, county, date, deaths, losses USD and coordinates.",
        used_for=["hazards"],
        status="ready",
        url=(
            "https://data.humdata.org/dataset/99687670-1f82-4b6b-86e6-70b6fee18734/resource/"
            "2ebef02a-72a0-4816-87b8-f295ad1f0fab/download/national_natural_disaster_inventory.csv"
        ),
        rel_path="national_natural_disaster_inventory.csv",
    ),
    SourceInfo(
        id="worldbank_energy",
        title="World Bank energy indicators for Kenya (national only)",
        publisher="World Bank (WDI API v2)",
        homepage="https://data.worldbank.org/country/kenya",
        license="CC BY 4.0",
        description="National time series: electricity access, energy intensity, renewable share, etc.",
        used_for=["nation", "resources"],
        status="optional",
        retrieval_notes=(
            "Fetch one indicator at a time from "
            "https://api.worldbank.org/v2/country/KEN/indicator/<CODE>?format=json&per_page=20000 "
            "(the semicolon-separated multi-indicator form returns 'Invalid value'). "
            "Curated codes: EG.ELC.ACCS.ZS, EG.ELC.ACCS.RU.ZS, EG.ELC.ACCS.UR.ZS, "
            "EG.EGY.PRIM.PP.KD, EG.FEC.RNEW.ZS, EG.ELC.FOSL.ZS, EG.ELC.COAL.ZS, "
            "EG.ELC.HYRO.ZS, EG.ELC.NGAS.ZS, EG.ELC.PETR.ZS, EG.USE.COMM.FO.ZS."
        ),
    ),
    SourceInfo(
        id="srtm_1arcsec",
        title="SRTM 1-arcsecond elevation tiles (Kenya footprint)",
        publisher="NASA / AWS elevation-tiles-prod (skadi)",
        homepage="https://registry.opendata.aws/terrain-tiles/",
        license="Public domain (NASA SRTM)",
        description="3601x3601 int16 big-endian .hgt.gz tiles at 1 arcsecond (~30 m).",
        used_for=["hexes", "elevation", "slope"],
        status="needs-prepass",
        retrieval_notes=(
            "Tiles: https://s3.amazonaws.com/elevation-tiles-prod/skadi/{N00|N03|S03}/{lat}{lon}.hgt.gz "
            "for longitudes 034-042 (N00E036 = 11,703,682 B; N03E036 = 7,690,761 B). "
            "One-off tools/prep_srtm.py writes a text raster the runtime pipeline reads."
        ),
    ),
    SourceInfo(
        id="osm_geofabrik",
        title="Kenya OpenStreetMap extract",
        publisher="OpenStreetMap contributors, via Geofabrik",
        homepage="https://download.geofabrik.de/africa/kenya.html",
        license="ODbL 1.0 (attribution required)",
        description="Roads, rail, places, airports and protected areas from the Kenya PBF.",
        used_for=["cities", "infrastructure"],
        status="needs-prepass",
        url="https://download.geofabrik.de/africa/kenya-latest.osm.pbf",
        rel_path="kenya-latest.osm.pbf",
        retrieval_notes="352,889,526 B (sha256 02f0fec…a6cfbd, retrieved 2026-12-02). "
        "Geofabrik rebuilds this file nightly, so byte counts drift between pulls — "
        "the manifest's sha256 is the real pin. One-off tools/prep_osm.py (osmium) "
        "writes compact JSON under data/raw/osm_geofabrik/.",
    ),
    SourceInfo(
        id="worldcover_2021",
        title="ESA WorldCover 10 m land cover 2021",
        publisher="ESA WorldCover project",
        homepage="https://worldcover2021.esa.int/",
        license="CC BY 4.0",
        description="11-class land cover raster; optional v1 lens.",
        used_for=["hexes", "landcover"],
        status="optional",
        retrieval_notes=(
            "Tiles: https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
            "ESA_WorldCover_10m_2021_v200_{N00|N03|S03}E0{36|39}_Map.tif (3x3 degree plates, "
            "~100 MB each, 108000x108000 px). v1 ships elevation+slope only: decoding these "
            "plates with the stdlib-only pipeline is disproportionate for an optional lens, "
            "so hexes.landcover stays null with an explicit note in README (Land cover)."
        ),
    ),
)}


def registry() -> list[SourceInfo]:
    """Registry entries in stable order (for web/data/sources.json)."""
    return [SOURCES[k] for k in sorted(SOURCES)]


# Additional files for sources whose canonical entry has several small parts.
# Big tile sets (SRTM, WorldCover) and the OSM PBF are fetched explicitly by
# their prepass scripts, never by `fetch --all`.
EXTRA_FILES: dict[str, dict[str, str]] = {
    "gadm_kenya": {
        "gadm41_KEN_1.json.zip": "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_KEN_1.json.zip",
        "gadm41_KEN_2.json.zip": "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_KEN_2.json.zip",
    },
}


def files_for(source_id: str) -> dict[str, str]:
    """All downloadable files of a source: {rel_path: url}."""
    info = SOURCES[source_id]
    out = {info.rel_path: info.url} if info.url and info.rel_path else {}
    out.update(EXTRA_FILES.get(source_id, {}))
    return out


def by_status(status: str) -> list[SourceInfo]:
    return [s for s in registry() if s.status == status]
