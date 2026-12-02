"""KNBS Gross County Product 2017 (current prices), XLSX via stdlib only.

The workbook has one sheet: row 2 holds sector headers, rows 3..49 hold the
47 counties. The published total for Mombasa is 332,122 KSh million; FISIM is
a negative *adjustment* (e.g. -17,026) and is kept exactly as printed, while
a negative value in any other sector is treated as invalid and becomes null.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET

from ..core.registry import SOURCES
from ..core.source import Source

SOURCE_ID = "knbs_gcp_2017"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

# Header spelling in the workbook is broken across lines ("Accom- modation").
SECTORS = {
    "C": "Agriculture, forestry and fishing",
    "D": "Mining and quarrying",
    "E": "Manufacturing",
    "F": "Electricity supply",
    "G": "Water supply; waste collection",
    "H": "Construction",
    "I": "Wholesale and retail trade; repair of motor vehicles",
    "J": "Transport and storage",
    "K": "Accommodation and food service activities",
    "L": "Information and communication",
    "M": "Financial and insurance activities",
    "N": "Real estate activities",
    "O": "Professional, technical and support services",
    "P": "Public administration and defence",
    "Q": "Education",
    "R": "Human health and social work activities",
    "S": "Other service activities",
    "T": "FISIM",
}
TOTAL_COLUMN = "U"


def clean_name(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def column(ref: str) -> str:
    m = re.match(r"([A-Z]+)", ref or "")
    return m.group(1) if m else ""


def read_rows(path) -> list[list[tuple[str, str]]]:
    """XLSX sheet 1 -> rows of (column letter, value) pairs."""
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            strings = ["".join(t.text or "" for t in si.iter(NS + "t"))
                       for si in root.findall(NS + "si")]
        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        rows = []
        for row in root.findall(".//" + NS + "row"):
            cells = []
            for cell in row.findall(NS + "c"):
                v = cell.find(NS + "v")
                if v is None or v.text is None:
                    if cell.get("t") == "inlineStr":
                        text = "".join(t.text or "" for t in cell.iter(NS + "t"))
                    else:
                        continue
                elif cell.get("t") == "s":
                    text = strings[int(v.text)]
                else:
                    text = v.text
                cells.append((column(cell.get("r", "")), text.strip()))
            rows.append(cells)
        return rows


def parse_value(text: str | None) -> float | None:
    if text is None:
        return None
    s = text.replace(",", "").strip()
    if not s or not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", s):
        return None
    return float(s) if "." in s else int(s)


class GcpSource(Source):
    vintage = "KNBS Gross County Product 2017, current prices"

    def __init__(self):
        super().__init__(SOURCES[SOURCE_ID])

    def fetch(self, force: bool = False) -> None:
        self.download_default(force=force)

    def process(self) -> dict:
        rows = read_rows(self.raw_dir / self.info.rel_path)
        counties = []
        # Data rows start after the two header rows; a row qualifies when it
        # has a county name and a published total.
        for cells in rows:
            values = dict(cells)
            name = values.get("B", "")
            total = parse_value(values.get(TOTAL_COLUMN))
            if not name or total is None:
                continue
            sectors = {}
            for col, label in SECTORS.items():
                value = parse_value(values.get(col))
                if value is not None and value < 0 and label != "FISIM":
                    value = None
                sectors[label] = value
            counties.append({
                "name": name,
                "key": clean_name(name),
                "published_county_code": parse_value(values.get("A")),
                "gcp_total_ksh_m": total,
                "gcp_sectors": sectors,
                "source_id": SOURCE_ID,
            })
        return {"counties": counties}


if __name__ == "__main__":
    source = GcpSource()
    source.save(source.process())
