"""The contract every data source implements.

A source does two things:

* ``fetch``   – download raw files (cached; see core.fetch)
* ``process`` – turn raw files into a tidy JSON-able dict, saved as
                data/interim/<id>.json

Sources know nothing about hexes, cities or the UI. Combining sources into
what the map shows is the job of the builders in pipeline/build/.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import fetch
from .paths import RAW
from .store import save_interim


@dataclass(frozen=True)
class SourceInfo:
    id: str
    title: str
    publisher: str
    homepage: str
    license: str
    description: str
    used_for: list[str] = field(default_factory=list)
    status: str = "ready"  # ready | needs-prepass | optional
    url: str = ""  # canonical download URL ("" for tile sets / API collections)
    rel_path: str = ""  # cached filename under data/raw/<id>/
    retrieval_notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class Source:
    info: SourceInfo
    vintage: str = ""  # publication vintage recorded in the interim file

    def __init__(self, info: SourceInfo | None = None):
        if info is not None:
            self.info = info

    @property
    def id(self) -> str:
        return self.info.id

    @property
    def raw_dir(self) -> Path:
        return RAW / self.id

    @property
    def offline(self) -> bool:
        """True under --offline: use cached files only and skip discovery requests."""
        return fetch.OFFLINE

    def download(
        self, url: str, rel_path: str, *, force: bool = False, headers: dict | None = None,
        expect_binary: bool = False,
    ) -> Path:
        return fetch.download(self.id, url, rel_path, force=force, headers=headers, expect_binary=expect_binary)

    def download_default(self, *, force: bool = False) -> Path:
        """Download the registry's canonical single-file source."""
        if not self.info.url or not self.info.rel_path:
            raise ValueError(f"{self.id}: registry entry has no single canonical url/rel_path")
        return self.download(self.info.url, self.info.rel_path, force=force)

    def discard(self, rel_path: str) -> None:
        """Forget a bad cached file (and its manifest entry) so the next fetch retries it."""
        fetch.discard(self.id, rel_path)

    def fetch(self, force: bool = False) -> None:
        raise NotImplementedError

    def save(self, data: dict) -> None:
        """Write processed data to ``data/interim/<id>.json``.

        Deliberately separate from :meth:`process`: parsing is a pure
        function of the raw file, writing is a pipeline action. A test (or a
        fixture) can therefore parse a synthetic file without touching the
        real interim store — otherwise a test that parses a toy county would
        silently overwrite the real data and the next build would publish
        nulls for every county.
        """
        payload = dict(data)
        payload.setdefault("_files", [self.info.rel_path] if self.info.rel_path else [])
        save_interim(self.id, payload, vintage=self.vintage or None)

    def process(self) -> dict:
        """Return processed data.

        May include "vintage" (e.g. "KNBS 2019 census") and "_files" (raw files
        actually used, relative to data/raw/<id>/; the Almanac cites only those).
        """
        raise NotImplementedError
