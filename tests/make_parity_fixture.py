"""Regenerate tests/fixtures/geo_hex_parity.json from the Python implementation.

Run this ONLY when the Python projection or hex grid intentionally changes.
The checked-in fixture is what makes the JS parity test meaningful: if somebody
edits web/js/geo.js or web/js/hex.js alone, `node tests/js/parity.mjs` fails.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.core import config, mapspec  # noqa: E402

FIXTURE = Path(__file__).with_name("fixtures") / "geo_hex_parity.json"


def main() -> None:
    projection, grid = mapspec.map_spec()
    spec = mapspec.spec_dict()

    points = list(config.LANDMARKS.values())
    # A deterministic lattice across the country's bounding box catches edge
    # cases the landmarks alone would miss.
    bounds = spec["bounds"]
    for i in range(4):
        for j in range(4):
            lon = bounds["min_lon"] + (bounds["max_lon"] - bounds["min_lon"]) * (i + 0.5) / 4
            lat = bounds["min_lat"] + (bounds["max_lat"] - bounds["min_lat"]) * (j + 0.5) / 4
            points.append((lon, lat))

    cases = []
    for lon, lat in points:
        x, y = projection(lon, lat)
        index = grid.cell_at(x, y)
        case = {"lon": lon, "lat": lat, "x": x, "y": y, "index": index}
        if index >= 0:
            col, row = grid.col_row(index)
            cx, cy = grid.center(col, row)
            case["center"] = [cx, cy]
            case["col"] = col
            case["row"] = row
        cases.append(case)

    fixture = {**spec, "cases": cases}
    FIXTURE.write_text(json.dumps(fixture, indent=2, sort_keys=True) + "\n")
    print(f"wrote {FIXTURE} ({len(cases)} cases)")


if __name__ == "__main__":
    main()
