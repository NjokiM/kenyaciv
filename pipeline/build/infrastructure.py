"""Infrastructure + cities builders: OSM extract -> infrastructure.json, cities.json.

Roads keep their OSM geometry (already lon/lat in the extract); here they are
projected into map km, simplified to every Nth point when long, and lengths
are computed in projected km. Airports and parks carry the same treatment.
City population stays the OSM `population` tag — when OSM does not know, the
value is null, never 0 (KNBS census city figures land in a later task if at
all; we do not guess).
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone

from pipeline import __version__
from pipeline.core import mapspec
from pipeline.core.contracts import validate
from pipeline.core.store import write_web

from ..sources import osm

SOURCE_ID = osm.SOURCE_ID
SOURCE_LABEL = "OpenStreetMap via Geofabrik Kenya extract (kenya-latest.osm.pbf)"
# A 10 km hex cannot show a 200 m roundabout stub: keeping them triples the file
# with invisible noise (2,892 ways projected to 0.0 km). Roads shorter than this
# are dropped; the rest are simplified to SIMPLIFY_TOL_KM.
MIN_ROAD_KM = 0.5
SIMPLIFY_TOL_KM = 0.12  # Douglas-Peucker tolerance, ~1/80th of a hex


def _meta() -> dict:
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "generator": __version__, "sources": [SOURCE_ID],
            "source_label": SOURCE_LABEL}


def _project_raw(points: list[list[float]], projection) -> list[list[float]]:
    """Every point projected to map km, unrounded."""
    return [list(projection(lon, lat)) for lon, lat in points]

def _perp_km(p, a, b) -> float:
    """Perpendicular distance from p to segment ab, in map km."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

def _simplify(points: list[list[float]], tol: float = SIMPLIFY_TOL_KM) -> list[list[float]]:
    """Douglas-Peucker: drop points within `tol` km of the line they sit on."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        worst, worst_k = 0.0, -1
        for k in range(i + 1, j):
            d = _perp_km(points[k], points[i], points[j])
            if d > worst:
                worst, worst_k = d, k
        if worst > tol and worst_k > 0:
            keep[worst_k] = True
            stack.append((i, worst_k))
            stack.append((worst_k, j))
    return [p for p, k in zip(points, keep) if k]

def _round(points: list[list[float]]) -> list[list[float]]:
    return [[round(x, 2), round(y, 2)] for x, y in points]

def _project_points(points: list[list[float]], projection) -> list[list[float]]:
    """Project lon/lat to map km, simplify, round, and collapse duplicates."""
    out = _round(_simplify(_project_raw(points, projection)))
    dedup = [out[0]] if out else []
    for p in out[1:]:
        if p != dedup[-1]:
            dedup.append(p)
    return dedup


def _length_km(points: list[list[float]]) -> float:
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += math.hypot(x2 - x1, y2 - y1)
    return round(total, 1)

def _ring_area_km2(ring: list[list[float]]) -> float:
    """Shoelace area of a projected ring, in km² (map km are true km: equal-area)."""
    area = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        area += x1 * y2 - x2 * y1
    return round(abs(area) / 2.0, 1)


def build_infrastructure() -> dict:
    projection, grid = mapspec.map_spec()
    roads = []
    for r in osm.roads():
        pts = _project_points(r["points"], projection)
        if len(pts) < 2:
            continue
        length = _length_km(pts)
        if length < MIN_ROAD_KM:
            continue
        roads.append({
            "id": r["id"], "name": r["name"], "kind": r["kind"],
            "length_km": length, "points": pts, "source_id": SOURCE_ID,
        })
    airports = []
    for a in osm.airports():
        x, y = projection(a["lon"], a["lat"])
        airports.append({
            "id": a["id"], "name": a["name"], "iata": a.get("iata"),
            "kind": a["kind"], "lon": a["lon"], "lat": a["lat"],
            "x": round(x, 2), "y": round(y, 2), "source_id": SOURCE_ID,
        })
    parks = []
    for p in osm.parks():
        rings = []
        for ring in p.get("rings", []):
            pts = _project_points(ring, projection)
            if len(pts) >= 3:
                rings.append(pts)
        if not rings:
            continue
        parks.append({
            "id": p["id"], "name": p["name"], "designation": p["designation"],
            "rings": rings, "area_km2": _ring_area_km2(rings[0]), "source_id": SOURCE_ID,
        })
    data = {"meta": _meta(), "roads": roads, "airports": airports, "parks": parks}
    errs = validate("infrastructure", data)
    if errs:
        raise ValueError("infrastructure contract: " + "; ".join(errs))
    write_web("infrastructure.json", data)
    return data


def build_cities() -> dict:
    projection, grid = mapspec.map_spec()
    from pipeline.core.paths import WEB_DATA
    hexes = {h["id"]: h for h in json.loads((WEB_DATA / "hexes.json").read_text())["hexes"]}
    cities = []
    for p in osm.places():
        if not p.get("name"):
            continue
        x, y = projection(p["lon"], p["lat"])
        hex_id = grid.cell_at(x, y)
        county_id = (hexes.get(hex_id) or {}).get("county_id")
        cities.append({
            "id": p["id"], "name": p["name"], "kind": p["kind"],
            "county_id": county_id,
            "lon": p["lon"], "lat": p["lat"],
            "x": round(x, 2), "y": round(y, 2),
            "population": p.get("population"),
            "source_id": SOURCE_ID,
        })
    cities.sort(key=lambda c: (-(c["population"] or 0), c["name"]))
    data = {"meta": _meta(), "cities": cities}
    errs = validate("cities", data)
    if errs:
        raise ValueError("cities contract: " + "; ".join(errs))
    write_web("cities.json", data)
    return data


if __name__ == "__main__":
    build_infrastructure()
    build_cities()
