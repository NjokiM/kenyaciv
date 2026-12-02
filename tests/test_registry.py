"""Source registry and manifest schema: every source is honest about its status."""

import unittest

from pipeline.core import fetch, registry


class TestManifestSchema(unittest.TestCase):
    def test_valid_entry(self):
        m = {"file.csv": {
            "url": "https://example.org/file.csv",
            "sha256": "a" * 64,
            "bytes": 1234,
            "retrieved": "2026-12-01T16:00:00+00:00",
        }}
        self.assertEqual(fetch.validate_manifest(m), [])

    def test_missing_fields_are_reported(self):
        errs = fetch.validate_manifest({"f": {"url": "u"}})
        self.assertEqual(len(errs), 3)
        self.assertTrue(all("missing" in e for e in errs))

    def test_bad_sha_is_reported(self):
        m = {"f": {"url": "u", "sha256": "xyz", "bytes": 1, "retrieved": "2026-01-01T00:00:00+00:00"}}
        errs = fetch.validate_manifest(m)
        self.assertTrue(any("sha256" in e for e in errs))

    def test_zero_bytes_is_valid_but_negative_is_not(self):
        base = {"url": "u", "sha256": "a" * 64, "retrieved": "2026-01-01T00:00:00+00:00"}
        self.assertEqual(fetch.validate_manifest({"f": {**base, "bytes": 0}}), [])
        errs = fetch.validate_manifest({"f": {**base, "bytes": -1}})
        self.assertTrue(any("bytes" in e for e in errs))

    def test_empty_manifest_is_valid(self):
        self.assertEqual(fetch.validate_manifest({}), [])

    def test_non_object_manifest_is_rejected(self):
        self.assertTrue(fetch.validate_manifest([]))


class TestRegistry(unittest.TestCase):
    def test_all_eight_verified_sources_are_registered(self):
        for sid in ("geoboundaries_adm1", "gadm_kenya", "knbs_census_2019", "knbs_gcp_2017",
                    "ndii_disasters", "worldbank_energy", "srtm_1arcsec", "osm_geofabrik"):
            self.assertIn(sid, registry.SOURCES)

    def test_status_values_are_honest(self):
        for info in registry.SOURCES.values():
            self.assertIn(info.status, ("ready", "needs-prepass", "optional"), info.id)
        self.assertEqual(registry.SOURCES["srtm_1arcsec"].status, "needs-prepass")
        self.assertEqual(registry.SOURCES["osm_geofabrik"].status, "needs-prepass")
        self.assertEqual(registry.SOURCES["worldbank_energy"].status, "optional")

    def test_every_source_declares_a_license_and_homepage(self):
        for info in registry.registry():
            with self.subTest(info.id):
                self.assertTrue(info.license.strip())
                self.assertTrue(info.homepage.startswith("https://"))
                self.assertTrue(info.description.strip())
                self.assertTrue(info.used_for)

    def test_single_file_sources_have_both_url_and_rel_path(self):
        for info in registry.registry():
            if info.status == "ready" and info.url:
                self.assertTrue(info.rel_path, info.id)
                self.assertTrue(info.url.startswith("https://"), info.id)

    def test_registry_is_stable_and_sorted(self):
        ids = [s.id for s in registry.registry()]
        self.assertEqual(ids, sorted(ids))

    def test_registry_serialises_to_plain_json(self):
        import json
        text = json.dumps([s.to_dict() for s in registry.registry()], sort_keys=True)
        self.assertIn("geoboundaries_adm1", text)


if __name__ == "__main__":
    unittest.main()
