"""Kenya-specific constants.

One home for the choices that must not be scattered as magic numbers: the hex
size (10 km — about 2,300 hexes inside Kenya), the Albers parameters, and the
currency label used in the UI (KSh as published by KNBS; no invented FX rate).
"""

from __future__ import annotations

HEX_RADIUS_KM = 10.0
CURRENCY = "KSh"
COUNTY_COUNT = 47

# Albers equal-area parameters. Both standard parallels must be on the same
# side of the equator (n = (sin lat1 + sin lat2)/2; n=0 when symmetric, which
# would divide by zero). -4/+6 brackets Kenya's -4.70..+5.43 footprint and
# keeps distortion low across the whole country.
ALBERS = {"lat1": -4.0, "lat2": 6.0, "lat0": 1.0, "lon0": 38.0}

# Known places used for smoke tests and the sample-hexes command.
LANDMARKS = {
    "Nairobi": (36.8219, -1.2921),
    "Mombasa": (39.6682, -4.0435),
    "Turkana (Lodwar)": (34.7833, 3.1167),
    "Mount Kenya": (37.2670, -0.1520),
    "Kisumu": (34.7617, -0.0917),
    "Garissa": (39.6584, -0.4533),
}
