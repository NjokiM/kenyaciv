"""Infrastructure + cities: OSM extract handling, projection, null discipline.

The OSM prepass (tools/prep_osm.py, pyosmium) writes
data/raw/osm_geofabrik/osm_extract.json; tests that need it skip when the PBF
has not been processed yet. The maths tests run on synthetic data and always
run.
"""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from pipeline.core import mapspec
from pipeline.core.paths import RAW, WEB_DATA
from pipeline.build import infrastructure as infra
from pipeline.sources import osm

EXTRACT = RAW / "osm_geofabrik" / "osm_extract.json"


class TestRoadMaths(unittest.TestCase):
    def setUp(self):
        self.projection, self.grid = mapspec.map_spec()

    def test_simplify_keeps_endpoints(self):
        pts = [[36.0, -1.0 + i * 0.01] for i in range(10)]
        out = infra._project_points(pts, self.projection)
        self.assertEqual(out[0], infra._project_points([pts[0]], self.projection)[0])
        self.assertEqual(out[-1], infra._project_points([pts[-1]], self.projection)[0])
        self.assertLess(len(out), len(pts))

    def test_simplify_drops_collinear_points(self):
        # A dead-straight north-south line needs only its two endpoints.
        raw = [[x, y] for x, y in
               zip([36.0] * 20, [i * 0.005 for i in range(20)])]
        projected = infra._project_raw(raw, self.projection)
        self.assertEqual(len(infra._simplify(projected)), 2)

    def test_simplify_keeps_a_real_corner(self):
        # An L: the corner is ~5 km off the straight chord, far above tolerance.
        raw = [[36.0, 0.0], [36.0, 0.05], [36.05, 0.05]]
        projected = infra._project_raw(raw, self.projection)
        self.assertEqual(len(infra._simplify(projected)), 3)

    def test_length_km_straight_line(self):
        # ~0.01 deg of longitude near the equator ≈ 1.11 km; 10 points over
        # 0.09 deg lon, 0 lat.
        pts = infra._project_raw([[36.0 + i * 0.01, 0.0] for i in range(10)],
                                 self.projection)
        self.assertAlmostEqual(infra._length_km(pts), 10.0, delta=1.5)

    def test_length_survives_simplification(self):
        # Simplifying must not shorten a straight line.
        raw = [[36.0 + i * 0.01, 0.0] for i in range(10)]
        before = infra._length_km(infra._project_raw(raw, self.projection))
        after = infra._length_km(infra._project_points(raw, self.projection))
        self.assertAlmostEqual(before, after, delta=0.02)

    def test_short_road_dropped(self):
        pts = infra._project_points([[36.0, -1.0]], self.projection)
        self.assertEqual(len(pts), 1)


class TestRingStitching(unittest.TestCase):
    """The prepass joins multipolygon member ways into closed rings by node id."""

    def test_two_ways_join_into_one_ring(self):
        # A square split across two member ways, sharing nodes 2 and 3.
        a = ([1, 2, 3], [[0, 0], [1, 0], [1, 1]])
        b = ([3, 4, 1], [[1, 1], [0, 1], [0, 0]])
        rings = infra_handler_stitch([a, b])
        self.assertEqual(len(rings), 1)
        self.assertEqual(len(rings[0]), 5)  # closed: first == last
        self.assertEqual(rings[0][0], rings[0][-1])

    def test_reversed_orientation_still_joins(self):
        a = ([1, 2, 3], [[0, 0], [1, 0], [1, 1]])
        b = ([1, 4, 3], [[0, 0], [0, 1], [1, 1]])  # runs the other way
        rings = infra_handler_stitch([a, b])
        self.assertEqual(len(rings), 1)
        self.assertEqual(rings[0][0], rings[0][-1])

    def test_disjoint_rings_stay_separate(self):
        a = ([1, 2, 3], [[0, 0], [1, 0], [1, 1]])
        b = ([7, 8, 9], [[5, 5], [6, 5], [6, 6]])
        self.assertEqual(len(infra_handler_stitch([a, b])), 2)

    def test_ring_area(self):
        # A 1 km square is 1 km²; a 10 km square is 100 km².
        self.assertAlmostEqual(infra._ring_area_km2([[0, 0], [10, 0], [10, 10], [0, 10]]), 100.0)
        self.assertAlmostEqual(infra._ring_area_km2([[0, 0], [1, 0], [1, 1], [0, 1]]), 1.0)


def infra_handler_stitch(segments):
    """Call the prepass's stitcher without needing pyosmium installed here."""
    import importlib.util
    from pipeline.core.paths import ROOT

    path = ROOT / "tools" / "prep_osm.py"
    spec = importlib.util.spec_from_file_location("prep_osm", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.KenyaHandler._stitch(segments)


@unittest.skipUnless(EXTRACT.exists(), "OSM extract not generated yet (run tools/prep_osm.py)")
class TestInfrastructureOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.infra = infra.build_infrastructure()
        cls.cities = infra.build_cities()

    def test_prepass_produced_all_feature_classes(self):
        self.assertGreater(len(self.infra["roads"]), 0)
        self.assertGreater(len(self.infra["airports"]), 0)
        self.assertGreater(len(self.infra["parks"]), 0)
        self.assertGreater(len(self.cities["cities"]), 0)

    def test_roads_include_rail(self):
        kinds = {r["kind"] for r in self.infra["roads"]}
        self.assertIn("rail", kinds)

    def test_every_record_has_source_id(self):
        for r in self.infra["roads"] + self.infra["airports"] + self.infra["parks"]:
            self.assertEqual(r["source_id"], "osm_geofabrik")
        for c in self.cities["cities"]:
            self.assertEqual(c["source_id"], "osm_geofabrik")

    def test_nairobi_is_a_city(self):
        names = {c["name"] for c in self.cities["cities"]}
        self.assertIn("Nairobi", names)

    def test_unknown_city_population_is_null_not_zero(self):
        cities = self.cities["cities"]
        self.assertTrue(any(c["population"] is None for c in cities),
                        "every town having a population tag is implausible; "
                        "if all do, this test guards nothing but still holds")
        for c in cities:
            if c["population"] is not None:
                self.assertGreater(c["population"], 0)

    def test_jkia_airport_present(self):
        names = {a["name"] for a in self.infra["airports"]}
        self.assertTrue(any("Jomo Kenyatta" in (n or "") for n in names),
                        f"JKIA missing from {sorted(names)[:10]}")


@unittest.skipUnless(EXTRACT.exists(), "OSM extract not generated yet")
class TestRuntimePurity(unittest.TestCase):
    def test_osm_source_module_imports_no_osmium(self):
        """The runtime OSM reader must not pull in pyosmium.

        The one-off prepass in tools/ uses osmium; the runtime pipeline reads
        the extract that prepass produced with the standard library only.
        (Asserting on sys.modules would be flaky: the prepass helper used by
        the stitching tests imports osmium into the same interpreter.)
        """
        import pipeline.sources.osm as m

        source = Path(m.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import osmium", source)
        self.assertNotIn("from osmium", source)
