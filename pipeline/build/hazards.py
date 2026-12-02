"""Hazards builder: disaster events and per-county summaries -> hazards.json.

Events keep the source's event type and county name verbatim (normalised only
for the county join); blank dates and the constant-zero loss column become
``null`` rather than fake numbers. County summaries count events and deaths,
never loss dollars (no real figure is published).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone

from pipeline import __version__
from pipeline.core import mapspec
from pipeline.core.contracts import validate
from pipeline.core.paths import WEB_DATA
from pipeline.core.store import write_web

from ..sources import disasters

SOURCE_ID = disasters.SOURCE_ID
SOURCE_LABEL = "National Natural Disaster Inventory 1999–2013 (NDMA/KNBS via HDX)"


def _read_web(name: str) -> dict:
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


def build_hazards() -> dict:
    counties = _read_web("counties.json")["counties"]
    known_names = {c["name"].lower(): c["name"] for c in counties}
    known = {c["name"].lower(): c["id"] for c in counties}
    events = disasters.read_events(known_counties=known_names)
    projection, grid = mapspec.map_spec()

    records = []
    per_county: dict[str, dict] = defaultdict(lambda: {
        "events": 0, "deaths": 0, "injured": 0, "affected": 0, "by_type": {},
    })
    for e in events:
        cid = known.get((e["county"] or "").lower())
        x, y = None, None
        if e["lon"] is not None and e["lat"] is not None:
            x, y = projection(e["lon"], e["lat"])
        record = {
            "id": e["id"],
            "type": e["event"],
            "date": None,  # source column is blank on every row
            "county_id": cid,
            "county_name": e["county"],
            "deaths": e["deaths"],
            "injured": e["injured"],
            "affected": e["affected"],
            "losses_usd": None,  # source column is a constant 0 placeholder
            "lon": e["lon"], "lat": e["lat"],
            "x": round(x, 3) if x is not None else None,
            "y": round(y, 3) if y is not None else None,
            "hex_id": grid.cell_at(x, y) if x is not None and y is not None else -1,
            "source_id": SOURCE_ID,
        }
        records.append(record)
        if cid:
            agg = per_county[cid]
            agg["events"] += 1
            for key in ("deaths", "injured", "affected"):
                if e[key] is not None:
                    agg[key] += e[key]
            t = e["event"] or "UNKNOWN"
            agg["by_type"][t] = agg["by_type"].get(t, 0) + 1

    by_county = {}
    for c in counties:
        agg = per_county.get(c["id"])
        by_county[c["id"]] = {
            "events": agg["events"] if agg else 0,
            "deaths": agg["deaths"] if agg else 0,
            "injured": agg["injured"] if agg else 0,
            "affected": agg["affected"] if agg else 0,
            "by_type": dict(sorted(agg["by_type"].items())) if agg else {},
            "losses_usd": None,  # never claim a published zero
            "source_id": SOURCE_ID,
        }

    data = {
        "meta": {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "generator": __version__, "sources": [SOURCE_ID],
                 "source_label": SOURCE_LABEL,
                 "notes": "date_ is blank in every published row; losses__usd_ is a constant 0 placeholder. Both are null."},
        "events": records,
        "by_county": by_county,
    }
    errs = validate("hazards", data)
    if errs:
        raise ValueError("hazards contract: " + "; ".join(errs))
    write_web("hazards.json", data)
    return data


if __name__ == "__main__":
    build_hazards()
