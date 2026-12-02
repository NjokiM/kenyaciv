"""KNBS 2019 census county totals (CSV via HDX).

The published CSV wraps most numbers in quotes with thousands separators and
padding spaces, and writes negatives in parentheses. ``parse_number`` handles
those shapes; anything else (blank, "NA", "..") becomes ``None``.
"""

from __future__ import annotations

import csv
import re

from ..core.registry import SOURCES
from ..core.source import Source

SOURCE_ID = "knbs_census_2019"


def parse_number(text: str | None) -> int | float | None:
    """Parse a KNBS cell: ' 1,208,333 ' -> 1208333, '(158,299)' -> -158299."""
    if text is None:
        return None
    s = str(text).strip().replace(",", "").replace(" ", "")
    if not s or s.lower() in {"na", "n/a", "..", "-", "nan"}:
        return None
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1]
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%?", s):
        return None
    s = s.rstrip("%")
    value = float(s) if "." in s else int(s)
    return -value if negative else value


def clean_name(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


class CensusSource(Source):
    def __init__(self):
        super().__init__(SOURCES[SOURCE_ID])

    vintage = "KNBS 2019 Population and Housing Census"

    def fetch(self, force: bool = False) -> None:
        self.download_default(force=force)

    def process(self) -> dict:
        path = self.raw_dir / self.info.rel_path
        counties = []
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                name = (row.get("County") or "").strip()
                if not name:
                    continue
                population = parse_number(row.get("Total_Population19"))
                households = parse_number(row.get("Households"))
                male = parse_number(row.get("Male populatio 2019"))
                female = parse_number(row.get("Female population 2019"))
                land_area = parse_number(row.get("LandArea"))
                published_density = parse_number(row.get("Population Density"))
                density = (published_density if published_density is not None else
                           round(population / land_area, 2)
                           if population is not None and land_area else None)
                counties.append({
                    "name": name,
                    "key": clean_name(name),
                    "population": population,
                    "population_male": male,
                    "population_female": female,
                    "population_intersex": parse_number(row.get("Intersex population 2019")),
                    "households": households,
                    "average_household_size": parse_number(row.get("Av_HH_Size")),
                    "land_area_km2": land_area,
                    "pop_density_per_km2": density,
                    "population_2009": parse_number(row.get("Population in 2009")),
                    "population_change_2009_2019": parse_number(row.get("Pop_change")),
                    "source_id": SOURCE_ID,
                })
        return {"counties": counties}


if __name__ == "__main__":
    source = CensusSource()
    source.save(source.process())
