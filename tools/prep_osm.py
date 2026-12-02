#!/usr/bin/env python3
"""One-time OSM prepass: Geofabrik Kenya PBF -> compact JSON for the pipeline.

Runs on pyosmium (pip install osmium, in .venv/). The runtime pipeline never
imports osmium — it reads the compact JSON this writes under
data/raw/osm_geofabrik/ with plain stdlib json.

Two passes over the PBF:

1. **Relation scan** (tags only, no location index — fast). Collects the
   protected-area and aerodrome *relations*. This matters: Kenya's iconic parks
   (Tsavo East/West, Maasai Mara, Amboseli, Aberdare, Mount Kenya, Nairobi NP)
   and Jomo Kenyatta International Airport are all multipolygon relations, not
   ways, so a ways-only pass silently loses them.
2. **Geometry pass** (with locations). Emits roads, rail, aerodrome and park
   ways, and assembles the member ways of each relation found in pass 1 into
   closed rings (stitched by node id, which members share exactly).

Extracted, Kenya-relevant only:

* roads    — highway in {motorway, trunk, primary, secondary} + railway lines
* airports — aeroway=aerodrome nodes/ways/relations with a name
* parks    — boundary=protected_area / leisure=nature_reserve, as polygons
* places   — named cities/towns: place=city|town with population when tagged

Output: data/raw/osm_geofabrik/osm_extract.json. Coordinates are [lon, lat]
degrees; the runtime projects them into map km.
Usage: .venv/bin/python tools/prep_osm.py [--pbf PATH]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import osmium

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PBF = ROOT / "data" / "raw" / "osm_geofabrik" / "kenya-latest.osm.pbf"
OUT = ROOT / "data" / "raw" / "osm_geofabrik" / "osm_extract.json"

ROAD_KINDS = {"motorway": "motorway", "trunk": "trunk", "primary": "primary",
              "secondary": "secondary"}
RAIL_VALUES = {"rail", "light_rail"}
MAX_WAY_NODES = 2000  # guard against degenerate mega-ways


def _is_park(tags) -> bool:
    return (("boundary" in tags and tags["boundary"] == "protected_area")
            or ("leisure" in tags and tags["leisure"] == "nature_reserve"))


class RelationScan(osmium.SimpleHandler):
    """Pass 1: which relations do we want, and which ways make them up."""

    def __init__(self):
        super().__init__()
        self.airports: dict[int, dict] = {}
        self.parks: dict[int, dict] = {}
        self.members: dict[int, list[int]] = {}  # rel id -> member way ids
        self.counts = Counter()

    def relation(self, r):
        t = r.tags
        kind = None
        if t.get("aeroway") == "aerodrome" and "name" in t:
            self.airports[r.id] = {"name": t.get("name"), "iata": t.get("iata") or None}
            kind = "airport"
        elif _is_park(t) and "name" in t:
            self.parks[r.id] = {
                "name": t.get("name"),
                "designation": t.get("protect_class") or t.get("leisure") or "protected_area",
            }
            kind = "park"
        if kind is None:
            return
        ways = [m.ref for m in r.members if m.type == "w"]
        self.members[r.id] = ways
        self.counts[f"{kind}_relations"] += 1


class KenyaHandler(osmium.SimpleHandler):
    """Pass 2: emit features; assemble relation geometry from member ways."""

    def __init__(self, scan: RelationScan):
        super().__init__()
        self.roads: list[dict] = []
        self.airports: list[dict] = []
        self.parks: list[dict] = []
        self.places: list[dict] = []
        self.counts = Counter()
        # way id -> relation id, for geometry assembly
        self.rel_of_way: dict[int, int] = {}
        for rid, ways in scan.members.items():
            for wid in ways:
                self.rel_of_way[wid] = rid
        self.scan = scan
        # rel id -> list of (node refs, coords)
        self.segments: dict[int, list[tuple[list[int], list[list[float]]]]] = {
            rid: [] for rid in scan.members}

    # -- nodes -------------------------------------------------------
    def node(self, n):
        t = n.tags
        if t.get("aeroway") == "aerodrome" and "name" in t:
            self.airports.append({
                "id": f"osm-node-{n.id}",
                "name": t.get("name"),
                "iata": t.get("iata") or None,
                "kind": "aerodrome",
                "lon": round(n.location.lon, 6),
                "lat": round(n.location.lat, 6),
            })
            self.counts["airports"] += 1
        elif t.get("place") in ("city", "town"):
            pop = t.get("population")
            try:
                pop = int(pop) if pop else None
            except ValueError:
                pop = None
            self.places.append({
                "id": f"osm-node-{n.id}",
                "name": t.get("name"),
                "kind": t["place"],
                "population": pop,
                "lon": round(n.location.lon, 6),
                "lat": round(n.location.lat, 6),
            })
            self.counts["places"] += 1

    # -- ways --------------------------------------------------------
    def way(self, w):
        t = w.tags
        if w.id in self.rel_of_way:
            self._collect_segment(w)
            return
        if "highway" in t and t["highway"] in ROAD_KINDS:
            pts = self._points(w)
            if pts:
                self.roads.append({
                    "id": f"osm-way-{w.id}",
                    "name": t.get("name") or None,
                    "kind": ROAD_KINDS[t["highway"]],
                    "points": pts,
                })
                self.counts["roads"] += 1
        elif "railway" in t and t["railway"] in RAIL_VALUES:
            pts = self._points(w)
            if pts:
                self.roads.append({
                    "id": f"osm-way-{w.id}",
                    "name": t.get("name") or None,
                    "kind": "rail",
                    "points": pts,
                })
                self.counts["rail"] += 1
        elif t.get("aeroway") == "aerodrome" and "name" in t:
            pts = self._points(w)
            if pts:
                lon = sum(p[0] for p in pts) / len(pts)
                lat = sum(p[1] for p in pts) / len(pts)
                self.airports.append({
                    "id": f"osm-way-{w.id}",
                    "name": t.get("name"),
                    "iata": t.get("iata") or None,
                    "kind": "aerodrome",
                    "lon": round(lon, 6), "lat": round(lat, 6),
                })
                self.counts["airports"] += 1
        elif _is_park(t) and "name" in t:
            pts = self._points(w)
            if len(pts) >= 3:
                self.parks.append({
                    "id": f"osm-way-{w.id}",
                    "name": t.get("name"),
                    "designation": t.get("protect_class") or t.get("leisure") or "protected_area",
                    "rings": [pts],
                })
                self.counts["parks"] += 1

    # -- helpers -----------------------------------------------------
    def _collect_segment(self, w):
        """Store a relation member way as (node refs, coords) for later stitching."""
        if len(w.nodes) > MAX_WAY_NODES:
            return
        refs, coords = [], []
        for nd in w.nodes:
            if not nd.location.valid():
                continue
            refs.append(nd.ref)
            coords.append([round(nd.location.lon, 6), round(nd.location.lat, 6)])
        if len(coords) >= 2:
            self.segments[self.rel_of_way[w.id]].append((refs, coords))
            self.counts["relation_member_ways"] += 1

    def _points(self, w):
        if len(w.nodes) > MAX_WAY_NODES:
            return []
        try:
            return [[round(nd.location.lon, 6), round(nd.location.lat, 6)]
                    for nd in w.nodes if nd.location.valid()]
        except Exception:
            return []

    # -- relation assembly -------------------------------------------
    @staticmethod
    def _stitch(segments: list[tuple[list[int], list[list[float]]]]) -> list[list[list[float]]]:
        """Join member ways into closed rings by matching shared node ids.

        Members of a multipolygon share the exact node ids at their junctions,
        so matching refs is exact — no coordinate tolerance needed. Rings that
        do not close are still returned (drawn as open polylines).
        """
        pool = [(list(r), [list(c) for c in co]) for r, co in segments if len(co) >= 2]
        rings: list[list[list[float]]] = []
        while pool:
            refs, coords = pool.pop()
            grew = True
            while grew and refs[0] != refs[-1]:
                grew = False
                for i, (r2, c2) in enumerate(pool):
                    if r2[0] == refs[-1]:
                        refs += r2[1:]
                        coords += c2[1:]
                    elif r2[-1] == refs[-1]:
                        refs += r2[::-1][1:]
                        coords += c2[::-1][1:]
                    elif r2[-1] == refs[0]:
                        refs = r2[:-1] + refs
                        coords = c2[:-1] + coords
                    elif r2[0] == refs[0]:
                        refs = r2[::-1][:-1] + refs
                        coords = c2[::-1][:-1] + coords
                    else:
                        continue
                    pool.pop(i)
                    grew = True
                    break
            rings.append(coords)
        return rings

    def finish_relations(self):
        """Turn stitched geometry into airport points and park polygons."""
        for rid, info in self.scan.airports.items():
            segs = self.segments.get(rid) or []
            pts = [p for _, co in segs for p in co]
            if not pts:
                self.counts["airports_unresolved"] += 1
                continue
            self.airports.append({
                "id": f"osm-rel-{rid}",
                "name": info["name"],
                "iata": info["iata"],
                "kind": "aerodrome",
                "lon": round(sum(p[0] for p in pts) / len(pts), 6),
                "lat": round(sum(p[1] for p in pts) / len(pts), 6),
            })
            self.counts["airports"] += 1

        for rid, info in self.scan.parks.items():
            segs = self.segments.get(rid) or []
            if not segs:
                self.counts["parks_unresolved"] += 1
                continue
            rings = self._stitch(segs)
            if not rings:
                continue
            self.parks.append({
                "id": f"osm-rel-{rid}",
                "name": info["name"],
                "designation": info["designation"],
                "rings": rings,
            })
            self.counts["parks"] += 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pbf", type=Path, default=DEFAULT_PBF)
    args = ap.parse_args()
    if not args.pbf.exists():
        print(f"PBF not found: {args.pbf}\nRun: python3 -m pipeline fetch osm_geofabrik",
              file=sys.stderr)
        return 1

    t0 = time.time()
    scan = RelationScan()
    scan.apply_file(str(args.pbf))
    t_scan = time.time() - t0

    h = KenyaHandler(scan)
    h.apply_file(str(args.pbf), locations=True)
    h.finish_relations()
    dt = time.time() - t0

    counts = Counter(scan.counts)
    counts.update(h.counts)
    data = {
        "meta": {
            "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "pbf": args.pbf.name,
            "pbf_bytes": args.pbf.stat().st_size,
            "tool": "pyosmium (one-time prepass; runtime pipeline is stdlib-only)",
            "seconds": round(dt, 1),
            "relation_scan_seconds": round(t_scan, 1),
            "counts": dict(counts),
            "notes": "parks carry closed rings stitched from multipolygon members; "
                     "airport relations are reduced to a centroid point",
        },
        "roads": h.roads,
        "airports": h.airports,
        "parks": h.parks,
        "places": h.places,
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB) in {dt:.0f}s "
          f"(relation scan {t_scan:.0f}s)")
    for k, v in sorted(counts.items()):
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
