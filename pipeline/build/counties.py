"""Builder: world.json, counties.json and hexes.json.

One place turns the boundary sources into the three files the browser boots
with. County polygons come from geoBoundaries (the authority for the 47
official counties); GADM supplies the KNBS county code used by later builders.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from pipeline import __version__
from pipeline.core import geo, mapspec
from pipeline.core.contracts import validate
from pipeline.core.registry import SOURCES
from pipeline.core.store import load_interim, write_web

from ..sources.geoboundaries import polygons_of

SOURCE_IDS = ("geoboundaries_adm1", "gadm_kenya", "knbs_census_2019", "knbs_gcp_2017")


def meta(sources=SOURCE_IDS) -> dict:
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": __version__,
        "sources": list(sources),
    }


def ensure_interim() -> None:
    """Process the source files if their interim files are not there yet.

    Parsing is pure; the write is explicit. That split matters: it keeps a
    test that parses a synthetic file from overwriting the real interim
    store (which silently nulls every county downstream).
    """
    from ..sources import PROCESSABLE

    for source_id in SOURCE_IDS:
        source = PROCESSABLE[source_id]()
        try:
            load_interim(source.id)
        except FileNotFoundError:
            print(f"  processing {source.id} …")
            source.save(source.process())


def build_world() -> dict:
    spec = mapspec.spec_dict()
    data = {
        "meta": meta(("geoboundaries_adm1",)),
        "projection": spec["projection"],
        "grid": spec["grid"],
        "bounds": spec["bounds"],
        # The UI reads these rather than duplicating the constants in JS.
        "config": spec["config"],
    }
    errs = validate("world", data)
    if errs:
        raise ValueError("world contract: " + "; ".join(errs))
    write_web("world.json", data)
    return data


def _join_metrics(counties: list[dict]) -> None:
    """Attach census/GCP numbers when those sources have been processed."""
    def clean(s: str) -> str:
        return "".join(c for c in s.lower() if c.isalnum())

    def by_key(rows: list[dict]) -> dict[str, dict]:
        return {clean(r.get("key") or r.get("name", "")): r for r in rows}

    # geoBoundaries prints "Tharaka"; KNBS/GADM "Tharaka-Nithi".
    aliases = {"tharaka": "tharakanithi"}
    try:
        census = by_key(load_interim("knbs_census_2019")["counties"])
        gcp = by_key(load_interim("knbs_gcp_2017")["counties"])
    except FileNotFoundError:
        return
    for county in counties:
        key = clean(county["name"])
        key = aliases.get(key, key)
        c, g = census.get(key), gcp.get(key)
        if c:
            for field in ("population", "population_male", "population_female",
                          "households", "pop_density_per_km2"):
                county[field] = c.get(field)
        if g:
            county["gcp_total_ksh_m"] = g.get("gcp_total_ksh_m")
            county["gcp_sectors"] = g.get("gcp_sectors")
        if c or g:
            county["source_id"] = "knbs_census_2019"


def build_counties() -> dict:
    ensure_interim()
    counties = list(load_interim("geoboundaries_adm1")["counties"])
    codes = load_interim("gadm_kenya")["county_codes"]

    def clean(s: str) -> str:
        # GADM prints "WestPokot"/"HomaBay"; geoBoundaries "West Pokot"/"Homa Bay".
        return "".join(c for c in s.lower() if c.isalnum())

    # geoBoundaries calls it "Tharaka"; GADM (and KNBS) "Tharaka-Nithi".
    aliases = {"tharaka": "Tharaka-Nithi"}
    by_name = {clean(name): info for name, info in codes.items()}
    by_name.update({clean(k): codes[v] for k, v in aliases.items() if v in codes})
    for county in counties:
        info = by_name.get(clean(county["name"]))
        if info:
            county["code"] = info["knbs_code"]
    _join_metrics(counties)
    data = {"meta": meta(), "counties": counties}
    errs = validate("counties", data)
    if errs:
        raise ValueError("counties contract: " + "; ".join(errs))
    write_web("counties.json", data)
    return data


def _sample_points(radius: float) -> list[tuple[float, float]]:
    """Centre, six inner corners and six edge midpoints of a pointy-top hex."""
    pts = [(0.0, 0.0)]
    for k in range(6):
        a = math.radians(30 + 60 * k)
        pts.append((0.49 * radius * math.cos(a), 0.49 * radius * math.sin(a)))
    for k in range(6):
        a = math.radians(60 * k)
        pts.append((0.55 * radius * math.cos(a), 0.55 * radius * math.sin(a)))
    return pts


def build_hexes() -> dict:
    ensure_interim()
    projection, grid = mapspec.map_spec()
    counties = load_interim("geoboundaries_adm1")["counties"]
    shapes = []
    for f in mapspec.county_features():
        rings_km = [[projection(lon, lat) for lon, lat in ring]
                    for ring in geo.geojson_rings(f["geometry"])]
        shapes.append(geo.Shape(rings_km))
    index = geo.ShapeIndex(shapes, cell_km=50.0)
    samples = _sample_points(grid.radius)
    hexes = []
    for row in range(grid.rows):
        for col in range(grid.cols):
            i = grid.index(col, row)
            x, y = grid.center(col, row)
            which = index.locate(x, y)
            share = None
            if which < 0:
                votes: dict[int, int] = {}
                for dx, dy in samples[1:]:
                    k = index.locate(x + dx, y + dy)
                    if k >= 0:
                        votes[k] = votes.get(k, 0) + 1
                if votes:
                    which = max(votes, key=lambda k: (votes[k], -k))
                    share = round(votes[which] / len(samples), 3)
            else:
                hits = sum(1 for dx, dy in samples[1:]
                           if index.locate(x + dx, y + dy) == which)
                share = round((hits + 1) / len(samples), 3)
            lon, lat = projection.inverse(x, y)
            hexes.append({
                "id": i,
                "col": col,
                "row": row,
                "x": round(x, 3),
                "y": round(y, 3),
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "county_id": counties[which]["id"] if which >= 0 else None,
                "county_share": share,
                "elevation_m": None,
                "slope_deg": None,
                "landcover": None,
                "source_id": "geoboundaries_adm1",
            })
    data = {"meta": meta(), "hexes": hexes}
    errs = validate("hexes", data)
    if errs:
        raise ValueError("hexes contract: " + "; ".join(errs))
    write_web("hexes.json", data)
    return data


def build_all() -> None:
    print("  building world.json …")
    build_world()
    print("  building counties.json …")
    build_counties()
    print("  building hexes.json …")
    build_hexes()


if __name__ == "__main__":
    build_all()
