"""Terrain builder: elevation + slope per 10 km hex -> lenses.json.

Each hex centre gets a 5x5 lattice of bilinear SRTM samples spanning 10 km
(the hex's own width, comfortably inside its 8.66 km inradius), from which we
take the median elevation and fit a least-squares plane for the slope.

Discipline, since this is the layer most likely to lie:

* A no-data SRTM post is ``None``, never ``0``. Hexes with too few valid
  samples get ``null`` elevation/slope — "we do not know", not "flat sea".
* Slope needs at least 4 valid samples to define a plane; below that it is
  ``null`` even when elevation is known.
* County values are the mean over that county's hexes, weighted by how much
  of each hex is actually in the county (``county_share``) — never a guess.

The runtime pipeline imports only gzip/struct/array; downloading and heavy
one-off decoding belong to ``tools/prep_srtm.py``.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from pipeline import __version__
from pipeline.core import mapspec
from pipeline.core.contracts import validate
from pipeline.core.paths import WEB_DATA
from pipeline.core.store import write_web

from ..sources import terrain

SOURCE_ID = "srtm_1arcsec"
SOURCE_LABEL = "NASA SRTM 1 arc-second (~30 m), skadi tiles via AWS elevation-tiles-prod"
GROUP = "terrain"
SPAN_KM = 10.0
LATTICE = 5


def _meta(sources) -> dict:
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "generator": __version__, "sources": list(sources)}


def _read_web(name: str) -> dict:
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


def _domain(values: dict) -> tuple:
    nums = [v for v in values.values() if isinstance(v, (int, float))]
    return (min(nums), max(nums)) if nums else (None, None)


def _lens(lens_id, title, unit, fmt, description, values, county_values, **extra) -> dict:
    lo, hi = _domain(values)
    return {"id": lens_id, "title": title, "group": GROUP, "unit": unit,
            "format": fmt, "description": description, "source_id": SOURCE_ID,
            "source_label": SOURCE_LABEL, "min": lo, "max": hi,
            "values": values, "county_values": county_values, **extra}


def _county_means(hexes: list[dict], values: dict[str, float | None]) -> dict[str, float | None]:
    """Area-weighted mean of hex values per county; None when nothing is known."""
    acc: dict[str, list[tuple[float, float]]] = {}
    for h in hexes:
        cid = h.get("county_id")
        v = values.get(str(h["id"]))
        if cid is None or v is None:
            continue
        w = h.get("county_share")
        w = float(w) if isinstance(w, (int, float)) and w > 0 else 1.0
        acc.setdefault(cid, []).append((v, w))
    out: dict[str, float | None] = {}
    for cid, pairs in acc.items():
        total_w = sum(w for _, w in pairs)
        out[cid] = round(sum(v * w for v, w in pairs) / total_w, 1) if total_w else None
    return out


def build_terrain() -> dict:
    mapspec.map_spec()  # fail early if the map spec is inconsistent
    hexdoc = _read_web("hexes.json")
    hexes = hexdoc["hexes"]
    counties = _read_web("counties.json")["counties"]

    cache = terrain.TileCache(maxsize=4)
    hex_elev: dict[str, float | None] = {}
    hex_slope: dict[str, float | None] = {}
    no_tile = no_data = 0

    for h in hexes:
        hid = str(h["id"])
        lon, lat = h.get("lon"), h.get("lat")
        if lon is None or lat is None or terrain.tile_name(lon, lat) is None:
            hex_elev[hid] = None
            hex_slope[hid] = None
            no_tile += 1
            continue
        if cache.get(terrain.tile_name(lon, lat)) is None:
            hex_elev[hid] = None
            hex_slope[hid] = None
            no_tile += 1
            continue
        samples = terrain.hex_samples(cache, lon, lat, SPAN_KM, LATTICE)
        if not samples:
            hex_elev[hid] = None
            hex_slope[hid] = None
            no_data += 1
            continue
        hex_elev[hid] = round(statistics.median(z for _, _, z in samples), 1)
        slope = terrain.plane_slope(samples)
        hex_slope[hid] = round(slope, 2) if slope is not None else None

    # Fill the hex records so the map can colour by elevation without a lens lookup.
    for h in hexdoc["hexes"]:
        hid = str(h["id"])
        h["elevation_m"] = hex_elev.get(hid)
        h["slope_deg"] = hex_slope.get(hid)
    errs = validate("hexes", hexdoc)
    if errs:
        raise ValueError("hexes contract: " + "; ".join(errs))
    write_web("hexes.json", hexdoc)

    county_elev = _county_means(hexes, hex_elev)
    county_slope = _county_means(hexes, hex_slope)

    # County records carry their own elevation for the profile panel.
    countydoc = _read_web("counties.json")
    for c in countydoc["counties"]:
        c["elevation_m"] = county_elev.get(c["id"])
    errs = validate("counties", countydoc)
    if errs:
        raise ValueError("counties contract: " + "; ".join(errs))
    write_web("counties.json", countydoc)

    desc_e = ("Median NASA SRTM 1 arc-second land elevation sampled on a 5x5 lattice across "
              "each 10 km hex (m above sea level). Ocean and SRTM no-data hexes are null — null "
              "means not measured, never 0. The skadi distribution fills some all-ocean tiles "
              "with bathymetry; a depth is not an elevation, so posts below sea level are "
              "treated as no-data rather than drawn as terrain.")
    desc_s = ("Terrain slope from a least-squares plane fitted to the SRTM samples across each "
              "hex (degrees from horizontal). Hexes with fewer than four valid samples are "
              "null, which is not the same as flat.")
    lenses = [
        _lens("elevation", "Elevation", "m", "int", desc_e, hex_elev, county_elev),
        _lens("slope", "Slope", "degrees", "float", desc_s, hex_slope, county_slope),
    ]
    doc = {"meta": _meta([SOURCE_ID]), "lenses": lenses}
    merged = _merge_lenses(doc)
    errs = validate("lenses", merged)
    if errs:
        raise ValueError("lenses contract: " + "; ".join(errs))
    write_web("lenses.json", merged)

    known_e = sum(1 for v in hex_elev.values() if v is not None)
    known_s = sum(1 for v in hex_slope.values() if v is not None)
    return {
        "hexes": len(hexes),
        "elevation_known": known_e,
        "slope_known": known_s,
        "no_tile": no_tile,
        "no_data": no_data,
        "elevation_range": _domain(hex_elev),
        "counties_with_elevation": sum(1 for v in county_elev.values() if v is not None),
        "counties": len(counties),
        "cache_misses": cache.misses,
    }


def _merge_lenses(terrain_doc: dict) -> dict:
    """Merge terrain lenses into the existing lenses.json (people/economy)."""
    existing = _read_web("lenses.json")
    by_id = {lens["id"]: lens for lens in existing.get("lenses", [])}
    for lens in terrain_doc["lenses"]:
        by_id[lens["id"]] = lens
    existing["lenses"] = list(by_id.values())
    existing.setdefault("meta", {})
    existing["meta"]["sources"] = sorted(set(existing["meta"].get("sources") or []) | {SOURCE_ID})
    existing["meta"]["generated"] = terrain_doc["meta"]["generated"]
    existing["meta"]["generator"] = terrain_doc["meta"]["generator"]
    return existing
