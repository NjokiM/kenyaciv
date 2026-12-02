"""Small, dependency-free geometry helpers.

Everything on the map lives in "map km": an Albers equal-area projection of
Kenya, shifted so the top-left of the map is (0, 0) and y points *down* (like
screen coordinates). Both the hex grid and the browser use this space.

The standard parallels (-4 and +6) bracket Kenya's footprint (-4.70..+5.43).
They cannot be symmetric about the equator: Albers' n is the mean of the sines
of the two parallels, so a symmetric pair makes n = 0 and rho = inf.
web/js/geo.js mirrors this module exactly — keep the two in sync.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from typing import IO, Iterable, Iterator

from .config import ALBERS

R_EARTH_KM = 6371.0088


class Albers:
    """Albers equal-area conic with Kenya parameters."""

    def __init__(self, lat1=ALBERS["lat1"], lat2=ALBERS["lat2"], lat0=ALBERS["lat0"], lon0=ALBERS["lon0"]):
        p1, p2, p0 = map(math.radians, (lat1, lat2, lat0))
        self.lat1, self.lat2, self.lat0, self.lon0_deg = lat1, lat2, lat0, lon0
        self.lon0 = math.radians(lon0)
        self.n = (math.sin(p1) + math.sin(p2)) / 2
        if abs(self.n) < 1e-9:
            raise ValueError("Albers standard parallels must not straddle the equator symmetrically")
        self.c = math.cos(p1) ** 2 + 2 * self.n * math.sin(p1)
        disc = self.c - 2 * self.n * math.sin(p0)
        if disc <= 0:
            raise ValueError("Albers parameters give an invalid rho0")
        self.rho0 = R_EARTH_KM * math.sqrt(disc) / self.n

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        rho = R_EARTH_KM * math.sqrt(self.c - 2 * self.n * math.sin(math.radians(lat))) / self.n
        theta = self.n * (math.radians(lon) - self.lon0)
        return rho * math.sin(theta), self.rho0 - rho * math.cos(theta)

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """Albers km → (lon, lat)."""
        dy = self.rho0 - y
        rho = math.hypot(x, dy)
        theta = math.atan2(x, dy)
        s = (self.c - (rho * self.n / R_EARTH_KM) ** 2) / (2 * self.n)
        return math.degrees(self.lon0 + theta / self.n), math.degrees(math.asin(max(-1.0, min(1.0, s))))

    def to_dict(self) -> dict:
        return {"lat1": self.lat1, "lat2": self.lat2, "lat0": self.lat0, "lon0": self.lon0_deg}


@dataclass
class MapProjection:
    """lon/lat → map km (origin top-left, y down)."""

    min_x: float
    max_y: float
    margin: float = 0.0
    albers: Albers | None = None

    def __post_init__(self):
        if self.albers is None:
            self.albers = Albers()

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self.albers(lon, lat)
        return x - self.min_x + self.margin, self.max_y - y + self.margin

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """map km → (lon, lat)."""
        return self.albers.inverse(x + self.min_x - self.margin, self.max_y + self.margin - y)

    @classmethod
    def fit(cls, points: Iterable[tuple[float, float]], margin: float = 0.0) -> "MapProjection":
        """Fit to an iterable of (lon, lat) points."""
        a = Albers()
        xs, ys = [], []
        for lon, lat in points:
            x, y = a(lon, lat)
            xs.append(x)
            ys.append(y)
        if not xs:
            raise ValueError("cannot fit a projection to no points")
        return cls(min(xs), max(ys), margin, a)

    def to_dict(self) -> dict:
        return {
            "min_x": self.min_x,
            "max_y": self.max_y,
            "margin": self.margin,
            "albers": self.albers.to_dict(),
        }


def ring_contains(ring: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class Shape:
    """A (multi)polygon as a bag of rings; even-odd rule handles holes."""

    def __init__(self, rings: Iterable[list[tuple[float, float]]]):
        self.rings = [r for r in rings if len(r) >= 3]
        xs = [p[0] for r in self.rings for p in r] or [0]
        ys = [p[1] for r in self.rings for p in r] or [0]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        inside = False
        for r in self.rings:
            if ring_contains(r, x, y):
                inside = not inside
        return inside


class ShapeIndex:
    """Bucket shapes by coarse grid square so point lookups only test a few shapes."""

    def __init__(self, shapes: list[Shape], cell_km: float = 100.0):
        self.shapes = shapes
        self.cell = cell_km
        self.buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, s in enumerate(shapes):
            x0, y0, x1, y1 = s.bbox
            for gx in range(int(x0 // cell_km), int(x1 // cell_km) + 1):
                for gy in range(int(y0 // cell_km), int(y1 // cell_km) + 1):
                    self.buckets[(gx, gy)].append(k)

    def locate(self, x: float, y: float) -> int:
        for k in self.buckets.get((int(x // self.cell), int(y // self.cell)), ()):
            if self.shapes[k].contains(x, y):
                return k
        return -1


# --- file formats -----------------------------------------------------------

KML_NS = "{http://www.opengis.net/kml/2.2}"


def read_kml_placemarks(fileobj: IO[bytes]) -> Iterator[tuple[dict, list[list[tuple[float, float]]]]]:
    """Yield (properties, rings) for each Placemark in a KML file."""
    for _, el in ET.iterparse(fileobj):
        if el.tag != KML_NS + "Placemark":
            continue
        props = {sd.get("name"): (sd.text or "") for sd in el.iter(KML_NS + "SimpleData")}
        rings = []
        for coords in el.iter(KML_NS + "coordinates"):
            pts = []
            for tok in (coords.text or "").split():
                lon, lat = tok.split(",")[:2]
                pts.append((round(float(lon), 5), round(float(lat), 5)))
            rings.append(pts)
        yield props, rings
        el.clear()


def geojson_rings(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in ring] for poly in polys for ring in poly]


def geojson_lines(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    lines = [c] if t == "LineString" else c if t == "MultiLineString" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in line] for line in lines]


def load_geojson(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def bbox_intersects(points: Iterable[tuple[float, float]], bbox: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = bbox
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points)
