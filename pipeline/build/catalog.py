"""Lens catalog and source catalogue for the browser UI.

Two files come out of here:

``web/data/catalog.json``
    The lens picker payload. One entry per lens with the metadata the UI
    needs (title, group, unit, how to format a value, which colour ramp,
    the published legend for categorical lenses) plus a national roll-up so
    the header can quote headline figures. The *values* stay in
    ``lenses.json``; the catalog is metadata and ordering only, so it stays
    small enough to read before the map does.

``web/data/sources.json``
    The canonical source registry, verbatim. Every number on screen can be
    traced from here to a URL, a licence and a retrieval note.

The catalog is deliberately *derived*: it never invents a unit, a minimum or
a description. If a lens has no published legend, the legend is ``null`` and
the UI falls back to a continuous ramp.
"""

from __future__ import annotations

import json
from typing import Any

from ..core.contracts import validate
from ..core.paths import WEB_DATA
from ..core.registry import SOURCES
from ..core.store import atomic_write_text

# Lens groups, in the order the picker shows them. Titles are display strings;
# the ids must match the ``group`` field on each lens.
GROUPS = [
    ("people", "People"),
    ("economy", "Economy"),
    ("terrain", "Land & terrain"),
    ("nature", "Nature & hazards"),
    ("infrastructure", "Infrastructure"),
]

# How a lens is coloured.
#   sequential – low to high, single hue ramp (most lenses)
#   diverging  – meaningful zero (losses, net balance)
#   categorical – the lens carries its own legend (land cover)
RAMPS = {
    "population": "sequential",
    "households": "sequential",
    "gcp_total": "sequential",
    "districts": "sequential",
    "elevation": "sequential",
    "slope": "sequential",
    "cropland_pct": "sequential",
    "landcover": "categorical",
}


def _read(name: str) -> Any:
    path = WEB_DATA / name
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _meta(sources: list[str]) -> dict:
    return {
        "generated": _now(),
        "generator": "0.1.0",
        "sources": sorted(set(sources)),
    }


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def build_catalog() -> dict:
    """Write web/data/catalog.json and web/data/sources.json."""
    lenses_doc = _read("lenses.json")
    if lenses_doc is None:
        raise FileNotFoundError("lenses.json is missing – run `python3 -m pipeline build-lenses` first")

    group_titles = dict(GROUPS)
    entries: list[dict] = []
    for lens in lenses_doc.get("lenses", []):
        entry = {
            "id": lens["id"],
            "title": lens["title"],
            "group": lens.get("group", "other"),
            "group_title": group_titles.get(lens.get("group", "other"), lens.get("group", "Other")),
            "unit": lens.get("unit", ""),
            "format": lens.get("format", "float"),
            "description": lens.get("description", ""),
            "source_id": lens.get("source_id"),
            "source_label": lens.get("source_label", ""),
            "min": _number(lens.get("min")),
            "max": _number(lens.get("max")),
            "national": _number(lens.get("national")),
            "ramp": RAMPS.get(lens["id"], "sequential"),
            # A categorical lens publishes its own legend; continuous ones do not.
            "legend": lens.get("legend"),
            "order": len(entries),
        }
        entries.append(entry)

    entries.sort(key=lambda e: (e["group"], e["order"]))
    for i, entry in enumerate(entries):
        entry["order"] = i

    nation = _nation(lenses_doc)
    doc = {
        "meta": _meta(lenses_doc.get("meta", {}).get("sources", [])),
        "groups": [{"id": gid, "title": title} for gid, title in GROUPS],
        "lenses": entries,
        "nation": nation,
    }
    errs = validate("catalog", doc)
    if errs:
        raise ValueError("catalog contract: " + "; ".join(errs))
    text = json.dumps(doc, separators=(",", ":"), allow_nan=False, sort_keys=True)
    atomic_write_text(WEB_DATA / "catalog.json", text)
    print(f"    → web/data/catalog.json ({len(text) / 1e3:.0f} kB)")

    sources = _sources_doc()
    errs = validate("sources", sources)
    if errs:
        raise ValueError("sources contract: " + "; ".join(errs))
    text = json.dumps(sources, separators=(",", ":"), allow_nan=False, sort_keys=True)
    atomic_write_text(WEB_DATA / "sources.json", text)
    print(f"    → web/data/sources.json ({len(text) / 1e3:.0f} kB)")
    return doc


def _sources_doc() -> dict:
    return {
        "meta": _meta(list(SOURCES)),
        "sources": [SOURCES[key].to_dict() for key in sorted(SOURCES)],
    }


def _nation(lenses_doc: dict) -> dict:
    """Headline figures, each traceable to a lens or a dataset."""
    nation: dict[str, Any] = {}
    for lens in lenses_doc.get("lenses", []):
        if lens.get("national") is not None:
            nation[lens["id"]] = _number(lens.get("national"))

    hexes = _read("hexes.json")
    if hexes:
        nation["hexes"] = len(hexes.get("hexes", []))
    counties = _read("counties.json")
    if counties:
        nation["counties"] = len(counties.get("counties", []))
    cities = _read("cities.json")
    if cities:
        nation["cities"] = len(cities.get("cities", []))
    infra = _read("infrastructure.json")
    if infra:
        roads = infra.get("roads", [])
        nation["roads"] = len(roads)
        nation["road_km"] = round(sum(r.get("length_km") or 0.0 for r in roads), 1)
        nation["airports"] = len(infra.get("airports", []))
        nation["parks"] = len(infra.get("parks", []))
    hazards = _read("hazards.json")
    if hazards:
        nation["disaster_events"] = len(hazards.get("events", []))
    return nation


if __name__ == "__main__":
    build_catalog()
