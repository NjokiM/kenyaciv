"""The data contracts of kenyaciv.

Every dataset the pipeline writes has a schema here, and every schema is
enforced by :func:`validate` before a byte reaches ``web/data/``. The rules
are deliberately strict, because the whole point of the project is that every
number on screen can be traced back to a source file:

* **Unknown is ``null``.** A value that was not measured (or not published)
  is ``None`` in Python and ``null`` in JSON. It is *never* silently turned
  into ``0``. Zero means "measured, and it is zero".
* **Units are declared, not guessed.** Every numeric field names its unit in
  the schema (``KSh million``, ``people``, ``m``, ``USD``, …).
* **Provenance is mandatory.** Every record that carries a number carries a
  ``source_id`` pointing at an entry in the source registry (``sources.json``).

The schemas are plain dicts so that the whole thing stays stdlib-only and
readable without a schema library.
"""

from __future__ import annotations

from typing import Any

# --- field helpers ---------------------------------------------------------


def _f(type_: str, *, required: bool = True, nullable: bool = True, unit: str = "", doc: str = "") -> dict:
    return {"type": type_, "required": required, "nullable": nullable, "unit": unit, "doc": doc}


STR = lambda required=True, nullable=False, doc="": _f(  # noqa: E731
    "string", required=required, nullable=nullable, doc=doc
)
NUM = lambda required=True, nullable=True, unit="", doc="": _f(  # noqa: E731
    "number", required=required, nullable=nullable, unit=unit, doc=doc
)
INT = lambda required=True, nullable=True, unit="", doc="": _f(  # noqa: E731
    "integer", required=required, nullable=nullable, unit=unit, doc=doc
)
OBJ = lambda required=True, nullable=True, doc="": _f("object", required=required, nullable=nullable, doc=doc)  # noqa: E731
ARR = lambda required=True, nullable=True, doc="": _f("array", required=required, nullable=nullable, doc=doc)  # noqa: E731

META = {
    "generated": STR(doc="UTC ISO timestamp of the build"),
    "generator": STR(required=False, doc="pipeline version string"),
    "sources": ARR(required=False, doc="source ids used by this dataset"),
}

# --- record schemas --------------------------------------------------------

COUNTY = {
    "id": STR(doc="stable county id, e.g. KE-30 (geoBoundaries shapeISO)"),
    "name": STR(doc="official county name"),
    "slug": STR(doc="url-safe name"),
    "code": STR(required=False, nullable=True, doc="KNBS county code"),
    "area_km2": NUM(unit="km2", doc="area computed from the projected geometry"),
    "centroid": ARR(doc="[lon, lat] of the county centroid"),
    "bbox": ARR(doc="[min_lon, min_lat, max_lon, max_lat]"),
    "population": INT(nullable=True, unit="people", doc="KNBS 2019 census"),
    "population_male": INT(nullable=True, unit="people"),
    "population_female": INT(nullable=True, unit="people"),
    "households": INT(nullable=True, unit="households"),
    "pop_density_per_km2": NUM(nullable=True, unit="people/km2"),
    "gcp_total_ksh_m": NUM(nullable=True, unit="KSh million", doc="KNBS GCP 2017, current prices"),
    "gcp_sectors": OBJ(nullable=True, doc="sector -> value in KSh million"),
    "hazards": OBJ(nullable=True, doc="disaster counts for this county"),
    "elevation_m": NUM(nullable=True, unit="m"),
    "source_id": STR(doc="provenance"),
}

HEX = {
    "id": INT(nullable=False, unit="index", doc="hex index in the grid"),
    "col": INT(nullable=False, unit="index"),
    "row": INT(nullable=False, unit="index"),
    "x": NUM(nullable=False, unit="map km"),
    "y": NUM(nullable=False, unit="map km"),
    "lon": NUM(nullable=True, unit="degrees"),
    "lat": NUM(nullable=True, unit="degrees"),
    "county_id": STR(required=False, nullable=True, doc="county the hex centre falls in"),
    "county_share": NUM(required=False, nullable=True, unit="0..1", doc="share of the hex inside county_id"),
    "elevation_m": NUM(nullable=True, unit="m"),
    "slope_deg": NUM(nullable=True, unit="degrees"),
    "landcover": OBJ(nullable=True, doc="land cover class fractions"),
    "source_id": STR(doc="provenance"),
}

CITY = {
    "id": STR(doc="stable id"),
    "name": STR(),
    "kind": STR(doc="capital | city | town | settlement"),
    "county_id": STR(required=False, nullable=True),
    "lon": NUM(nullable=True, unit="degrees"),
    "lat": NUM(nullable=True, unit="degrees"),
    "x": NUM(nullable=False, unit="map km"),
    "y": NUM(nullable=False, unit="map km"),
    "population": INT(nullable=True, unit="people"),
    "source_id": STR(),
}

LENS = {
    "id": STR(),
    "title": STR(),
    "group": STR(doc="lens group shown in the picker"),
    "unit": STR(doc="unit of the values, '' when dimensionless"),
    "format": STR(doc="int | float | ksh | percent | area"),
    "description": STR(required=False),
    "source_id": STR(),
    "source_label": STR(required=False),
    "min": NUM(nullable=True, unit="lens unit", doc="minimum of the value domain"),
    "max": NUM(nullable=True, unit="lens unit", doc="maximum of the value domain"),
    "values": OBJ(doc="hex id (string) -> number | null"),
    "county_values": OBJ(required=False, doc="county id -> number | null"),
    "national": NUM(required=False, nullable=True, unit="lens unit", doc="national total, when the lens has one"),
}

EVENT = {
    "id": STR(),
    "type": STR(doc="event type as published"),
    "date": STR(required=False, nullable=True, doc="ISO date when known"),
    "county_id": STR(required=False, nullable=True),
    "county_name": STR(required=False, nullable=True, doc="name as printed in the source"),
    "deaths": INT(nullable=True, unit="people"),
    "losses_usd": NUM(nullable=True, unit="USD"),
    "lon": NUM(nullable=True, unit="degrees"),
    "lat": NUM(nullable=True, unit="degrees"),
    "source_id": STR(),
}

ROAD = {
    "id": STR(),
    "name": STR(required=False, nullable=True),
    "kind": STR(doc="motorway | trunk | primary | secondary | rail | …"),
    "length_km": NUM(nullable=True, unit="km"),
    "points": ARR(doc="flat list of [x, y] map-km pairs"),
    "source_id": STR(),
}

AIRPORT = {
    "id": STR(),
    "name": STR(),
    "iata": STR(required=False, nullable=True),
    "kind": STR(doc="international | regional | airstrip"),
    "lon": NUM(nullable=True, unit="degrees"),
    "lat": NUM(nullable=True, unit="degrees"),
    "x": NUM(nullable=False, unit="map km"),
    "y": NUM(nullable=False, unit="map km"),
    "source_id": STR(),
}

PARK = {
    "id": STR(),
    "name": STR(),
    "designation": STR(doc="OSM protect_class / leisure tag value"),
    "rings": ARR(doc="list of rings; each ring is a list of [x, y] map-km pairs"),
    "area_km2": NUM(nullable=True, unit="km2", doc="shoelace area of the outer ring"),
    "source_id": STR(),
}

DISTRICT = {
    "id": STR(),
    "name": STR(),
    "county_id": STR(required=False, nullable=True),
    "gcp_total_ksh_m": NUM(nullable=True, unit="KSh million"),
    "gcp_sectors": OBJ(nullable=True, doc="sector -> KSh million"),
    "population": INT(nullable=True, unit="people"),
    "source_id": STR(),
}

INDICATOR = {
    "id": STR(),
    "title": STR(),
    "year": STR(required=False, nullable=True),
    "value": NUM(nullable=True, unit="see unit"),
    "unit": STR(required=False, nullable=True),
    "scope": STR(doc="national | county"),
    "source_id": STR(),
}

CATALOG_LENS = {
    "id": STR(),
    "title": STR(),
    "group": STR(doc="lens group shown in the picker"),
    "group_title": STR(),
    "unit": STR(doc="unit of the values, '' when dimensionless"),
    "format": STR(doc="int | float | ksh | percent | area"),
    "description": STR(required=False),
    "source_id": STR(),
    "source_label": STR(required=False),
    "min": NUM(required=False, nullable=True, unit="lens unit"),
    "max": NUM(required=False, nullable=True, unit="lens unit"),
    "national": NUM(required=False, nullable=True, unit="lens unit"),
    "ramp": STR(doc="sequential | diverging | categorical"),
    "legend": ARR(required=False, nullable=True, doc="published legend for categorical lenses"),
    "order": INT(required=False, nullable=True, unit="index"),
}

# --- dataset schemas -------------------------------------------------------

SCHEMAS: dict[str, dict] = {
    "world": {
        "description": "projection, grid and build metadata",
        "top": {
            "meta": OBJ(),
            "projection": OBJ(doc="albers parameters + map km bounds"),
            "grid": OBJ(doc="hex grid parameters"),
            "bounds": OBJ(doc="lon/lat bounds of the country"),
        },
    },
    "counties": {
        "description": "the 47 counties",
        "top": {"meta": OBJ(), "counties": ARR(doc="list of county records")},
        "record": "county",
    },
    "hexes": {
        "description": "every hex of the grid",
        "top": {"meta": OBJ(), "hexes": ARR(doc="list of hex records")},
        "record": "hex",
    },
    "cities": {
        "description": "cities and towns",
        "top": {"meta": OBJ(), "cities": ARR(doc="list of city records")},
        "record": "city",
    },
    "lenses": {
        "description": "the map lenses and their values",
        "top": {"meta": OBJ(), "lenses": ARR(doc="list of lens records")},
        "record": "lens",
    },
    "infrastructure": {
        "description": "roads, rail, airports and parks",
        "top": {"meta": OBJ(), "roads": ARR(), "airports": ARR(), "parks": ARR()},
        # One record schema per list: a road has a length, an airport does not.
        "records": {"roads": "road", "airports": "airport", "parks": "park"},
    },
    "hazards": {
        "description": "natural disaster events",
        "top": {"meta": OBJ(), "events": ARR(), "by_county": OBJ()},
        "record": "event",
    },
    "districts": {
        "description": "sub-county (GADM level 2) specialisation",
        "top": {"meta": OBJ(), "districts": ARR()},
        "record": "district",
    },
    "nation": {
        "description": "national indicators",
        "top": {"meta": OBJ(), "indicators": ARR()},
        "record": "indicator",
    },
    "resources": {
        "description": "national resource indicators",
        "top": {"meta": OBJ(), "resources": ARR()},
        "record": "indicator",
    },
    "sources": {
        "description": "source registry with licences and provenance",
        "top": {"sources": ARR()},
    },
    "catalog": {
        "description": "the lens picker payload plus the national roll-up",
        "top": {"meta": OBJ(), "groups": ARR(), "lenses": ARR(), "nation": OBJ()},
        "records": {"lenses": "catalog_lens"},
    },
}

RECORDS: dict[str, dict] = {
    "county": COUNTY,
    "hex": HEX,
    "city": CITY,
    "lens": LENS,
    "event": EVENT,
    "road": ROAD,
    "airport": AIRPORT,
    "park": PARK,
    "district": DISTRICT,
    "indicator": INDICATOR,
    "catalog_lens": CATALOG_LENS,
}


# --- validation ------------------------------------------------------------


def _type_ok(value: Any, type_: str) -> bool:
    if type_ == "string":
        return isinstance(value, str)
    if type_ == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_ == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_ == "object":
        return isinstance(value, dict)
    if type_ == "array":
        return isinstance(value, list)
    if type_ == "boolean":
        return isinstance(value, bool)
    return False


def validate_record(record: Any, spec: dict, where: str) -> list[str]:
    """Check one record against a field spec. Returns a list of error strings."""
    errs: list[str] = []
    if not isinstance(record, dict):
        return [f"{where}: expected an object, got {type(record).__name__}"]
    for name, f in spec.items():
        if name not in record:
            if f["required"]:
                errs.append(f"{where}.{name}: missing required field")
            continue
        value = record[name]
        if value is None:
            if not f["nullable"]:
                errs.append(f"{where}.{name}: null is not allowed here")
            continue
        if not _type_ok(value, f["type"]):
            errs.append(f"{where}.{name}: expected {f['type']}, got {type(value).__name__}")
        if f["type"] in ("number", "integer") and f["required"] and not f["unit"]:
            errs.append(f"{where}.{name}: numeric fields must declare a unit")
    # provenance: any record with numbers needs a source_id
    has_numbers = any(
        isinstance(record.get(n), (int, float)) and not isinstance(record.get(n), bool)
        for n in spec
        if n in record and spec[n]["type"] in ("number", "integer")
    )
    if has_numbers and "source_id" not in record:
        errs.append(f"{where}: record carries numbers but no source_id")
    return errs


def validate(dataset: str, data: Any) -> list[str]:
    """Validate a whole dataset against its schema. Returns a list of errors (empty = valid)."""
    schema = SCHEMAS.get(dataset)
    if schema is None:
        return [f"unknown dataset '{dataset}'"]
    errs: list[str] = []
    if not isinstance(data, dict):
        return [f"{dataset}: expected an object at the top level"]
    for name, f in schema["top"].items():
        if name not in data:
            if f["required"]:
                errs.append(f"{dataset}.{name}: missing required key")
            continue
        value = data[name]
        if value is None:
            if not f["nullable"]:
                errs.append(f"{dataset}.{name}: null is not allowed here")
            continue
        if not _type_ok(value, f["type"]):
            errs.append(f"{dataset}.{name}: expected {f['type']}, got {type(value).__name__}")
    per_list = schema.get("records")  # optional: {list_name: record_key}
    record_key = schema.get("record")
    if per_list or record_key:
        for list_name in schema["top"]:
            if list_name == "meta":
                continue
            key = per_list.get(list_name) if per_list else record_key
            if not key:
                continue
            spec = RECORDS[key]
            rows = data.get(list_name)
            if isinstance(rows, list):
                for i, row in enumerate(rows):
                    errs.extend(validate_record(row, spec, f"{dataset}.{list_name}[{i}]"))
    return errs


def required_units(dataset: str) -> dict[str, str]:
    """Map of field -> unit for the record schema of `dataset` (for docs/tests)."""
    record_key = SCHEMAS.get(dataset, {}).get("record")
    if not record_key:
        return {}
    return {n: f["unit"] for n, f in RECORDS[record_key].items() if f["type"] in ("number", "integer")}
