"""Projection, hex grid and JS/Python parity."""

import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from pipeline.core import config, geo, mapspec

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("fixtures") / "geo_hex_parity.json"


class TestProjection(unittest.TestCase):
    def test_albers_round_trip(self):
        a = geo.Albers()
        for name, (lon, lat) in config.LANDMARKS.items():
            with self.subTest(name):
                x, y = a(lon, lat)
                lo, la = a.inverse(x, y)
                self.assertAlmostEqual(lo, lon, places=8)
                self.assertAlmostEqual(la, lat, places=8)

    def test_albers_rejects_symmetric_parallels(self):
        with self.assertRaises(ValueError):
            geo.Albers(lat1=-5, lat2=5)

    def test_map_projection_is_fitted_to_the_counties(self):
        p, g = mapspec.map_spec()
        self.assertGreater(g.cols, 40)
        self.assertLess(g.cols, 70)
        self.assertGreater(g.rows, 60)
        self.assertLess(g.rows, 100)
        self.assertEqual(g.radius, 10.0)
        self.assertEqual(p.margin, 10.0)

    def test_y_points_down(self):
        p, _ = mapspec.map_spec()
        _, y_north = p(34.8, 4.0)
        _, y_south = p(34.8, -4.0)
        self.assertLess(y_north, y_south)

    def test_inverse_map_projection(self):
        p, _ = mapspec.map_spec()
        for name, (lon, lat) in config.LANDMARKS.items():
            with self.subTest(name):
                x, y = p(lon, lat)
                lo, la = p.inverse(x, y)
                self.assertAlmostEqual(lo, lon, places=6)
                self.assertAlmostEqual(la, lat, places=6)

    def test_spec_dict_is_json_serialisable(self):
        spec = mapspec.spec_dict()
        text = json.dumps(spec, allow_nan=False)
        self.assertIn('"lat1": -4.0', text)
        self.assertEqual(spec["config"]["currency"], "KSh")


class TestHexGrid(unittest.TestCase):
    def test_cell_at_round_trip_from_centres(self):
        _, g = mapspec.map_spec()
        for index in (0, 1, g.cols - 1, g.cols, g.size // 2, g.size - 1):
            col, row = g.col_row(index)
            x, y = g.center(col, row)
            self.assertEqual(g.cell_at(x, y), index)

    def test_neighbours_are_symmetric(self):
        _, g = mapspec.map_spec()
        for index in (100, 101, g.cols + 5, g.size // 2):
            for d in range(6):
                n = g.neighbour(index, d)
                if n >= 0:
                    self.assertIn(index, g.neighbours(n))

    def test_landmark_hexes_are_stable(self):
        expected = {
            "Nairobi": 2773,
            "Mombasa": 3871,
            "Turkana (Lodwar)": 978,
            "Mount Kenya": 2290,
        }
        for name, index in expected.items():
            with self.subTest(name):
                self.assertEqual(mapspec.hex_at(*config.LANDMARKS[name]), index)

    def test_landmark_hex_centres_are_close_to_the_place(self):
        p, g = mapspec.map_spec()
        for name, (lon, lat) in config.LANDMARKS.items():
            with self.subTest(name):
                index = mapspec.hex_at(lon, lat)
                col, row = g.col_row(index)
                cx, cy = g.center(col, row)
                x, y = p(lon, lat)
                self.assertLess(math.hypot(cx - x, cy - y), 9.0, f"{name} centre drift")

    def test_county_containment_of_landmarks_and_their_hex_centres(self):
        p, g = mapspec.map_spec()
        features = mapspec.county_features()
        shapes = [
            geo.Shape([[p(lon, lat) for lon, lat in ring] for ring in geo.geojson_rings(f["geometry"])])
            for f in features
        ]
        names = [f["properties"]["shapeName"] for f in features]
        index = geo.ShapeIndex(shapes)
        for place, county in (("Nairobi", "Nairobi"), ("Mombasa", "Mombasa"),
                              ("Turkana (Lodwar)", "Turkana")):
            with self.subTest(place):
                lon, lat = config.LANDMARKS[place]
                x, y = p(lon, lat)
                k = index.locate(x, y)
                self.assertGreaterEqual(k, 0)
                self.assertEqual(names[k], county)

                h = g.cell_at(x, y)
                col, row = g.col_row(h)
                cx, cy = g.center(col, row)
                k2 = index.locate(cx, cy)
                self.assertGreaterEqual(k2, 0)
                self.assertEqual(names[k2], county, f"hex centre for {place} left {county}")


class TestJSParity(unittest.TestCase):
    def test_fixture_exists(self):
        self.assertTrue(FIXTURE.exists(), "run: python3 tests/make_parity_fixture.py")

    def test_fixture_matches_current_python_geometry(self):
        fx = json.loads(FIXTURE.read_text())
        p, g = mapspec.map_spec()
        self.assertEqual(fx["grid"], g.to_dict())
        self.assertEqual(fx["projection"], p.to_dict())
        for case in fx["cases"]:
            x, y = p(case["lon"], case["lat"])
            self.assertAlmostEqual(x, case["x"], places=6)
            self.assertAlmostEqual(y, case["y"], places=6)
            self.assertEqual(g.cell_at(x, y), case["index"])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_browser_js_agrees_with_python_fixture(self):
        result = subprocess.run(
            ["node", str(Path(__file__).with_name("js") / "parity.mjs")],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("parity OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
