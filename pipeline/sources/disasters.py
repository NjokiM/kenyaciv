"""National Natural Disaster Inventory (1999–2013) CSV reader.

The HDX copy has 1,371 rows (the registry/dataset blurb says 1,372 — an
off-by-one in the source metadata; we parse what is actually published).
Two columns are *not* usable despite their names:

* ``date_`` is empty on every row — the original date was dropped when the
  Kenya Open Data portal retired. Event year is therefore ``null``.
* ``losses__usd_`` is ``0`` on every row, a placeholder rather than a
  measured loss. Emitting ``0`` would claim a real zero loss; we emit
  ``None`` instead.

``deaths_``, ``injured_`` and ``affected_`` are populated on a minority of
rows; blanks stay null. Coordinates in ``x``/``y`` are actually lon/lat.
County names are normalised to the geoBoundaries spellings used elsewhere.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pipeline.core.paths import RAW

SOURCE_ID = "ndii_disasters"
REL_PATH = "national_natural_disaster_inventory.csv"

# Source spellings that differ from the geoBoundaries ADM1 names.
COUNTY_ALIASES = {
    "elegeyo-marakwet": "Elgeyo-Marakwet",
    "tharaka - nithi": "Tharaka",
}

# Event labels are upper-case in the source; keep the published spelling but
# collapse obvious whitespace/case noise.
def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = value.strip().replace(",", "")
    if not text or text.upper() in {"NA", "N/A", "NULL", "NONE", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalise_county(value: str | None, known: dict[str, str] | None = None) -> str | None:
    if not value:
        return None
    text = " ".join(value.strip().split())
    if known is not None:
        key = text.lower()
        if key in known:
            return known[key]
    return COUNTY_ALIASES.get(text.lower(), text)


def read_events(*, known_counties: dict[str, str] | None = None) -> list[dict]:
    """Parse the CSV. ``known_counties`` maps lower-case county name → canonical
    display name (NOT an id — the county→id join happens in the builder)."""
    path: Path = RAW / SOURCE_ID / REL_PATH
    if not path.exists():
        return []
    events: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            # Column semantics verified against known places: x holds LATITUDE
            # (Kenya spans -4.7..5.4) and y holds LONGITUDE (33.9..41.9).
            # Wajir West, objectid 1001: x=2.007, y=40.536.
            lon = parse_float(row.get("y"))
            lat = parse_float(row.get("x"))
            deaths = parse_float(row.get("deaths_"))
            injured = parse_float(row.get("injured_"))
            affected = parse_float(row.get("affected_"))
            events.append({
                "id": f"ndii-{row.get('objectid', '').strip()}",
                "event": (row.get("event_") or "").strip() or None,
                "county": normalise_county(row.get("county_"), known_counties),
                "place": (row.get("place") or "").strip() or None,
                "year": None,  # date_ is empty in every published row
                "deaths": None if deaths is None else int(deaths),
                "injured": None if injured is None else int(injured),
                "affected": None if affected is None else int(affected),
                "losses_usd": None,  # source column is a constant 0 placeholder
                "lon": lon,
                "lat": lat,
                "source": SOURCE_ID,
            })
    return events


def load_known_counties() -> dict[str, str]:
    """Lower-case county name → canonical name, from the generated counties.json."""
    try:
        data = json.loads((Path(__file__).parents[2] / "web" / "data" / "counties.json").read_text())
    except (OSError, ValueError):
        return {}
    return {
        " ".join(str(c.get("name", "")).lower().split()): c["name"]
        for c in data.get("counties", [])
        if c.get("name")
    }
