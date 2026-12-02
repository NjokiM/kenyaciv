"""Reader for the compact OSM extract written by tools/prep_osm.py.

The prepass (pyosmium, one-time) does the heavy PBF parsing; this module is
stdlib-only and reads data/raw/osm_geofabrik/osm_extract.json. Coordinates in
the extract are [lon, lat] degrees — the builders project them into map km.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pipeline.core.paths import RAW

SOURCE_ID = "osm_geofabrik"
EXTRACT = RAW / SOURCE_ID / "osm_extract.json"


@lru_cache(maxsize=1)
def load() -> dict | None:
    """The full extract, or None when the prepass has not run yet."""
    if not EXTRACT.exists():
        return None
    return json.loads(EXTRACT.read_text(encoding="utf-8"))


def roads() -> list[dict]:
    return (load() or {}).get("roads", [])


def airports() -> list[dict]:
    return (load() or {}).get("airports", [])


def parks() -> list[dict]:
    return (load() or {}).get("parks", [])


def places() -> list[dict]:
    return (load() or {}).get("places", [])
