"""The shared map specification: one projection and one hex grid.

Both the pipeline and the browser read the numbers produced here from
web/data/world.json, so the two never drift. The specification is fitted to
the cached county boundaries — no hand-tuned bounding box.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from . import geo
from .config import ALBERS, HEX_RADIUS_KM
from .hexgrid import HexGrid
from .paths import RAW

MARGIN_KM = 10.0
COUNTY_GEOJSON = "geoBoundaries-KEN-ADM1_simplified.geojson"


@lru_cache(maxsize=1)
def county_features() -> list[dict]:
    return geo.load_geojson(RAW / "geoboundaries_adm1" / COUNTY_GEOJSON)


def county_points() -> list[tuple[float, float]]:
    pts = []
    for feature in county_features():
        for ring in geo.geojson_rings(feature["geometry"]):
            pts.extend(ring)
    return pts


@lru_cache(maxsize=1)
def map_spec() -> tuple[geo.MapProjection, HexGrid]:
    """Return (projection, grid) fitted to the 47 county polygons."""
    pts = county_points()
    projection = geo.MapProjection.fit(pts, margin=MARGIN_KM)
    raw = [projection.albers(lon, lat) for lon, lat in pts]
    width = max(x for x, _ in raw) - min(x for x, _ in raw) + 2 * MARGIN_KM
    height = max(y for _, y in raw) - min(y for _, y in raw) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    return projection, grid


def spec_dict() -> dict:
    """The JSON the browser needs to rebuild the projection and grid."""
    projection, grid = map_spec()
    pts = county_points()
    xs, ys = [], []
    for lon, lat in pts:
        x, y = projection(lon, lat)
        xs.append(x)
        ys.append(y)
    return {
        "projection": projection.to_dict(),
        "grid": grid.to_dict(),
        "bounds": {
            "min_lon": min(lon for lon, _ in pts),
            "min_lat": min(lat for _, lat in pts),
            "max_lon": max(lon for lon, _ in pts),
            "max_lat": max(lat for _, lat in pts),
            "width_km": max(xs) - min(xs),
            "height_km": max(ys) - min(ys),
        },
        "config": {
            "hex_radius_km": HEX_RADIUS_KM,
            "albers": ALBERS,
            "currency": "KSh",
            "margin_km": MARGIN_KM,
        },
    }


def hex_at(lon: float, lat: float) -> int:
    """Index of the hex containing a lon/lat point, or -1 outside the grid."""
    projection, grid = map_spec()
    x, y = projection(lon, lat)
    return grid.cell_at(x, y)
