"""The data contracts are the promise of the project: if these break, the map lies."""

import unittest

from pipeline.core import contracts


def county(**over):
    rec = {
        "id": "KE-30",
        "name": "Nairobi",
        "slug": "nairobi",
        "code": "047",
        "area_km2": 696.9,
        "centroid": [36.8, -1.3],
        "bbox": [36.6, -1.45, 37.1, -1.15],
        "population": 4397073,
        "population_male": 2143342,
        "population_female": 2253731,
        "households": 1185833,
        "pop_density_per_km2": 6308.7,
        "gcp_total_ksh_m": 1074396.0,
        "gcp_sectors": {"Agriculture, forestry and fishing": 1341.0},
        "hazards": {"events": 42, "deaths": 13, "losses_usd": 980000.0},
        "elevation_m": 1795.0,
        "source_id": "knbs_census_2019",
    }
    rec.update(over)
    return rec


def hexrec(**over):
    rec = {
        "id": 12,
        "col": 3,
        "row": 1,
        "x": 51.2,
        "y": 15.0,
        "lon": 36.8,
        "lat": -1.3,
        "county_id": "KE-30",
        "county_share": 0.92,
        "elevation_m": 1795.0,
        "slope_deg": 3.1,
        "landcover": {"built_up": 0.4},
        "source_id": "srtm_30m",
    }
    rec.update(over)
    return rec


class TestContractValidator(unittest.TestCase):
    def test_valid_counties_dataset(self):
        data = {"meta": {"generated": "2026-12-01T00:00:00+00:00"}, "counties": [county()]}
        self.assertEqual(contracts.validate("counties", data), [])

    def test_missing_required_field_is_an_error(self):
        rec = county()
        del rec["population"]
        errs = contracts.validate("counties", {"meta": {}, "counties": [rec]})
        self.assertTrue(any("population" in e and "missing" in e for e in errs), errs)

    def test_null_is_allowed_for_unknown_values(self):
        data = {"meta": {}, "counties": [county(population=None, gcp_total_ksh_m=None)]}
        self.assertEqual(contracts.validate("counties", data), [])

    def test_null_is_rejected_where_the_field_is_never_null(self):
        data = {"meta": {}, "counties": [county(name=None)]}
        errs = contracts.validate("counties", data)
        self.assertTrue(any("null is not allowed" in e for e in errs), errs)

    def test_unknown_value_must_not_be_zero(self):
        """A county that was not measured is null, not 0 – the contract keeps them apart."""
        data = {"meta": {}, "counties": [county(population=None), county(id="KE-31", population=0)]}
        self.assertEqual(contracts.validate("counties", data), [])
        self.assertIsNone(data["counties"][0]["population"])
        self.assertEqual(data["counties"][1]["population"], 0)

    def test_numbers_without_provenance_are_rejected(self):
        rec = county()
        del rec["source_id"]
        errs = contracts.validate("counties", {"meta": {}, "counties": [rec]})
        self.assertTrue(any("source_id" in e for e in errs), errs)

    def test_wrong_type_is_rejected(self):
        data = {"meta": {}, "countes": [], "counties": [county(population="lots")]}
        errs = contracts.validate("counties", data)
        self.assertTrue(any("expected integer" in e for e in errs), errs)

    def test_hex_dataset_contract(self):
        data = {"meta": {}, "hexes": [hexrec(), hexrec(id=13, county_id=None, county_share=None)]}
        self.assertEqual(contracts.validate("hexes", data), [])

    def test_every_numeric_field_declares_a_unit(self):
        for dataset, spec in contracts.RECORDS.items():
            for name, f in spec.items():
                if f["type"] in ("number", "integer") and not f["unit"]:
                    self.fail(f"{dataset}.{name} has no unit")

    def test_every_dataset_has_a_schema(self):
        for name in ("world", "counties", "hexes", "cities", "lenses", "infrastructure", "hazards",
                     "districts", "nation", "resources", "sources"):
            self.assertIn(name, contracts.SCHEMAS)


if __name__ == "__main__":
    unittest.main()
