"""Lenses: population, households, GCP and constituency estimates per hex.

KNBS publishes these numbers at county level only. A hex's value is the
county total split across the hexes assigned to that county in proportion to
each hex's ``county_share`` (our estimate of how much of the hex is land in
that county); because grid cells are equal-area, this is an area-weighted
allocation. Published county totals remain exact in ``county_values`` and
``national`` — the allocation is a display device, not a new statistic.

There is no official constituency-level GCP. The ``districts`` lens allocates
each county's GCP to its GADM ADM2 constituencies by land area and says so in
its description; a missing value is always ``null``, never ``0``.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from functools import lru_cache

from pipeline import __version__
from pipeline.core import geo, mapspec
from pipeline.core.contracts import validate
from pipeline.core.paths import RAW, WEB_DATA
from pipeline.core.store import load_interim, write_web

from ..sources import gadm
from ..sources.geoboundaries import polygons_of

GROUPS = [
    {"id": "people", "name": "People"},
    {"id": "economy", "name": "Economy"},
    {"id": "places", "name": "Places"},
]

SOURCE_LABELS = {
    "knbs_census_2019": "KNBS 2019 Census (via HDX)",
    "knbs_gcp_2017": "KNBS Gross County Product 2017",
    "gadm_kenya": "GADM 4.1 constituencies + KNBS GCP 2017",
}


def meta(sources) -> dict:
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": __version__,
        "sources": list(sources),
    }


def _clean(s: str) -> str:
    return "".join(c for c in s.lower() if c.isalnum())


def _read_web(name: str) -> dict:
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


def _join_by_key(counties: list[dict], rows: list[dict], key: str) -> dict[str, dict]:
    out = {}
    for row in rows:
        k = row.get("key") or _clean(row.get("name", ""))
        if k:
            out[_clean(k)] = row
    return out


def _weights(hexes: list[dict], county_id: str) -> dict[int, float]:
    cells = [h for h in hexes if h.get("county_id") == county_id]
    weights = {h["id"]: max(h.get("county_share") or 0.0, 0.0) for h in cells}
    if not weights or sum(weights.values()) == 0:
        weights = {h["id"]: 1.0 for h in cells}
    return weights


def _spread(county_id: str | None, value: float | None, hexes: list[dict],
            *, integer: bool = False) -> dict[str, float | int | None]:
    """Allocate one county total over its hexes; null stays null."""
    if county_id is None or value is None:
        return {}
    weights = _weights(hexes, county_id)
    total = sum(weights.values())
    if total == 0:
        return {}
    return {
        str(hid): (round(value * w / total) if integer else round(value * w / total, 2))
        for hid, w in weights.items()
    }


def _domain(values: dict[str, float | int | None]) -> tuple[float | None, float | None]:
    nums = [v for v in values.values() if isinstance(v, (int, float))]
    if not nums:
        return None, None
    return min(nums), max(nums)


def _lens(lens_id: str, title: str, group: str, unit: str, fmt: str, description: str,
          source_id: str, values: dict, county_values: dict, national, **extra) -> dict:
    lo, hi = _domain(values)
    lens = {
        "id": lens_id, "title": title, "group": group, "unit": unit, "format": fmt,
        "description": description, "source_id": source_id,
        "source_label": SOURCE_LABELS[source_id],
        "min": lo, "max": hi, "values": values, "county_values": county_values,
        **extra,
    }
    if national is not None:
        lens["national"] = national
    return lens


def enrich_counties() -> dict:
    """Join census + GCP values into counties.json (called by the counties builder)."""
    counties = _read_web("counties.json")
    rows = counties["counties"]
    try:
        census = _join_by_key(rows, load_interim("knbs_census_2019")["counties"], "key")
        gcp = _join_by_key(rows, load_interim("knbs_gcp_2017")["counties"], "key")
    except FileNotFoundError:
        return counties
    aliases = {"tharaka": "tharakanithi"}
    for county in rows:
        key = _clean(county["name"])
        key = aliases.get(key, key)
        c = census.get(key)
        g = gcp.get(key)
        if c:
            for field in ("population", "population_male", "population_female",
                          "households", "pop_density_per_km2"):
                county[field] = c.get(field)
        if g:
            county["gcp_total_ksh_m"] = g.get("gcp_total_ksh_m")
            county["gcp_sectors"] = g.get("gcp_sectors")
        county["source_id"] = "knbs_census_2019"
    errs = validate("counties", counties)
    if errs:
        raise ValueError("counties contract: " + "; ".join(errs))
    write_web("counties.json", counties)
    return counties


@lru_cache(maxsize=1)
def _district_shapes() -> tuple[list[dict], geo.ShapeIndex]:
    projection, _ = mapspec.map_spec()
    features = gadm.load_zip_features(RAW / "gadm_kenya" / gadm.ADM2_ZIP)
    shapes = []
    for f in features:
        rings = [[projection(lon, lat) for lon, lat in ring]
                 for ring in geo.geojson_rings(f["geometry"])]
        shapes.append(geo.Shape(rings))
    return features, geo.ShapeIndex(shapes, cell_km=50.0)


def build_districts(counties: list[dict], hexes: list[dict]) -> None:
    """Write districts.json with area-allocated GCP estimates and sector labels."""
    by_id = {c["id"]: c for c in counties}
    sectors_by_district = {}
    interim = load_interim("gadm_kenya")["districts"]
    areas: dict[str, float] = {}
    for d in interim:
        areas[d["county_id"]] = areas.get(d["county_id"], 0.0) + (d["area_km2"] or 0.0)
    enriched = []
    for d in interim:
        county = by_id.get(d["county_id"])
        county_gcp = county.get("gcp_total_ksh_m") if county else None
        denom = areas.get(d["county_id"]) or 0.0
        estimate = (county_gcp * d["area_km2"] / denom
                    if county_gcp is not None and denom else None)
        sectors = (county.get("gcp_sectors") if county else None)
        sector = None
        if isinstance(sectors, dict):
            candidates = [(v, k) for k, v in sectors.items()
                          if isinstance(v, (int, float)) and k != "FISIM"]
            if candidates:
                sector = max(candidates)[1]
        rec = {
            "id": d["id"], "name": d["name"], "county_id": d["county_id"],
            "gcp_total_ksh_m": round(estimate, 2) if estimate is not None else None,
            "gcp_sectors": None,
            "population": None, "source_id": "gadm_kenya",
            "constituency_code": d["constituency_code"],
            "area_km2": d["area_km2"],
            "sector_estimate": sector,
            "estimate_note": "county GCP × constituency land-area share; KNBS publishes no constituency GCP",
        }
        enriched.append(rec)
        sectors_by_district[d["id"]] = sector
    errs = validate("districts", {"meta": meta(("gadm_kenya", "knbs_gcp_2017")),
                                  "districts": enriched})
    if errs:
        raise ValueError("districts contract: " + "; ".join(errs))
    write_web("districts.json", {"meta": meta(("gadm_kenya", "knbs_gcp_2017")),
                                 "districts": enriched})
    return enriched, sectors_by_district


def build_lenses() -> dict:
    counties = _read_web("counties.json")["counties"]
    hexes = _read_web("hexes.json")["hexes"]
    enrich_counties()
    counties = _read_web("counties.json")["counties"]
    by_id = {c["id"]: c for c in counties}
    lenses = []

    for field, lens_id, title, unit, fmt, group, source in [
        ("population", "population", "Population", "people", "int", "people", "knbs_census_2019"),
        ("households", "households", "Households", "households", "int", "people", "knbs_census_2019"),
        ("gcp_total_ksh_m", "gcp_total", "Gross County Product", "KSh million", "ksh",
         "economy", "knbs_gcp_2017"),
    ]:
        values: dict[str, float | int | None] = {}
        county_values = {}
        national = 0.0
        for c in counties:
            value = c.get(field)
            county_values[c["id"]] = value
            if isinstance(value, (int, float)):
                national += value
            values.update(_spread(c["id"], value, hexes,
                                  integer=(field != "gcp_total_ksh_m")))
        # Hexes with no county keep an explicit null.
        for h in hexes:
            values.setdefault(str(h["id"]), None)
        note = ("KNBS 2019 census county total, allocated across the hexes of the county in "
                "proportion to each hex's land share (equal-area grid). County values and the "
                "national total are published figures, not sums of rounded hexes."
                if source == "knbs_census_2019" else
                "KNBS 2017 Gross County Product at current prices (KSh million), allocated across "
                "the hexes of the county in proportion to each hex's land share. Negative FISIM "
                "is kept as published; no FX conversion is applied.")
        lenses.append(_lens(lens_id, title, group, unit, fmt, note, source,
                            values, county_values, round(national, 2)))

    enriched, sectors = build_districts(counties, hexes)
    district_by_id = {d["id"]: d for d in enriched}
    features, index = _district_shapes()
    district_values: dict[str, float | None] = {}
    for h in hexes:
        x, y = h["x"], h["y"]
        k = index.locate(x, y)
        if k < 0:
            for dx, dy in [(2, 0), (-2, 0), (0, 2), (0, -2)]:
                k = index.locate(x + dx, y + dy)
                if k >= 0:
                    break
        if k < 0:
            district_values[str(h["id"])] = None
            continue
        p = features[k]["properties"]
        rec = district_by_id.get(p["GID_2"])
        district_values[str(h["id"])] = rec["gcp_total_ksh_m"] if rec else None
    labels = {d["id"]: {"name": d["name"], "county_id": d["county_id"],
                        "sector": sectors.get(d["id"])} for d in enriched}
    lenses.append(_lens(
        "districts", "Constituency GCP", "economy", "KSh million", "ksh",
        "KNBS does not publish constituency-level GCP. Each GADM 4.1 constituency is assigned "
        "its county's GCP in proportion to its land area; hexes show the estimate for the "
        "constituency they fall in. The dominant county sector is supplied in `labels` as a "
        "pointer only — it is not constituency data. Unknown areas are null.",
        "gadm_kenya", district_values,
        {c["id"]: None for c in counties}, None, labels=labels,
    ))
    data = {"meta": meta(tuple(SOURCE_LABELS)), "lenses": lenses}
    errs = validate("lenses", data)
    if errs:
        raise ValueError("lenses contract: " + "; ".join(errs))
    write_web("lenses.json", data)
    return data


if __name__ == "__main__":
    build_lenses()
