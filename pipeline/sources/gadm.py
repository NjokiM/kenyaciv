"""GADM Kenya ADM1/ADM2: county codes and the 290 constituencies.

GADM is used for two things geoBoundaries does not give us:

* ``CC_1`` — the KNBS county code, used to crosswalk county names to the
  2019 census and the 2017 GCP workbook.
* ADM2 polygons — the constituencies behind the ``districts`` lens. GADM 4.1
  prints their ``NAME_2`` as numeric codes ("805"), so ``GID_2`` is the stable
  id and the code stays in the label.

The upstream files are zipped GeoJSON; we read them straight from the cached
zips with the stdlib. GADM is CC BY-NC-SA — see sources.json.
"""

from __future__ import annotations

import json
import zipfile

from pipeline.core import geo, mapspec

from ..core.registry import SOURCES
from ..core.source import Source
from ..core.store import load_interim
from .geoboundaries import (KenyaCountiesSource, polygon_area, polygon_centroid,
                            polygons_of, slugify)

SOURCE_ID = "gadm_kenya"
ADM1_ZIP = "gadm41_KEN_1.json.zip"
ADM2_ZIP = "gadm41_KEN_2.json.zip"


def load_zip_features(path) -> list[dict]:
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".json"))
        with z.open(name) as fh:
            return json.load(fh)["features"]


class GadmSource(Source):
    vintage = "GADM 4.1 (2022)"

    def __init__(self):
        super().__init__(SOURCES[SOURCE_ID])

    def fetch(self, force: bool = False) -> None:
        for rel, url in [
            (ADM1_ZIP, "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_KEN_1.json.zip"),
            (ADM2_ZIP, "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_KEN_2.json.zip"),
        ]:
            self.download(url, rel, force=force)

    def process(self) -> dict:
        projection, _ = mapspec.map_spec()
        adm1 = load_zip_features(self.raw_dir / ADM1_ZIP)
        adm2 = load_zip_features(self.raw_dir / ADM2_ZIP)
        try:
            counties = load_interim("geoboundaries_adm1")["counties"]
        except FileNotFoundError:
            counties = KenyaCountiesSource().process()["counties"]

        def clean(s: str) -> str:
            return "".join(c for c in s.lower() if c.isalnum())

        county_ids = {clean(c["name"]): c["id"] for c in counties}
        county_ids[clean("Tharaka-Nithi")] = county_ids.get(clean("Tharaka"))  # GADM name
        # Crosswalk GADM NAME_1 -> KNBS county code, then to the geoBoundaries
        # id later (by name; their KE-xx numbers are alphabetical, not KNBS).
        codes = {}
        for f in adm1:
            p = f["properties"]
            codes[p["NAME_1"].strip()] = {
                "knbs_code": p["CC_1"],
                "gadm_id": p["GID_1"],
                "iso_1": p["ISO_1"],
            }
        code_by_clean = {clean(name): info for name, info in codes.items()}
        districts = []
        for f in adm2:
            p = f["properties"]
            county_name = p["NAME_1"].strip()
            polys_km = [
                [[projection(lon, lat) for lon, lat in ring] for ring in poly]
                for poly in polygons_of(f["geometry"])
            ]
            area = sum(polygon_area(poly) for poly in polys_km)
            weights = [polygon_area(poly) for poly in polys_km]
            total = sum(weights) or 1.0
            cx = cy = 0.0
            for poly, w in zip(polys_km, weights):
                px, py = polygon_centroid(poly)
                cx += px * w
                cy += py * w
            lon, lat = projection.inverse(cx / total, cy / total)
            name2 = str(p["NAME_2"]).strip()
            label = f"Constituency {name2}" if name2.isdigit() else name2
            districts.append({
                "id": p["GID_2"],
                "name": label,
                "slug": slugify(label),
                "constituency_code": name2 if name2.isdigit() else None,
                "county_name": county_name,
                "county_id": county_ids.get(clean(county_name)),
                "county_code": code_by_clean.get(clean(county_name), {}).get("knbs_code"),
                "area_km2": round(area, 2),
                "centroid": [round(lon, 6), round(lat, 6)],
                "population": None,
                "gcp_total_ksh_m": None,
                "gcp_sectors": None,
                "source_id": SOURCE_ID,
            })
        return {"county_codes": codes, "districts": districts}

    def save(self, data: dict) -> None:
        payload = dict(data)
        payload["_files"] = [ADM1_ZIP, ADM2_ZIP]
        super().save(payload)


if __name__ == "__main__":
    source = GadmSource()
    source.save(source.process())
