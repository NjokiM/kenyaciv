"""ESA WorldCover source: read the coarse class text raster, stdlib only.

``tools/prep_worldcover.py`` turns the 10 m COG plates into a one-character-
per-cell text raster under ``data/interim/`` (class code -> symbol, ``.`` for
"no data"). This module only reads that raster: no TIFF, no GDAL, no numpy in
the runtime path.

Class 0 is **no data**, not a class. It is reported as missing coverage, so a
hex over open ocean shows ``landcover: null`` instead of a fabricated "water".
"""

from __future__ import annotations

from pathlib import Path

from pipeline.core.paths import INTERIM

RASTER = INTERIM / "worldcover_coarse.txt"

# symbol -> (code, label) — mirrors tools/prep_worldcover.py's LEGEND.
CLASSES = {
    "T": (10, "Tree cover"),
    "S": (20, "Shrubland"),
    "G": (30, "Grassland"),
    "C": (40, "Cropland"),
    "B": (50, "Built-up"),
    "V": (60, "Bare / sparse vegetation"),
    "I": (70, "Snow and ice"),
    "W": (80, "Permanent water bodies"),
    "H": (90, "Herbaceous wetland"),
    "M": (95, "Mangroves"),
    "L": (100, "Moss and lichen"),
}
NODATA = "."


class Raster:
    """The coarse land-cover mosaic: bbox, cell size, and rows of symbols."""

    def __init__(self, path: Path = RASTER) -> None:
        self.path = path
        self.bbox: tuple[float, float, float, float] | None = None
        self.cell_deg = 0.0
        self.width = 0
        self.height = 0
        self.row0_lat = 0.0
        self.rows: list[str] = []
        if path.exists():
            self._parse(path)

    def _parse(self, path: Path) -> None:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                body = line[1:].strip()
                parts = body.split()
                if not parts:
                    continue
                if parts[0] == "bbox" and len(parts) >= 5:
                    self.bbox = tuple(float(v) for v in parts[1:5])  # type: ignore[assignment]
                elif parts[0] == "cell_deg" and len(parts) >= 8:
                    self.cell_deg = float(parts[1])
                    self.width = int(parts[3])
                    self.height = int(parts[5])
                    self.row0_lat = float(parts[7])
                continue
            if line:
                self.rows.append(line)
        if self.height and len(self.rows) != self.height:
            raise ValueError(f"{path}: {len(self.rows)} data rows, header says {self.height}")
        if self.rows and self.width and len(self.rows[0]) != self.width:
            raise ValueError(f"{path}: row width {len(self.rows[0])}, header says {self.width}")

    @property
    def available(self) -> bool:
        return bool(self.rows) and self.cell_deg > 0

    def cell_at(self, lon: float, lat: float) -> str:
        """Symbol at (lon, lat), or ``.`` when outside the raster."""
        if not self.available or self.bbox is None:
            return NODATA
        lon0, lat0, lon1, lat1 = self.bbox
        if not (lon0 <= lon <= lon1 and lat0 <= lat <= lat1):
            return NODATA
        col = int((lon - lon0) / self.cell_deg)
        row = int((self.row0_lat - lat) / self.cell_deg)
        if not (0 <= row < len(self.rows) and 0 <= col < self.width):
            return NODATA
        return self.rows[row][col]

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for line in self.rows:
            for ch in line:
                out[ch] = out.get(ch, 0) + 1
        return out


def load() -> Raster:
    return Raster()
