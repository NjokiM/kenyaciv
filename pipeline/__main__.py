"""Command-line entry point: python3 -m pipeline <command> [options].

Currently implemented:

    python3 -m pipeline fetch [--all] [--force] [--offline] [source_id ...]
    python3 -m pipeline sources [--json]
    python3 -m pipeline sample-hexes
    python3 -m pipeline build-counties
    python3 -m pipeline build-lenses
    python3 -m pipeline build-terrain
    python3 -m pipeline build-landcover
    python3 -m pipeline build-hazards
    python3 -m pipeline build-infrastructure
    python3 -m pipeline build          # the whole chain, in dependency order
"""

from __future__ import annotations

import argparse
import json
import sys

from pipeline import __version__
from pipeline.core import fetch, registry

# Sources fetched by `fetch --all`: the small, directly usable files. Big
# raster/PBF sources are fetched explicitly by their prepass scripts.
DEFAULT_FETCH_IDS = (
    "geoboundaries_adm1", "gadm_kenya", "knbs_census_2019", "knbs_gcp_2017", "ndii_disasters",
)


def cmd_fetch(args: argparse.Namespace) -> int:
    fetch.OFFLINE = args.offline
    ids = list(args.source_ids)
    if args.all:
        ids = list(DEFAULT_FETCH_IDS)
    if not ids:
        print("Nothing to fetch. Use --all or name a source:", file=sys.stderr)
        print("  " + ", ".join(sorted(registry.SOURCES)), file=sys.stderr)
        return 2
    for sid in ids:
        if sid not in registry.SOURCES:
            print(f"Unknown source '{sid}'", file=sys.stderr)
            return 2
        info = registry.SOURCES[sid]
        files = registry.files_for(sid)
        if not files:
            print(f"  ! {sid}: {info.status} – no single-file fetch; see retrieval_notes")
            continue
        print(f"  {sid} ({info.status}):")
        for rel, url in files.items():
            fetch.download(sid, url, rel, force=args.force)
        errs = fetch.validate_manifest(fetch.read_manifest(sid))
        if errs:
            print(f"  ! {sid}: invalid manifest: {errs}", file=sys.stderr)
            return 1
    return 0


def cmd_sample_hexes(args: argparse.Namespace) -> int:
    from pipeline.core import config, mapspec

    projection, grid = mapspec.map_spec()
    spec = mapspec.spec_dict()
    print(f"Kenya map: {grid.cols}x{grid.rows} hexes, radius {grid.radius:g} km, "
          f"{grid.size} cells in the grid")
    print(f"bounds: {spec['bounds']}")
    for name, (lon, lat) in config.LANDMARKS.items():
        index = mapspec.hex_at(lon, lat)
        col, row = grid.col_row(index)
        cx, cy = grid.center(col, row)
        lo, la = projection.inverse(cx, cy)
        print(f"{name:20s} hex={index:<5d} col={col:<3d} row={row:<3d} "
              f"center=({cx:7.1f},{cy:7.1f}) km  lon/lat=({lo:.4f},{la:.4f})")
    return 0


def cmd_build_counties(args: argparse.Namespace) -> int:
    from pipeline.build import counties

    counties.build_all()
    return 0

def cmd_build_lenses(args: argparse.Namespace) -> int:
    from pipeline.build import lenses

    lenses.build_lenses()
    return 0


def cmd_build_terrain(args: argparse.Namespace) -> int:
    from pipeline.build import terrain

    r = terrain.build_terrain()
    lo, hi = r["elevation_range"]
    print(f"terrain: {r['elevation_known']}/{r['hexes']} hexes with elevation "
          f"({lo:.0f}–{hi:.0f} m), {r['slope_known']} with slope")
    print(f"         {r['no_tile']} hexes off-tile (no cached SRTM), "
          f"{r['no_data']} on-tile but no-data; "
          f"{r['counties_with_elevation']}/{r['counties']} counties have a mean elevation")
    return 0

def cmd_build_hazards(args: argparse.Namespace) -> int:
    from pipeline.build import hazards

    r = hazards.build_hazards()
    known = sum(1 for e in r["events"] if e["county_id"])
    print(f"hazards: {len(r['events'])} events, {known} joined to a county, "
          f"{len(r['by_county'])} county summaries")
    return 0

def cmd_build_infra(args: argparse.Namespace) -> int:
    from pipeline.build import infrastructure

    infra = infrastructure.build_infrastructure()
    cities = infrastructure.build_cities()
    print(f"infrastructure: {len(infra['roads'])} roads/rail, {len(infra['airports'])} airports, "
          f"{len(infra['parks'])} parks; {len(cities['cities'])} cities/towns")
    return 0

def cmd_build_landcover(args: argparse.Namespace) -> int:
    from pipeline.build import landcover

    r = landcover.build_landcover()
    lo, hi = r["cropland_range"]
    print(f"landcover: {r['with_coverage']}/{r['hexes']} hexes have WorldCover coverage "
          f"({r['no_coverage']} null)")
    print(f"           raster {r['raster_cells']} cells at {r['raster_cell_deg']:.5f} deg, "
          f"{r['nodata_share']}% no-data; cropland {lo:.0f}-{hi:.0f}% where known")
    return 0

def cmd_process(args: argparse.Namespace) -> int:
    """Parse raw files into data/interim/<id>.json."""
    from pipeline.sources import PROCESSABLE

    ids = args.source_ids or sorted(PROCESSABLE)
    for source_id in ids:
        cls = PROCESSABLE.get(source_id)
        if cls is None:
            print(f"! unknown source '{source_id}' (known: {', '.join(sorted(PROCESSABLE))})",
                  file=sys.stderr)
            return 2
        source = cls()
        try:
            source.fetch(force=args.force)
            data = source.process()
            source.save(data)
        except (FileNotFoundError, OSError, ValueError) as exc:
            print(f"! {source_id}: {exc}", file=sys.stderr)
            return 1
        print(f"→ {source_id}: {len(next(iter(data.values())))} records → data/interim/{source_id}.json")
    return 0


def cmd_build_catalog(args: argparse.Namespace) -> int:
    from pipeline.build import catalog

    doc = catalog.build_catalog()
    print(f"catalog: {len(doc['lenses'])} lenses in {len(doc['groups'])} groups, "
          f"{len(doc['nation'])} national figures")
    return 0

def cmd_build(args: argparse.Namespace) -> int:
    """Run the whole build chain in dependency order."""
    from pipeline.build import catalog, counties, hazards, infrastructure, landcover, lenses, terrain

    steps = [
        ("counties + hexes", counties.build_all),
        ("lenses", lenses.build_lenses),
        ("terrain", terrain.build_terrain),
        ("land cover", landcover.build_landcover),
        ("hazards", hazards.build_hazards),
        ("infrastructure", infrastructure.build_infrastructure),
        ("cities", infrastructure.build_cities),
        ("catalog + sources", catalog.build_catalog),
    ]
    for name, fn in steps:
        print(f"→ {name}")
        try:
            fn()
        except FileNotFoundError as exc:
            print(f"  ! skipped {name}: {exc}", file=sys.stderr)
    print("build complete.")
    return 0


def cmd_sources(args: argparse.Namespace) -> int:
    rows = [s.to_dict() for s in registry.registry()]
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    else:
        for s in rows:
            print(f"{s['id']:<24} {s['status']:<14} {s['license']:<40} {s['title']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m pipeline", description=__doc__)
    p.add_argument("--version", action="version", version=f"kenyaciv {__version__}")
    sub = p.add_subparsers(dest="command")

    f = sub.add_parser("fetch", help="download and cache raw sources")
    f.add_argument("source_ids", nargs="*", help="source ids; omit with --all")
    f.add_argument("--all", action="store_true", help="fetch every small, directly usable source")
    f.add_argument("--force", action="store_true", help="redownload even when cached")
    f.add_argument("--offline", action="store_true", help="only use cached files")
    f.set_defaults(func=cmd_fetch)

    s = sub.add_parser("sources", help="list the canonical source registry")
    s.add_argument("--json", action="store_true", help="emit the registry as JSON")
    s.set_defaults(func=cmd_sources)

    h = sub.add_parser("sample-hexes", help="print the hexes containing known Kenyan places")
    h.set_defaults(func=cmd_sample_hexes)

    pr = sub.add_parser("process", help="parse raw files into data/interim (no web output)")
    pr.add_argument("source_ids", nargs="*", help="source ids; omit to process all")
    pr.add_argument("--force", action="store_true", help="redownload the raw files first")
    pr.set_defaults(func=cmd_process)

    b = sub.add_parser("build-counties", help="build world.json, counties.json and hexes.json")
    b.set_defaults(func=cmd_build_counties)

    l = sub.add_parser("build-lenses", help="build lenses.json and districts.json")
    l.set_defaults(func=cmd_build_lenses)

    t = sub.add_parser("build-terrain", help="build elevation and slope lenses from cached SRTM tiles")
    t.set_defaults(func=cmd_build_terrain)

    lc = sub.add_parser("build-landcover", help="build land-cover lens and per-hex class fractions")
    lc.set_defaults(func=cmd_build_landcover)

    hz = sub.add_parser("build-hazards", help="build disaster events and county summaries")
    hz.set_defaults(func=cmd_build_hazards)

    inf = sub.add_parser("build-infrastructure", help="build OSM roads/airports/parks and cities")
    inf.set_defaults(func=cmd_build_infra)

    cat = sub.add_parser("build-catalog", help="build the lens catalog and the source registry")
    cat.set_defaults(func=cmd_build_catalog)

    allb = sub.add_parser("build", help="run the whole build chain in dependency order")
    allb.set_defaults(func=cmd_build)


    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        p.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
