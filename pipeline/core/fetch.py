"""Cached downloads with provenance.

Every file a source downloads lands in data/raw/<source_id>/ and is recorded in
that folder's manifest.json (url, sha256, bytes, retrieved). The manifest feeds
the in-app "Almanac", so every number on screen can be traced back to an exact
file.

Downloads are retried (RETRIES attempts, exponential backoff) on network errors,
timeouts and HTTP 5xx; a failed attempt never leaves a partial file behind.
OFFLINE (set by `python -m pipeline ... --offline`) means "use only what is
cached": download() of a missing file raises OfflineError.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .paths import RAW
from .store import atomic_write_text

USER_AGENT = "kenyaciv/0.1 (open data pipeline)"
OFFLINE = False  # set by the CLI's --offline flag
RETRIES = 3  # total attempts per download
BACKOFF = 2.0  # seconds before the 2nd attempt; doubles each time

# Every manifest entry must have these keys – checked by validate_manifest().
MANIFEST_FIELDS = ("url", "sha256", "bytes", "retrieved")


class OfflineError(RuntimeError):
    """A network request was needed while running with --offline."""


class UnexpectedContentError(RuntimeError):
    """The server answered 200 but with an HTML page instead of the expected file."""


def _request(url: str, method: str = "GET", headers: dict | None = None) -> urllib.request.Request:
    return urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})


def _retryable(exc: BaseException) -> bool:
    """True for transient failures: HTTP 5xx, connection problems and timeouts (not 4xx)."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def url_exists(url: str, timeout: int = 30) -> bool:
    """True if the server has `url`. Tries HEAD, then a 1-byte ranged GET."""
    if OFFLINE:
        raise OfflineError(f"--offline: cannot check {url}")
    for method, headers in (("HEAD", None), ("GET", {"Range": "bytes=0-0"})):
        try:
            with urllib.request.urlopen(_request(url, method, headers), timeout=timeout) as r:
                if r.status in (200, 206):
                    return True
        except urllib.error.HTTPError as exc:
            exc.close()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
    return False


def manifest_path(source_id: str) -> Path:
    return RAW / source_id / "manifest.json"


def read_manifest(source_id: str) -> dict:
    p = manifest_path(source_id)
    return json.loads(p.read_text()) if p.exists() else {}


def validate_manifest(manifest: dict) -> list[str]:
    """Check a manifest against the provenance schema. Empty list means valid."""
    errs: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest must be an object"]
    for rel, entry in manifest.items():
        if not isinstance(entry, dict):
            errs.append(f"{rel}: entry must be an object")
            continue
        for field in MANIFEST_FIELDS:
            if field not in entry:
                errs.append(f"{rel}: missing {field}")
        sha = entry.get("sha256")
        if sha is not None and (not isinstance(sha, str) or len(sha) != 64):
            errs.append(f"{rel}: sha256 must be a 64-character hex digest")
        size = entry.get("bytes")
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
            errs.append(f"{rel}: bytes must be a non-negative integer")
        stamp = entry.get("retrieved")
        if stamp is not None and (not isinstance(stamp, str) or "T" not in stamp):
            errs.append(f"{rel}: retrieved must be an ISO UTC timestamp")
    return errs


def _fetch_to(url: str, tmp: Path, timeout: int, headers: dict | None, expect_binary: bool) -> tuple[str, int]:
    """One download attempt into `tmp`. Returns (sha256 hex, size).

    A body shorter than the declared Content-Length raises ConnectionError, so
    the attempt is retried instead of cached.
    """
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(_request(url, headers=headers), timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        length = resp.headers.get("Content-Length")
        identity = not resp.headers.get("Content-Encoding")
        if expect_binary and ctype.startswith("text/html"):
            raise UnexpectedContentError(f"{url} returned an HTML page (Content-Type {ctype!r}), not a data file")
        with open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if length and identity and length.strip().isdigit() and size != int(length):
        raise ConnectionError(f"short read: got {size} of {length} bytes from {url}")
    return digest.hexdigest(), size


def download(
    source_id: str,
    url: str,
    rel_path: str,
    *,
    force: bool = False,
    timeout: int = 600,
    headers: dict | None = None,
    expect_binary: bool = False,
) -> Path:
    """Download `url` to data/raw/<source_id>/<rel_path> unless already cached."""
    dest = RAW / source_id / rel_path
    if dest.exists() and not force:
        return dest
    if OFFLINE:
        raise OfflineError(f"--offline: {source_id}/{rel_path} is not cached ({url})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    print(f"    ↓ {url}")
    for n in range(1, RETRIES + 1):
        try:
            sha, size = _fetch_to(url, tmp, timeout, headers, expect_binary)
            break
        except BaseException as exc:
            tmp.unlink(missing_ok=True)
            if n == RETRIES or not _retryable(exc):
                raise
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            wait = BACKOFF * 2 ** (n - 1)
            print(f"      attempt {n} failed ({exc}); retrying in {wait:g}s")
            time.sleep(wait)
    tmp.replace(dest)

    manifest = read_manifest(source_id)
    manifest[rel_path] = {
        "url": url,
        "sha256": sha,
        "bytes": size,
        "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))
    print(f"      {size / 1e6:.1f} MB")
    return dest


def discard(source_id: str, rel_path: str) -> None:
    """Delete a bad cached download and its manifest entry, so the next fetch retries it."""
    (RAW / source_id / rel_path).unlink(missing_ok=True)
    manifest = read_manifest(source_id)
    if manifest.pop(rel_path, None) is not None:
        atomic_write_text(manifest_path(source_id), json.dumps(manifest, indent=2, sort_keys=True))
