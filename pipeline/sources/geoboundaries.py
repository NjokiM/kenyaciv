"""geoBoundaries KEN ADM1: the 47 county polygons (the map's authority).

Geometry is simplified enough for the browser and detailed enough to give
honest county areas. Every county has ``shapeName`` and ``shapeISO``; the
latter (KE-43 etc.) is the stable id used throughout kenyaciv.
"""

from __future__ import annotations

import re

from pipeline.core import geo, mapspec

from ..core.registry import SOURCES
from ..core.source import Source

SOURCE_ID = "geoboundaries_adm1"


def polygons_of(geom: dict) -> list[list[list[tuple[float, float]]]]:
    """Geometry -> polygons, each polygon a list of rings (outer first).

    ``geo.geojson_rings`` deliberately flattens polygons into a bag of rings
    for point-in-shape tests; here we need the grouping to subtract holes and
    to keep separate islands instead of double-counting them.
    """
    t, c = geom["type"], geom["coordinates"]
    raw = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [
        [[(x, y) for x, y, *_ in ring] for ring in poly]
        for poly in raw
    ]


def signed_area(ring: list[tuple[float, float]]) -> float:
    """Shoelace area in map km2 (signed)."""
    return 0.5 * sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1])
    )


def ring_centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    """Area-weighted centroid of a ring; falls back to the vertex mean."""
    a = signed_area(ring)
    if abs(a) < 1e-9:
        xs = [x for x, _ in ring]
        ys = [y for _, y in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        cross = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    return cx / (6 * a), cy / (6 * a)


def polygon_area(poly: list[list[tuple[float, float]]]) -> float:
    """Outer ring minus any holes, always positive."""
    rings = sorted(poly, key=lambda r: abs(signed_area(r)), reverse=True)
    return abs(signed_area(rings[0])) - sum(abs(signed_area(r)) for r in rings[1:])


def polygon_centroid(poly: list[list[tuple[float, float]]]) -> tuple[float, float]:
    """Area-weighted centroid of the outer ring (good enough at this scale)."""
    outer = max(poly, key=lambda r: abs(signed_area(r)))
    return ring_centroid(outer)


def slugify(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "unknown"


class KenyaCountiesSource(Source):
    vintage = "geoBoundaries KEN ADM1 simplified"

    def __init__(self):
        super().__init__(SOURCES[SOURCE_ID])

    def fetch(self, force: bool = False) -> None:
        self.download_default(force=force)

    def process(self) -> dict:
        projection, _ = mapspec.map_spec()
        features = geo.load_geojson(self.raw_dir / self.info.rel_path)
        counties = []
        for f in features:
            p = f["properties"]
            polys_ll = polygons_of(f["geometry"])
            polys_km = [
                [[projection(lon, lat) for lon, lat in ring] for ring in poly]
                for poly in polys_ll
            ]
            area = sum(polygon_area(poly) for poly in polys_km)
            # Weight islands by area; a smoke-weighted centroid of the largest
            # island alone is visibly wrong for e.g. Lamu or Mombasa.
            weights = [polygon_area(poly) for poly in polys_km]
            total = sum(weights) or 1.0
            cx = cy = 0.0
            for poly, w in zip(polys_km, weights):
                px, py = polygon_centroid(poly)
                cx += px * w
                cy += py * w
            cx, cy = cx / total, cy / total
            lon, lat = projection.inverse(cx, cy)
            pts_ll = [pt for poly in polys_ll for ring in poly for pt in ring]
            lons = [x for x, _ in pts_ll]
            lats = [y for _, y in pts_ll]
            counties.append({
                "id": p.get("shapeISO") or f"KE-X{len(counties) + 1:02d}",
                "name": p["shapeName"],
                "slug": slugify(p["shapeName"]),
                "code": None,
                "area_km2": round(area, 2),
                "centroid": [round(lon, 6), round(lat, 6)],
                "bbox": [round(min(lons), 6), round(min(lats), 6),
                         round(max(lons), 6), round(max(lats), 6)],
                "population": None,
                "population_male": None,
                "population_female": None,
                "households": None,
                "pop_density_per_km2": None,
                "gcp_total_ksh_m": None,
                "gcp_sectors": None,
                "hazards": None,
                "elevation_m": None,
                "source_id": SOURCE_ID,
            })
        return {"counties": counties}


if __name__ == "__main__":
    source = KenyaCountiesSource()
    source.save(source.process())
