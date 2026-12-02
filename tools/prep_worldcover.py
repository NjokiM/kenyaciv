#!/usr/bin/env python3
"""One-off ESA WorldCover prepass: 10 m plates -> a coarse class text raster.

Why this exists: each WorldCover plate is a ~900 MB cloud-optimised GeoTIFF
whose *full* resolution is 10 m — 36 000 x 36 000 pixels for a 3x3 degree
plate. We never need 10 m to colour a 10 km hex. The same file carries
downsampled overview IFDs, and COG layout means a single overview pixel can be
read with one HTTP range request. So this tool walks the IFD chain, picks the
overview closest to ~300 m, and pulls only the tiles covering Kenya.

That is ~150 kB per plate instead of 900 MB, and it needs nothing but the
stdlib (``urllib`` + ``zlib`` — the tiles are deflate-compressed).

Output is deliberately dumb and inspectable: a text raster, one character per
cell, with a header naming the bbox, the cell size and the class legend.
``pipeline/build/landcover.py`` reads it and derives per-hex class fractions.

Usage:
  python3 tools/prep_worldcover.py --help
  python3 tools/prep_worldcover.py                 # build the coarse raster
  python3 tools/prep_worldcover.py --target-width 2250   # finer (~150 m)
  python3 tools/prep_worldcover.py --probe 36.82,-1.29   # one point's class
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
PLATE = "ESA_WorldCover_10m_2021_v200_{name}_Map.tif"
OUT = ROOT / "data" / "interim" / "worldcover_coarse.txt"
PLATE_DEG = 3.0

# ESA WorldCover v200 class codes -> single-character raster symbol.
LEGEND = {
    10: ("T", "Tree cover"),
    20: ("S", "Shrubland"),
    30: ("G", "Grassland"),
    40: ("C", "Cropland"),
    50: ("B", "Built-up"),
    60: ("V", "Bare / sparse vegetation"),
    70: ("I", "Snow and ice"),
    80: ("W", "Permanent water bodies"),
    90: ("H", "Herbaceous wetland"),
    95: ("M", "Mangroves"),
    100: ("L", "Moss and lichen"),
}
SYMBOL = {code: sym for code, (sym, _) in LEGEND.items()}
CODE = {sym: code for code, (sym, _) in LEGEND.items()}
NODATA_SYMBOL = "."  # class 0 = "no data", which must never read as a class

_TYPES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
_DTYPE = {3: "H", 4: "I", 12: "d", 16: "Q"}


# --- tiny COG reader -------------------------------------------------------

def plate_name(lon: float, lat: float) -> str:
    """Plate containing (lon, lat); plates are 3x3 degrees, SW-anchored."""
    lon0 = int(lon // PLATE_DEG) * int(PLATE_DEG)
    lat0 = int(lat // PLATE_DEG) * int(PLATE_DEG)
    lon_part = ("E%03d" if lon0 >= 0 else "W%03d") % abs(lon0)
    lat_part = ("N%02d" if lat0 >= 0 else "S%02d") % abs(lat0)
    return f"{lat_part}{lon_part}"


class Plate:
    """Read-only COG accessor: IFD parsing plus ranged tile reads."""

    def __init__(self, name: str, target_width: int = 1125, timeout: int = 90) -> None:
        self.name = name
        self.url = BASE + PLATE.format(name=name)
        self.timeout = timeout
        self.bytes_read = 0
        self.head = self._rng(0, 65536)
        if self.head[:2] not in (b"II", b"MM"):
            raise RuntimeError(f"{name}: not a TIFF (no byte-order mark)")
        if self.head[:2] == b"II":
            self.bo = "<"
        else:
            self.bo = ">"
        magic, self.ifd0 = struct.unpack(self.bo + "HI", self.head[2:8])
        if magic != 42:
            raise RuntimeError(f"{name}: bad TIFF magic {magic}")
        self.origin, self.base_scale = self._geo()
        self.levels = self._levels()
        self.level = self._pick(target_width)

    def _rng(self, start: int, length: int) -> bytes:
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={start}-{start + length - 1}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as f:
            data = f.read()
        self.bytes_read += len(data)
        return data

    def _ifd(self, offset: int) -> tuple[dict, int]:
        n = struct.unpack(self.bo + "H", self.head[offset:offset + 2])[0]
        tags = {}
        for i in range(n):
            p = offset + 2 + i * 12
            tag, typ, cnt = struct.unpack(self.bo + "HHI", self.head[p:p + 8])
            size = _TYPES.get(typ, 1) * cnt
            raw = self.head[p + 8:p + 12]
            tags[tag] = (typ, cnt, raw[:size] if size <= 4 else None,
                         struct.unpack(self.bo + "I", raw)[0] if size > 4 else None, size)
        nxt = struct.unpack(self.bo + "I", self.head[offset + 2 + n * 12:offset + 2 + n * 12 + 4])[0]
        return tags, nxt

    def _values(self, tags: dict, tag: int):
        typ, cnt, inline, voff, size = tags[tag]
        fmt = self.bo + _DTYPE.get(typ, "I") * cnt
        if inline is not None:
            return struct.unpack(fmt, inline)
        chunk = self.head[voff:voff + size] if voff + size <= len(self.head) else self._rng(voff, size)
        return struct.unpack(fmt, chunk)

    def _geo(self) -> tuple[tuple[float, float], float]:
        tags, _ = self._ifd(self.ifd0)
        if 33922 in tags:
            tp = self._values(tags, 33922)
            origin = (float(tp[3]), float(tp[4]))
        else:
            raise RuntimeError(f"{self.name}: no ModelTiepoint; cannot georeference")
        scale = float(self._values(tags, 33550)[0]) if 33550 in tags else None
        return origin, scale

    def _levels(self) -> list[dict]:
        out, offset, seen = [], self.ifd0, set()
        while offset and offset not in seen:
            seen.add(offset)
            tags, nxt = self._ifd(offset)
            if 256 in tags and 257 in tags:
                out.append({
                    "offset": offset,
                    "width": self._values(tags, 256)[0],
                    "height": self._values(tags, 257)[0],
                    "tags": tags,
                })
            offset = nxt
        if not out:
            raise RuntimeError(f"{self.name}: no image IFDs")
        return out

    def _pick(self, target_width: int) -> dict:
        """Smallest overview whose width still covers target_width."""
        ordered = sorted(self.levels, key=lambda l: -l["width"])
        pick = ordered[-1]
        for level in ordered:
            pick = level
            if level["width"] <= target_width:
                break
        return pick

    @property
    def cell_deg(self) -> float:
        return PLATE_DEG / self.level["width"]

    def read_level(self) -> tuple[bytes, int, int]:
        """Decode the chosen overview into a row-major uint8 buffer (cached)."""
        cached = getattr(self, "_level_buf", None)
        if cached is not None:
            return cached
        tags = self.level["tags"]
        w, h = self.level["width"], self.level["height"]
        if 322 in tags:
            tw, th = self._values(tags, 322)[0], self._values(tags, 323)[0]
        else:  # single-strip image
            tw, th = w, h
        offsets = self._values(tags, 324) if 324 in tags else (tags[318][3],)
        counts = self._values(tags, 325) if 325 in tags else (tags[319][2],)
        across = (w + tw - 1) // tw
        buf = bytearray(w * h)
        for i, (off, cnt) in enumerate(zip(offsets, counts)):
            if not cnt:
                continue
            raw = zlib.decompress(self._rng(off, cnt))
            if len(raw) != tw * th:
                raise RuntimeError(f"{self.name}: tile {i} decoded to {len(raw)} bytes, want {tw * th}")
            tx, ty = (i % across) * tw, (i // across) * th
            for row in range(min(th, h - ty)):
                dst = (ty + row) * w + tx
                src = row * tw
                buf[dst:dst + min(tw, w - tx)] = raw[src:src + min(tw, w - tx)]
        self._level_buf = (bytes(buf), w, h)
        return self._level_buf

    def class_at(self, lon: float, lat: float) -> int:
        """Decode just enough tiles to read one point (used by --probe)."""
        buf, w, h = self.read_level()
        c = int((lon - self.origin[0]) / self.cell_deg)
        r = int((self.origin[1] - lat) / self.cell_deg)
        if not (0 <= c < w and 0 <= r < h):
            return 0
        return buf[r * w + c]


# --- mosaic + text raster --------------------------------------------------

def plates_for(bbox: tuple[float, float, float, float]) -> list[str]:
    """Every plate intersecting the bbox — corners alone would skip whole plates."""
    lon0, lat0, lon1, lat1 = bbox
    names = []
    lon = int(lon0 // PLATE_DEG) * int(PLATE_DEG)
    while lon <= lon1:
        lat = int(lat0 // PLATE_DEG) * int(PLATE_DEG)
        while lat <= lat1:
            lon_part = ("E%03d" if lon >= 0 else "W%03d") % abs(lon)
            lat_part = ("N%02d" if lat >= 0 else "S%02d") % abs(lat)
            names.append(f"{lat_part}{lon_part}")
            lat += int(PLATE_DEG)
        lon += int(PLATE_DEG)
    return names


def build(bbox: tuple[float, float, float, float], target_width: int,
          decimate: int, out: Path) -> int:
    lon0, lat0, lon1, lat1 = bbox
    plates: dict[str, Plate] = {}
    for name in plates_for(bbox):
        plates[name] = Plate(name, target_width=target_width)
        p = plates[name]
        print(f"  {name}: level {p.level['width']}x{p.level['height']} "
              f"({p.cell_deg * 111.32 * 1000:.0f} m), origin {p.origin}")

    cell = next(iter(plates.values())).cell_deg
    out_cell = cell * decimate
    width = int((lon1 - lon0) / out_cell) + 1
    height = int((lat1 - lat0) / out_cell) + 1
    print(f"mosaic: {width}x{height} cells of {out_cell:.5f} deg (~{out_cell * 111.32 * 1000:.0f} m)")

    rows: list[str] = []
    for r in range(height):
        lat = lat1 - r * out_cell
        line = []
        for c in range(width):
            lon = lon0 + c * out_cell
            plate = plates.get(plate_name(lon, lat))
            code = 0
            if plate is not None:
                try:
                    code = plate.class_at(lon, lat)
                except RuntimeError:
                    code = 0
            line.append(SYMBOL.get(code, NODATA_SYMBOL))
        rows.append("".join(line))
        if r % 50 == 0:
            print(f"  row {r}/{height}", flush=True)

    header = [
        "# ESA WorldCover 2021 v200, coarse class raster for the Kenya map bbox.",
        "# Produced by tools/prep_worldcover.py from the COG overview levels;",
        "# this is a downsampled product, not the 10 m original.",
        f"# bbox {lon0} {lat0} {lon1} {lat1}",
        f"# cell_deg {out_cell:.8f}  width {width}  height {height}  row0_lat {lat1:.6f}",
        "# legend " + " ".join(f"{sym}={code}:{desc.replace(' ', '_')}"
                               for code, (sym, desc) in sorted(LEGEND.items())),
        "# nodata . (class 0: outside WorldCover coverage / no observation)",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(header + rows) + "\n", encoding="utf-8")

    counts: dict[str, int] = {}
    for line in rows:
        for ch in line:
            counts[ch] = counts.get(ch, 0) + 1
    total = sum(counts.values())
    print(f"\nwrote {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.2f} MB, {total} cells)")
    for ch, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        label = "no data" if ch == NODATA_SYMBOL else LEGEND[CODE[ch]][1]
        print(f"  {ch}  {100 * n / total:5.1f}%  {label}")
    print(f"bytes fetched: {sum(p.bytes_read for p in plates.values()) / 1e6:.2f} MB "
          f"across {len(plates)} plates")
    return 0


def read_raster(path: Path) -> dict:
    """Parse the coarse text raster back into a small dict (shared with pipeline)."""
    meta: dict = {"rows": []}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            body = line[1:].strip()
            if body.startswith("bbox "):
                meta["bbox"] = [float(v) for v in body.split()[1:]]
            elif body.startswith("cell_deg "):
                parts = body.split()
                meta["cell_deg"] = float(parts[1])
                meta["width"] = int(parts[3])
                meta["height"] = int(parts[5])
                meta["row0_lat"] = float(parts[7])
            continue
        if line:
            meta["rows"].append(line)
    if len(meta["rows"]) != meta.get("height"):
        raise ValueError(f"{path}: {len(meta['rows'])} rows, header says {meta.get('height')}")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="prep_worldcover.py",
        description="Build a coarse WorldCover class raster for the Kenya map bbox.",
        epilog="Reads only the COG overview tiles over HTTP; no GDAL, no full-plate download.",
    )
    ap.add_argument("--bbox", default="33.9,-4.7,41.9,5.1", help="lon0,lat0,lon1,lat1")
    ap.add_argument("--target-width", type=int, default=1125,
                    help="overview width to aim for per plate (default 1125 = ~300 m)")
    ap.add_argument("--decimate", type=int, default=2,
                    help="integer decimation of the mosaic (default 2 -> ~600 m cells)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--probe", metavar="LON,LAT", help="print the class at one point and exit")
    args = ap.parse_args(argv)

    if args.probe:
        try:
            lon, lat = (float(v) for v in args.probe.split(","))
        except ValueError:
            ap.error("--probe wants LON,LAT")
        p = Plate(plate_name(lon, lat), target_width=args.target_width)
        code = p.class_at(lon, lat)
        label = LEGEND.get(code, ("?", "no data / outside coverage"))[1]
        print(f"{lon:.4f},{lat:.4f} -> {code} {label} ({p.name}, {p.cell_deg * 111320:.0f} m)")
        return 0

    try:
        bbox = tuple(float(v) for v in args.bbox.split(","))
        if len(bbox) != 4:
            raise ValueError
    except ValueError:
        ap.error("--bbox wants lon0,lat0,lon1,lat1")
    return build(bbox, args.target_width, max(1, args.decimate), args.out)  # type: ignore[arg-type]


if __name__ == "__main__":
    raise SystemExit(main())
