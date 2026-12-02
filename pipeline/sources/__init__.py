"""One module per data source (see pipeline/core/source.py for the contract).

``PROCESSABLE`` is the list of sources the runtime pipeline can turn into
``data/interim/<id>.json``. The OSM, SRTM and WorldCover inputs are *not*
here: they go through the one-off prepasses in ``tools/`` and are read by the
builders directly.
"""

from .census import CensusSource
from .gadm import GadmSource
from .gcp import GcpSource
from .geoboundaries import KenyaCountiesSource

PROCESSABLE = {
    "geoboundaries_adm1": KenyaCountiesSource,
    "gadm_kenya": GadmSource,
    "knbs_census_2019": CensusSource,
    "knbs_gcp_2017": GcpSource,
}

__all__ = ["PROCESSABLE", "CensusSource", "GadmSource", "GcpSource", "KenyaCountiesSource"]
