"""kenyaciv — a Civilization-style visualizer of the real Kenya.

The pipeline turns Kenyan open data into the JSON the browser draws:

    pipeline/core/      plumbing: paths, cached downloads, storage, geometry, contracts
    pipeline/sources/   one module per dataset: fetch raw files, process them
    pipeline/build/     combine sources into the datasets in web/data/

Everything here is standard library only. Raster and OSM decoding happen in
one-off scripts under tools/ (see docs/DATA_CONTRACTS.md).
"""

__version__ = "0.1.0"
