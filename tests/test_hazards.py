"""Hazards: NDII parsing, county join, null discipline.

The HDX metadata says 1,372 events but the published CSV has 1,371 rows —
the off-by-one is in the source metadata, and we assert what is actually
published. ``date_`` is blank on every row and ``losses__usd_`` is a constant
0 placeholder, so both stay null: unknown is null, never 0.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.sources import disasters

CSV = ROOT / "data" / "raw" / "ndii_disasters" / "national_natural_disaster_inventory.csv"

@unittest.skipUnless(CSV.exists(), "ndii_disasters not cached")
class TestDisasterParsing(unittest.TestCase):
    def setUp(self):
        import json
        counties = json.loads((WEB_DATA / "counties.json").read_text())["counties"]
        known = {c["name"].lower(): c["name"] for c in counties}
        self.events = disasters.read_events(known_counties=known)

    def test_published_row_count(self):
        # The registry blurb says 1,372; the CSV actually ships 1,371 rows.
        self.assertEqual(len(self.events), 1371)

    def test_known_sample_county_event(self):
        # objectid 1002: Wargadud village drought, Mandera.
        match = [e for e in self.events if e["id"] == "ndii-1002"]
        self.assertTrue(match, "known sample event missing")
        self.assertEqual(match[0]["county"], "Mandera")
        self.assertEqual(match[0]["event"], "DROUGHT")
        self.assertEqual(match[0]["lat"], 3.0684111)
        self.assertEqual(match[0]["lon"], 40.63626743)

    def test_coordinates_are_in_kenya(self):
        for e in self.events:
            if e["lon"] is not None:
                self.assertGreater(e["lon"], 33.0, "longitude out of range — x/y columns swapped?")
                self.assertLess(e["lon"], 43.0)
                self.assertGreater(e["lat"], -5.0)
                self.assertLess(e["lat"], 6.0)

    def test_event_type_breakdown(self):
        kinds = {e["event"] for e in self.events}
        self.assertIn("DROUGHT", kinds)
        self.assertIn("FLOOD", kinds)

    def test_unknown_years_and_losses_are_null(self):
        for e in self.events:
            self.assertIsNone(e["year"])
            self.assertIsNone(e["losses_usd"])

    def test_alias_counties_normalised(self):
        names = {e["county"] for e in self.events if e["county"]}
        self.assertIn("Elgeyo-Marakwet", names)
        self.assertIn("Tharaka", names)

@unittest.skipUnless((WEB_DATA / "hazards.json").exists(), "hazards.json not built")
class TestHazardsOutput(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((WEB_DATA / "hazards.json").read_text())

    def test_every_event_has_source_id(self):
        for e in self.data["events"]:
            self.assertEqual(e["source_id"], "ndii_disasters")

    def test_county_summaries_cover_47(self):
        self.assertEqual(len(self.data["by_county"]), 47)
        total = sum(v["events"] for v in self.data["by_county"].values())
        self.assertEqual(total, 1371)

    def test_no_fake_losses(self):
        for v in self.data["by_county"].values():
            self.assertIsNone(v["losses_usd"])
