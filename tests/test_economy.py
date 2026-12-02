"""Census/GCP parsing and the four population/economy lenses."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import counties as county_builder
from pipeline.build import lenses as lens_builder
from pipeline.core import contracts
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.core.store import load_interim
from pipeline.sources import census, gcp

HAS_RAW = ((census.SOURCE_ID and (WEB_DATA.parent.parent / "data/raw" / census.SOURCE_ID /
            "census_county.csv").exists()) and
           (WEB_DATA.parent.parent / "data/raw" / gcp.SOURCE_ID /
            "gcp_2017_current_prices.xlsx").exists())


class InterimPurityTest(unittest.TestCase):
    """Parsing must never touch the live interim store.

    Regression test: a test that parsed a toy county used to overwrite
    data/interim/knbs_gcp_2017.json, and the next build published null for
    every county in Kenya. Parsing is pure; ``save()`` writes.
    """

    def test_gcp_process_leaves_the_interim_file_untouched(self):
        path = ROOT / "data" / "interim" / "knbs_gcp_2017.json"
        before = path.read_bytes() if path.exists() else None
        rows = [
            [("A", "County Code"), ("B", "County Name"), ("C", "Manufacturing"),
             ("T", "FISIM"), ("U", "Total")],
            [("A", "1"), ("B", "TESTVILLE"), ("C", "-5"), ("T", "-17"), ("U", "100")],
        ]
        with mock.patch.object(gcp, "read_rows", return_value=rows):
            gcp.GcpSource().process()
        after = path.read_bytes() if path.exists() else None
        self.assertEqual(before, after, "process() wrote to the live interim store")

    def test_save_is_the_only_thing_that_writes(self):
        source = gcp.GcpSource()
        self.assertTrue(callable(source.save))
        # save() is the explicit, opt-in write.
        self.assertNotIn("save_interim", gcp.GcpSource().process.__code__.co_names)


class ParseTest(unittest.TestCase):
    def test_parse_number(self):
        self.assertEqual(census.parse_number(" 1,208,333 "), 1208333)
        self.assertEqual(census.parse_number("(158,299)"), -158299)
        self.assertEqual(census.parse_number("5 "), 5)
        self.assertIsNone(census.parse_number(""))
        self.assertIsNone(census.parse_number("NA"))
        self.assertIsNone(census.parse_number(None))

    def test_xlsx_value(self):
        self.assertEqual(gcp.parse_value("-17026"), -17026)
        self.assertEqual(gcp.parse_value("7,524,709"), 7524709)
        self.assertIsNone(gcp.parse_value(""))
        self.assertIsNone(gcp.parse_value("n/a"))

    def test_negative_non_fisim_sector_becomes_null(self):
        rows = [
            [("A", "County Code"), ("B", "County Name"), ("C", "Manufacturing"),
             ("T", "FISIM"), ("U", "Total")],
            [("A", "1"), ("B", "TESTVILLE"), ("C", "-5"), ("T", "-17"), ("U", "100")],
        ]
        with mock.patch.object(gcp, "read_rows", return_value=rows):
            out = gcp.GcpSource().process()["counties"]
        self.assertEqual(len(out), 1)
        self.assertIsNone(out[0]["gcp_sectors"]["Manufacturing"])
        self.assertEqual(out[0]["gcp_sectors"]["FISIM"], -17)
        self.assertEqual(out[0]["gcp_total_ksh_m"], 100)


@unittest.skipUnless(HAS_RAW, "raw census/GCP files not fetched")
class LensBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (WEB_DATA / "hexes.json").exists():
            county_builder.build_all()
        cls.census_rows = census.CensusSource().process()["counties"]
        cls.gcp_rows = gcp.GcpSource().process()["counties"]
        cls.captured = {}
        with mock.patch.object(lens_builder, "write_web",
                               lambda name, data: cls.captured.update({name: data})):
            cls.lenses = lens_builder.build_lenses()
        cls.by_id = {lens["id"]: lens for lens in cls.lenses["lenses"]}

    def test_mombasa_gcp_total(self):
        mombasa = next(c for c in self.census_rows if c["name"] == "Mombasa")
        self.assertEqual(mombasa["population"], 1208333)
        lens = self.by_id["gcp_total"]
        self.assertEqual(lens["county_values"]["KE-28"], 332122)
        self.assertEqual(lens["county_values"]["KE-30"], 1492323)

    def test_census_population_totals_match_csv(self):
        expected = {c["key"]: c["population"] for c in self.census_rows}
        lens = self.by_id["population"]
        counties = load_interim("geoboundaries_adm1")["counties"]
        alias = {"tharaka": "tharakanithi"}
        for c in counties:
            key = alias.get(c["slug"].replace("-", ""), c["name"].lower().replace(" ", ""))
            key = "".join(ch for ch in key if ch.isalnum())
            with self.subTest(county=c["name"]):
                self.assertAlmostEqual(lens["county_values"][c["id"]], expected[key], delta=1)
        self.assertEqual(lens["national"], sum(expected.values()))

    def test_missing_values_are_null_not_zero(self):
        for lens in self.lenses["lenses"]:
            for hex_id, value in lens["values"].items():
                self.assertTrue(value is None or isinstance(value, (int, float)), hex_id)
        hexes = __import__("json").loads((WEB_DATA / "hexes.json").read_text())["hexes"]
        missing = {str(h["id"]) for h in hexes if h["county_id"] is None}
        self.assertTrue(missing)
        for lens_id in ("population", "households", "gcp_total"):
            for hex_id in missing:
                self.assertIsNone(self.by_id[lens_id]["values"][hex_id], (lens_id, hex_id))
        self.assertIn(None, self.by_id["districts"]["values"].values())

    def test_lens_and_district_contracts(self):
        self.assertEqual([l["id"] for l in self.lenses["lenses"]],
                         ["population", "households", "gcp_total", "districts"])
        errs = contracts.validate("lenses", self.lenses)
        self.assertEqual(errs, [])
        districts = self.captured["districts.json"]
        self.assertEqual(len(districts["districts"]), 300)
        self.assertEqual(contracts.validate("districts", districts), [])
        county_ids = {c["id"] for c in load_interim("geoboundaries_adm1")["counties"]}
        self.assertTrue(all(d["county_id"] in county_ids for d in districts["districts"]))

    def test_district_gcp_allocations_sum_to_county_totals(self):
        counties = {c["id"]: c["gcp_total_ksh_m"]
                    for c in __import__("json").loads(
                        (WEB_DATA / "counties.json").read_text())["counties"]}
        sums: dict[str, float] = {}
        for d in self.captured["districts.json"]["districts"]:
            if d["gcp_total_ksh_m"] is not None:
                sums[d["county_id"]] = sums.get(d["county_id"], 0.0) + d["gcp_total_ksh_m"]
        for cid, total in sums.items():
            self.assertAlmostEqual(total, counties[cid], delta=1.0)

    def test_readme_lens_table(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("| lens", readme)
        self.assertIn("null means", readme)


if __name__ == "__main__":
    unittest.main()
