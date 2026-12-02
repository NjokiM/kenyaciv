"""Boundary/admin pipeline: county polygons, KNBS crosswalk and hex assignment."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import counties as builder
from pipeline.core import config, contracts, mapspec
from pipeline.core.paths import RAW
from pipeline.sources import gadm, geoboundaries

COUNTY_FILE = RAW / "geoboundaries_adm1" / "geoBoundaries-KEN-ADM1_simplified.geojson"
GADM_FILES = [RAW / "gadm_kenya" / name for name in (gadm.ADM1_ZIP, gadm.ADM2_ZIP)]
HAS_RAW = COUNTY_FILE.exists() and all(p.exists() for p in GADM_FILES)


class GeometryMathTest(unittest.TestCase):
    def test_polygon_area_subtracts_holes_and_keeps_islands(self):
        outer = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
        hole = [(2, 2), (2, 8), (8, 8), (8, 2), (2, 2)]
        island = [(20, 0), (21, 0), (21, 1), (20, 1), (20, 0)]
        self.assertAlmostEqual(geoboundaries.polygon_area([outer, hole]), 64.0)
        self.assertAlmostEqual(geoboundaries.polygon_area([outer, hole]) +
                               geoboundaries.polygon_area([island]), 65.0)

    def test_slugify(self):
        self.assertEqual(geoboundaries.slugify("Taita Taveta"), "taita-taveta")
        self.assertEqual(geoboundaries.slugify("  Kisumu "), "kisumu")

    def test_sample_points_stay_inside_a_hex(self):
        points = builder._sample_points(10.0)
        self.assertEqual(len(points), 13)
        self.assertLess(max(abs(x) for x, _ in points), 10.0)
        self.assertLess(max(abs(y) for _, y in points), 10.0)


@unittest.skipUnless(HAS_RAW, "raw boundary files not fetched")
class BoundaryBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # process() is pure: it parses and returns, it never writes the
        # interim store. That is why there is nothing to mock out here.
        cls.counties = geoboundaries.KenyaCountiesSource().process()["counties"]
        cls.admin = gadm.GadmSource().process()
        cls.districts = cls.admin["districts"]

    def test_all_47_counties_have_ids_codes_and_plausible_areas(self):
        self.assertEqual(len(self.counties), config.COUNTY_COUNT)
        ids = [c["id"] for c in self.counties]
        self.assertEqual(len(ids), len(set(ids)))
        total = sum(c["area_km2"] for c in self.counties)
        self.assertGreater(total, 560_000)   # Kenya's land area is ~580k km2
        self.assertLess(total, 620_000)
        for c in self.counties:
            with self.subTest(county=c["name"]):
                x, y = c["centroid"]
                x0, y0, x1, y1 = c["bbox"]
                self.assertLessEqual(x0, x)
                self.assertLessEqual(x, x1)
                self.assertLessEqual(y0, y)
                self.assertLessEqual(y, y1)

    def test_gadm_crosswalk_covers_every_constituency(self):
        county_ids = {c["id"] for c in self.counties}
        self.assertEqual(len(self.districts), 300)
        for d in self.districts:
            with self.subTest(district=d["id"]):
                self.assertIn(d["county_id"], county_ids)
                self.assertTrue(d["county_code"])

    def test_build_outputs_pass_their_contracts(self):
        captured = {}
        def fake_write(name, data):
            captured[name] = data

        with mock.patch.object(builder, "write_web", fake_write):
            builder.build_all()
        self.assertEqual(set(captured), {"world.json", "counties.json", "hexes.json"})
        for name, dataset in captured.items():
            dataset_name = name.removesuffix(".json")
            errs = contracts.validate(dataset_name, dataset)
            self.assertEqual(errs, [], f"{name}: {errs}")
        self.assertEqual(len(captured["counties.json"]["counties"]), config.COUNTY_COUNT)
        self.assertTrue(all(c["code"] and c["code"].isdigit()
                            for c in captured["counties.json"]["counties"]))

    def test_names_match_geoboundaries_source(self):
        source_names = sorted(f["properties"]["shapeName"]
                              for f in mapspec.county_features())
        self.assertEqual(sorted(c["name"] for c in self.counties), source_names)

    def test_hexes_cover_grid_and_landmarks(self):
        captured = {}
        with mock.patch.object(builder, "write_web",
                               lambda name, data: captured.update({name: data})):
            builder.build_hexes()
        hexes = captured["hexes.json"]["hexes"]
        projection, grid = mapspec.map_spec()
        self.assertEqual(len(hexes), grid.size)
        self.assertEqual([h["id"] for h in hexes], list(range(grid.size)))
        county_ids = {c["id"] for c in self.counties}
        for h in hexes:
            self.assertIn(h["county_id"], county_ids | {None})
            if h["county_id"] is None:
                self.assertIsNone(h["county_share"])
            else:
                self.assertGreater(h["county_share"], 0.0)
                self.assertLessEqual(h["county_share"], 1.0)
        by_id = {h["id"]: h for h in hexes}
        for name, (lon, lat) in config.LANDMARKS.items():
            with self.subTest(landmark=name):
                x, y = projection(lon, lat)
                rec = by_id[grid.cell_at(x, y)]
                self.assertIsNotNone(rec["county_id"], name)

    def test_landmark_counties(self):
        expected = {"Nairobi": "KE-30", "Mombasa": "KE-28"}
        captured = {}
        with mock.patch.object(builder, "write_web",
                               lambda name, data: captured.update({name: data})):
            builder.build_hexes()
        by_id = {h["id"]: h for h in captured["hexes.json"]["hexes"]}
        for place, county_id in expected.items():
            lon, lat = config.LANDMARKS[place]
            rec = by_id[mapspec.hex_at(lon, lat)]
            self.assertEqual(rec["county_id"], county_id, place)


if __name__ == "__main__":
    unittest.main()
