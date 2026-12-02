"""Terrain + land cover: fixture elevation, slope maths, null discipline, purity.

The fixture is a lon/lat lattice over the whole map bbox, so one small checked-in
file proves the chain end to end: Mount Kenya above 3 000 m and the Indian Ocean
at no-data in the same artifact.
"""

from __future__ import annotations

import json
import math
import re
import unittest
from pathlib import Path

from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import terrain, worldcover

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "srtm_sample.txt"
RASTER = ROOT / "data" / "interim" / "worldcover_coarse.txt"
FORBIDDEN = re.compile(r"^\s*(?:import|from)\s+(rasterio|osmium|osgeo|gdal|numpy)\b", re.M)


def load_fixture() -> list[tuple[float, float, float | None]]:
    rows = []
    for line in FIXTURE.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        lon, lat, elev = line.split()
        rows.append((float(lon), float(lat), None if elev == "null" else float(elev)))
    return rows


class TestTerrainFixture(unittest.TestCase):
    def test_fixture_is_a_real_lattice(self):
        rows = load_fixture()
        self.assertGreater(len(rows), 500)
        lons = {round(r[0], 4) for r in rows}
        lats = {round(r[1], 4) for r in rows}
        self.assertGreater(len(lons), 20)
        self.assertGreater(len(lats), 20)

    def test_mount_kenya_sample_above_3000m(self):
        valid = [e for _, _, e in load_fixture() if e is not None]
        self.assertGreater(max(valid), 3000,
                           "no SRTM sample over 3 000 m — Mount Kenya must be in the fixture")

    def test_coast_sample_near_zero(self):
        valid = [e for _, _, e in load_fixture() if e is not None]
        self.assertLess(min(valid), 100, "no near-sea-level sample — the coast is missing")

    def test_no_negative_elevation_survives(self):
        # Bathymetric fill in the skadi bucket must never be presented as terrain.
        for lon, lat, e in load_fixture():
            if e is not None:
                self.assertGreaterEqual(e, 0, f"negative land elevation at {lon},{lat}: {e}")

    def test_nodata_stays_null(self):
        nulls = [r for r in load_fixture() if r[2] is None]
        self.assertGreater(len(nulls), 0, "fixture has no no-data cells — it is not testing nulls")
        for lon, lat, e in nulls:
            self.assertIsNone(e)


class TestTileDecoding(unittest.TestCase):
    def test_tile_name(self):
        self.assertEqual(terrain.tile_name(36.82, -1.29), "S02E036")
        self.assertEqual(terrain.tile_name(36.82, 1.29), "N01E036")
        self.assertEqual(terrain.tile_name(41.9, -4.7), "S05E041")
        self.assertIsNone(terrain.tile_name(200.0, 0.0))

    def test_lonlat_to_uv_mid_tile(self):
        col, row = terrain.lonlat_to_uv(36.5, 0.5)
        self.assertAlmostEqual(col, 0.5 * (terrain.N - 1), places=3)
        self.assertAlmostEqual(row, 0.5 * (terrain.N - 1), places=3)

    def test_lonlat_to_uv_tile_edges(self):
        # N01E036 covers lat 0..1; row 0 is the TOP (lat 1), row N-1 the bottom.
        col, row = terrain.lonlat_to_uv(36.5, 0.9999)
        self.assertAlmostEqual(row, 0.36, places=2)
        col, row = terrain.lonlat_to_uv(36.5, 0.0001)
        self.assertAlmostEqual(row, (terrain.N - 1) - 0.36, places=2)
        self.assertAlmostEqual(col, 0.5 * (terrain.N - 1), places=3)

    def test_lonlat_to_uv_rejects_garbage(self):
        self.assertIsNone(terrain.lonlat_to_uv(200.0, 0.0))
        self.assertIsNone(terrain.lonlat_to_uv(36.0, 95.0))

    def test_nodata_post_is_not_zero(self):
        grid = terrain.array("h", [terrain.NODATA] * 4)
        self.assertIsNone(terrain._post(grid, 0, 0))

    def test_below_sea_level_post_is_dropped(self):
        grid = terrain.array("h", [-3000] * 4)
        self.assertIsNone(terrain._post(grid, 0, 0),
                          "bathymetry must not surface as land elevation")

    def test_plane_slope(self):
        # A 45 degree ramp: 1000 m per km eastward.
        samples = [(0.0, 0.0, 0.0), (1.0, 0.0, 1000.0), (0.0, 1.0, 0.0), (1.0, 1.0, 1000.0)]
        self.assertAlmostEqual(terrain.plane_slope(samples), 45.0, places=6)
        flat = [(0.0, 0.0, 5.0), (1.0, 0.0, 5.0), (0.0, 1.0, 5.0), (1.0, 1.0, 5.0)]
        self.assertAlmostEqual(terrain.plane_slope(flat), 0.0, places=6)

    def test_plane_slope_needs_enough_points(self):
        self.assertIsNone(terrain.plane_slope([(0.0, 0.0, 1.0), (1.0, 0.0, 2.0)]))


class TestLandcoverSource(unittest.TestCase):
    def test_class_legend_is_complete(self):
        for sym, (code, label) in worldcover.CLASSES.items():
            self.assertTrue(sym and label)
            self.assertIn(code, (10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100))

    def test_nodata_is_not_a_class(self):
        self.assertNotIn(worldcover.NODATA, worldcover.CLASSES)

    def test_missing_raster_reads_as_unavailable(self):
        r = worldcover.Raster(Path("/nonexistent/worldcover_coarse.txt"))
        self.assertFalse(r.available)
        self.assertEqual(r.cell_at(36.8, -1.3), worldcover.NODATA)


@unittest.skipUnless(RASTER.exists(), "coarse WorldCover raster not built (tools/prep_worldcover.py)")
class TestLandcoverRaster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raster = worldcover.load()

    def test_raster_geometry(self):
        self.assertTrue(self.raster.available)
        self.assertGreater(self.raster.width, 1000)
        self.assertEqual(len(self.raster.rows), self.raster.height)

    def test_known_places(self):
        # At ~600 m per cell, downtown Nairobi sits in a tree-cover cell; the
        # built-up core is a short walk west. Assert the built-up core, not a
        # point sample of a coarse cell.
        self.assertEqual(self.raster.cell_at(36.80, -1.30), "B", "Nairobi core should be built-up")
        self.assertIn(self.raster.cell_at(39.66, -4.05), "BM",
                      "Mombasa centre should be built-up or mangrove (port + creek)")

    def test_no_unknown_symbols(self):
        counts = self.raster.counts()
        for sym in counts:
            self.assertTrue(sym == worldcover.NODATA or sym in worldcover.CLASSES,
                            f"unexpected symbol {sym!r} in the raster")


class TestNoRasterLibsInPipeline(unittest.TestCase):
    def test_pipeline_imports_only_stdlib(self):
        offenders = []
        for path in sorted((ROOT / "pipeline").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if FORBIDDEN.search(text):
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], "raster/OSM libraries leaked into the runtime pipeline")


@unittest.skipUnless((WEB_DATA / "hexes.json").exists(), "web/data not built")
class TestTerrainOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hexes = json.loads((WEB_DATA / "hexes.json").read_text(encoding="utf-8"))["hexes"]
        cls.lenses = {lens["id"]: lens
                      for lens in json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]}

    def test_elevation_lens_shape(self):
        lens = self.lenses["elevation"]
        self.assertEqual(lens["unit"], "m")
        self.assertEqual(lens["source_id"], "srtm_1arcsec")
        self.assertEqual(set(lens["values"]), {str(h["id"]) for h in self.hexes})

    def test_hex_elevation_matches_lens(self):
        lens = self.lenses["elevation"]["values"]
        for h in self.hexes[:400]:
            self.assertEqual(h["elevation_m"], lens[str(h["id"])])

    def test_slope_is_null_when_elevation_is(self):
        for h in self.hexes:
            if h["elevation_m"] is None:
                self.assertIsNone(h["slope_deg"],
                                  f"hex {h['id']} has no elevation but a slope")

    def test_landcover_fractions_sum_to_one(self):
        for h in self.hexes:
            lc = h.get("landcover")
            if not lc:
                continue
            self.assertLessEqual(abs(sum(lc.values()) - 1.0), 0.02,
                                 f"hex {h['id']} land cover shares do not sum to 1: {lc}")
            for code, share in lc.items():
                self.assertIn(code, {str(c) for c, _ in worldcover.CLASSES.values()})
                self.assertGreaterEqual(share, 0.0)

    def test_landcover_lens_is_categorical(self):
        lens = self.lenses["landcover"]
        self.assertTrue(lens.get("categorical"))
        self.assertTrue(lens.get("legend"))
        self.assertNotIn("null", {str(v) for v in lens["values"].values()})


if __name__ == "__main__":
    unittest.main()
