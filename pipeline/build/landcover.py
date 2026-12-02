"""Land cover builder: per-hex WorldCover class fractions -> lens + hex field.

The map needs to answer "what is this hex mostly?" without shipping a raster to
the browser. So each hex gets a compact ``landcover`` object: class fractions
summing to 1 over the cells that actually fall inside the hex, plus the
dominant class. Two derived lenses come out of it — ``landcover`` (dominant
class id, for the categorical fill) and ``cropland_pct`` (share of the hex that
is cropland, for a continuous fill).

Missing coverage stays missing: a hex with no WorldCover cells gets
``landcover: null``, never an empty object pretending to be "0% of everything".
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone

from pipeline import __version__
from pipeline.core.contracts import validate
from pipeline.core.paths import WEB_DATA
from pipeline.core.store import write_web

from ..sources import worldcover

SOURCE_ID = "worldcover_2021"
SOURCE_LABEL = "ESA WorldCover 2021 v200 (10 m, read from COG overviews)"
GROUP = "terrain"

# Sampling lattice per hex: 6x6 = 36 cells across the hex's 10 km width.
LATTICE = 6
SPAN_KM = 9.0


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


def hex_fractions(raster: worldcover.Raster, lon: float, lat: float,
                  span_km: float = SPAN_KM, n: int = LATTICE) -> dict[str, float] | None:
    """Class symbol -> share of the sampled cells, or None when nothing is covered."""
    if not raster.available or n < 1:
        return None
    kx = 111.32 * math.cos(math.radians(lat))
    half = span_km / 2.0
    step = (n - 1) / 2.0
    counts: dict[str, int] = {}
    total = 0
    for i in range(n):
        dlat = ((i - step) / step * half) / 111.32 if step else 0.0
        for j in range(n):
            dlon = ((j - step) / step * half) / kx if step else 0.0
            sym = raster.cell_at(lon + dlon, lat + dlat)
            if sym == worldcover.NODATA:
                continue
            counts[sym] = counts.get(sym, 0) + 1
            total += 1
    if not total:
        return None
    return {sym: round(c / total, 4) for sym, c in sorted(counts.items())}


def _county_share(hexes: list[dict], values: dict[str, float | None]) -> dict[str, float | None]:
    acc: dict[str, list[tuple[float, float]]] = {}
    for h in hexes:
        cid, v = h.get("county_id"), values.get(str(h["id"]))
        if cid is None or v is None:
            continue
        w = h.get("county_share")
        w = float(w) if isinstance(w, (int, float)) and w > 0 else 1.0
        acc.setdefault(cid, []).append((v, w))
    out: dict[str, float | None] = {}
    for cid, pairs in acc.items():
        tw = sum(w for _, w in pairs)
        out[cid] = round(sum(v * w for v, w in pairs) / tw, 2) if tw else None
    return out


def build_landcover() -> dict:
    raster = worldcover.load()
    if not raster.available:
        raise SystemExit(
            "no coarse WorldCover raster at data/interim/worldcover_coarse.txt — "
            "run: python3 tools/prep_worldcover.py"
        )
    hexdoc = _read_web("hexes.json")
    hexes = hexdoc["hexes"]

    hex_classes: dict[str, dict[str, float] | None] = {}
    dominant: dict[str, float | None] = {}
    cropland: dict[str, float | None] = {}
    no_coverage = 0

    for h in hexes:
        hid = str(h["id"])
        lon, lat = h.get("lon"), h.get("lat")
        frac = hex_fractions(raster, lon, lat) if lon is not None and lat is not None else None
        if not frac:
            hex_classes[hid] = None
            dominant[hid] = None
            cropland[hid] = None
            no_coverage += 1
            continue
        # Store as {code: share} so the browser can look up the legend by number.
        by_code = {str(worldcover.CLASSES[sym][0]): share
                   for sym, share in frac.items() if sym in worldcover.CLASSES}
        top = max(by_code.items(), key=lambda kv: kv[1])[0] if by_code else None
        hex_classes[hid] = by_code or None
        dominant[hid] = int(top) if top is not None else None
        cropland[hid] = round(100.0 * by_code.get("40", 0.0), 1) if by_code else None

    for h in hexdoc["hexes"]:
        hid = str(h["id"])
        h["landcover"] = hex_classes.get(hid)
    errs = validate("hexes", hexdoc)
    if errs:
        raise ValueError("hexes contract: " + "; ".join(errs))
    write_web("hexes.json", hexdoc)

    legend = [{"code": code, "symbol": sym, "label": label}
              for sym, (code, label) in sorted(worldcover.CLASSES.items(), key=lambda kv: kv[1][0])]
    desc_dom = ("Dominant ESA WorldCover 2021 class in each hex, as a class code (see the "
                "`landcover_legend`). Hexes with no WorldCover coverage — open ocean, or "
                "outside the 2021 mosaic — are null, never a default class.")
    desc_crop = ("Share of each hex classified as cropland (WorldCover class 40), in percent. "
                 "Hexes without coverage are null, not 0% — 'not observed' is not 'no crops'.")
    lenses = [
        _lens("landcover", "Land cover", "class", "int", desc_dom, dominant,
              _county_share(hexes, dominant), categorical=True, legend=legend),
        _lens("cropland_pct", "Cropland share", "percent", "float", desc_crop, cropland,
              _county_share(hexes, cropland)),
    ]
    doc = {"meta": _meta([SOURCE_ID]), "lenses": lenses}
    merged = _merge_lenses(doc)
    errs = validate("lenses", merged)
    if errs:
        raise ValueError("lenses contract: " + "; ".join(errs))
    write_web("lenses.json", merged)

    counts = raster.counts()
    total_cells = sum(counts.values()) or 1
    return {
        "hexes": len(hexes),
        "with_coverage": len(hexes) - no_coverage,
        "no_coverage": no_coverage,
        "raster_cell_deg": raster.cell_deg,
        "raster_cells": total_cells,
        "nodata_share": round(100.0 * counts.get(worldcover.NODATA, 0) / total_cells, 1),
        "cropland_range": _domain(cropland),
    }


def _merge_lenses(doc: dict) -> dict:
    existing = _read_web("lenses.json")
    by_id = {lens["id"]: lens for lens in existing.get("lenses", [])}
    for lens in doc["lenses"]:
        by_id[lens["id"]] = lens
    existing["lenses"] = list(by_id.values())
    existing.setdefault("meta", {})
    existing["meta"]["sources"] = sorted(set(existing["meta"].get("sources") or []) | {SOURCE_ID})
    existing["meta"]["generated"] = doc["meta"]["generated"]
    existing["meta"]["generator"] = doc["meta"]["generator"]
    return existing
