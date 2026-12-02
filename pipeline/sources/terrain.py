"""SRTM terrain source: decode cached skadi .hgt.gz tiles, stdlib only.

A skadi tile is 3601x3601 int16 big-endian metres; row 0 is the tile's TOP
latitude, column 0 its LEFT longitude. Ocean posts are -32768 (no-data) and
must surface as ``null`` — null never means 0.

Tiles are held as ``array("h")`` (25.9 MB each) rather than a Python list of
ints (~500 MB each), and :class:`TileCache` keeps only a few decoded at a
time, so sampling the whole 4 212-hex grid stays memory-flat.
"""

from __future__ import annotations

import gzip
import math
import sys
from array import array
from pathlib import Path

from pipeline.core.paths import RAW

N = 3601
NODATA = -32768
BYTES = 2 * N * N
METRES_PER_ARCSEC = 30.9  # ~1 arcsec of latitude at the equator

# SRTM is a *land* elevation model; its voids over water are NODATA. The skadi
# distribution, however, fills some all-ocean tiles with bathymetry instead
# (tile S04E041 decodes to a smooth -3177..-911 m surface, 0.5 m between
# adjacent posts — real ocean depth, not corruption). A depth is not an
# elevation, so anything below this floor is reported as no-data. Kenya has no
# below-sea-level land, so the map loses nothing real, and a coastal post that
# noise pushes a few metres under zero is dropped rather than shown as a
# negative mountain.
MIN_LAND_M = 0

Grid = array


def tiles_dir() -> Path:
    return RAW / "srtm_1arcsec"


def tile_name(lon: float, lat: float) -> str | None:
    """Skadi tile name containing (lon, lat), e.g. N00E037."""
    lat_i = int(lat // 1)
    lon_i = int(lon // 1)
    if not (-90 <= lat_i < 90 and -180 <= lon_i < 180):
        return None
    lat_part = ("N%02d" if lat_i >= 0 else "S%02d") % abs(lat_i)
    lon_part = ("E%03d" if lon_i >= 0 else "W%03d") % abs(lon_i)
    return f"{lat_part}{lon_part}"


def decode(raw: bytes) -> Grid:
    """Unpack a tile payload (big-endian int16) into a native-endian array."""
    grid = array("h")
    grid.frombytes(raw)
    if sys.byteorder == "little":
        grid.byteswap()
    return grid


def load_tile(name: str) -> Grid | None:
    """Decode one tile, or None if absent / truncated / unreadable."""
    p = tiles_dir() / f"{name}.hgt.gz"
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rb") as f:
            raw = f.read()
    except (OSError, EOFError):
        return None
    if len(raw) != BYTES:
        return None
    return decode(raw)


class TileCache:
    """Small LRU of decoded tiles — enough for one hex plus its edge overlap."""

    def __init__(self, maxsize: int = 4) -> None:
        self.maxsize = maxsize
        self._grids: dict[str, Grid | None] = {}
        self._order: list[str] = []
        self.misses = 0

    def get(self, name: str | None) -> Grid | None:
        if name is None:
            return None
        if name in self._grids:
            self._order.remove(name)
            self._order.append(name)
            return self._grids[name]
        grid = load_tile(name)
        if grid is None:
            self.misses += 1
        self._grids[name] = grid
        self._order.append(name)
        while len(self._order) > self.maxsize:
            self._grids.pop(self._order.pop(0), None)
        return grid

    def clear(self) -> None:
        self._grids.clear()
        self._order.clear()


def _post(grid: Grid, col: int, row: int) -> int | None:
    if 0 <= col < N and 0 <= row < N:
        v = grid[row * N + col]
        if v == NODATA or v < MIN_LAND_M:
            return None
        return int(v)
    return None


def sample(grid: Grid, u: float, v: float) -> float | None:
    """Bilinear sample at grid coords u=col, v=row (0-based from tile top-left)."""
    x0, y0 = int(u), int(v)
    fx, fy = u - x0, v - y0
    tl, tr = _post(grid, x0, y0), _post(grid, x0 + 1, y0)
    bl, br = _post(grid, x0, y0 + 1), _post(grid, x0 + 1, y0 + 1)
    if None in (tl, tr, bl, br):
        return None
    top = tl * (1 - fx) + tr * fx
    bot = bl * (1 - fx) + br * fx
    return top * (1 - fy) + bot * fy


def lonlat_to_uv(lon: float, lat: float) -> tuple[float, float] | None:
    """Grid coords of (lon, lat) in the tile whose SW corner it names.

    Skadi tile N01E036 covers 0 <= lat < 1, 36 <= lon < 37. Row 0 is the
    tile's TOP edge (lat 1), row 3600 its bottom edge (lat 0). Sampling exactly
    on the SW corner resolves to the bottom row of this tile; the bilinear
    sampler clamps the +1 neighbour, so corner posts read exactly and edges
    between tiles differ from their neighbour by at most one post (~30 m).
    """
    if not (-180.0 <= lon < 180.0 and -90.0 <= lat < 90.0):
        return None
    lon_i = math.floor(lon)
    lat_i = math.floor(lat)
    col = (lon - lon_i) * (N - 1)
    row = (lat_i + 1 - lat) * (N - 1)  # row 0 = top of tile = higher latitude
    return col, row


def sample_lonlat(cache: TileCache, lon: float, lat: float) -> float | None:
    """Bilinear elevation at (lon, lat) in metres, or None for no-data/off-tile."""
    uv = lonlat_to_uv(lon, lat)
    if uv is None:
        return None
    grid = cache.get(tile_name(lon, lat))
    if grid is None:
        return None
    return sample(grid, *uv)


def km_per_deg_lon(lat_deg: float) -> float:
    return 111.32 * math.cos(math.radians(lat_deg))


def hex_samples(cache: TileCache, lon: float, lat: float, span_km: float,
                n: int = 5) -> list[tuple[float, float, float]]:
    """Sample an n x n lattice across a hex.

    ``span_km`` is the full width/height of the sampling square in kilometres,
    centred on the hex centre. Returns ``(dx_km, dy_km, elevation_m)`` triples;
    points that land on an SRTM no-data post are omitted rather than zeroed,
    so the caller can tell "no data at all" from "sea level".
    """
    if n < 2 or span_km <= 0:
        return []
    kx = km_per_deg_lon(lat)
    half = span_km / 2.0
    step = (n - 1) / 2.0
    out: list[tuple[float, float, float]] = []
    for i in range(n):
        dy = (i - step) / step * half
        dlat = dy / 111.32
        for j in range(n):
            dx = (j - step) / step * half
            z = sample_lonlat(cache, lon + dx / kx, lat + dlat)
            if z is not None:
                out.append((dx, dy, float(z)))
    return out


def plane_slope(samples: list[tuple[float, float, float]]) -> float | None:
    """Slope in degrees from a least-squares plane through the samples.

    Returns None when there are too few points to define a gradient — a hex
    that is mostly ocean has no slope, and that is not the same as flat.
    """
    if len(samples) < 4:
        return None
    n = float(len(samples))
    sx = sy = sz = sxx = syy = sxy = sxz = syz = 0.0
    for dx, dy, z in samples:
        sx += dx
        sy += dy
        sz += z
        sxx += dx * dx
        syy += dy * dy
        sxy += dx * dy
        sxz += dx * z
        syz += dy * z
    # Normal equations for z = a*dx + b*dy + c, centred to drop c.
    mx, my, mz = sx / n, sy / n, sz / n
    cxx = sxx - n * mx * mx
    cyy = syy - n * my * my
    cxy = sxy - n * mx * my
    cxz = sxz - n * mx * mz
    cyz = syz - n * my * mz
    det = cxx * cyy - cxy * cxy
    if abs(det) < 1e-9:
        return None
    a = (cxz * cyy - cyz * cxy) / det      # m per km, eastward
    b = (cyz * cxx - cxz * cxy) / det      # m per km, northward
    return math.degrees(math.atan(math.hypot(a, b) / 1000.0))


def tile_coverage() -> dict[str, int]:
    """Classify cached tiles: complete, broken, or bathymetry-only (no land)."""
    complete = broken = ocean = 0
    for p in sorted(tiles_dir().glob("*.hgt.gz")):
        try:
            with gzip.open(p, "rb") as f:
                raw = f.read()
        except (OSError, EOFError):
            broken += 1
            continue
        if len(raw) != BYTES:
            broken += 1
            continue
        complete += 1
        grid = decode(raw)
        if max(grid) < MIN_LAND_M:
            ocean += 1
    return {"complete": complete, "broken": broken, "bathymetry_only": ocean}
