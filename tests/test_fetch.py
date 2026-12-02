"""core.fetch against a local HTTP server: retries, atomic files, HTML guard, offline, manifest schema."""

import hashlib
import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.core import fetch

BODY = b"county,population\nMombasa,1200000\nNairobi,4400000\n" * 40


class Handler(http.server.BaseHTTPRequestHandler):
    hits: dict = {}

    def log_message(self, *args):
        pass

    def _send(self, code, body=b"", ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _route(self):
        path = self.path
        n = Handler.hits[path] = Handler.hits.get(path, 0) + 1
        if path == "/ok":
            return self._send(200, BODY)
        if path == "/flaky":  # fails twice, then works
            return self._send(503) if n <= 2 else self._send(200, BODY)
        if path == "/down":
            return self._send(500)
        if path == "/missing":
            return self._send(404)
        if path == "/html":
            return self._send(200, b"<html>not found</html>", "text/html; charset=utf-8")
        if path == "/short":  # declares more bytes than it writes, then hangs up
            self.send_response(200)
            self.send_header("Content-Length", str(len(BODY)))
            self.end_headers()
            self.wfile.write(BODY[:10])
            self.close_connection = True
            return
        self._send(404)

    do_GET = _route
    do_HEAD = _route


def setUpModule():
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


class FetchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.hits.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.raw = Path(self.tmp.name)
        patches = [mock.patch.object(fetch, "RAW", self.raw), mock.patch.object(fetch, "BACKOFF", 0.0),
                   mock.patch.object(fetch, "OFFLINE", False)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _dl(self, path, rel="f.csv", **kw):
        try:
            with mock.patch("builtins.print"):
                return fetch.download("src", self.base + path, rel, timeout=5, **kw)
        except urllib.error.HTTPError as exc:
            exc.close()
            raise

    def _leftovers(self):
        return sorted(p.name for p in (self.raw / "src").glob("*")
                      if p.name.endswith((".part", ".tmp")) or p.name.startswith("."))

    def test_download_records_manifest(self):
        dest = self._dl("/ok")
        self.assertEqual(dest.read_bytes(), BODY)
        m = fetch.read_manifest("src")["f.csv"]
        self.assertEqual(m["sha256"], hashlib.sha256(BODY).hexdigest())
        self.assertEqual(m["bytes"], len(BODY))
        self.assertEqual(m["url"], self.base + "/ok")
        self.assertEqual(self._leftovers(), [])

    def test_cached_file_is_not_refetched(self):
        self._dl("/ok")
        self._dl("/ok")
        self.assertEqual(Handler.hits["/ok"], 1)
        self._dl("/ok", force=True)
        self.assertEqual(Handler.hits["/ok"], 2)

    def test_retries_transient_5xx(self):
        dest = self._dl("/flaky")
        self.assertEqual(dest.read_bytes(), BODY)
        self.assertEqual(Handler.hits["/flaky"], 3)

    def test_gives_up_after_retries_and_cleans_up(self):
        with self.assertRaises(urllib.error.HTTPError):
            self._dl("/down")
        self.assertEqual(Handler.hits["/down"], fetch.RETRIES)
        self.assertFalse((self.raw / "src" / "f.csv").exists())
        self.assertEqual(self._leftovers(), [])
        self.assertEqual(fetch.read_manifest("src"), {})

    def test_4xx_is_not_retried(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._dl("/missing")
        self.assertEqual(ctx.exception.code, 404)
        self.assertEqual(Handler.hits["/missing"], 1)

    def test_html_guard_rejects_a_200_error_page(self):
        with self.assertRaises(fetch.UnexpectedContentError):
            self._dl("/html", expect_binary=True)
        self.assertEqual(self._leftovers(), [])

    def test_short_read_is_retried(self):
        # The fixture always cuts the body, so all attempts fail and the partial is removed.
        with self.assertRaises(ConnectionError):
            self._dl("/short")
        self.assertEqual(Handler.hits["/short"], fetch.RETRIES)
        self.assertEqual(self._leftovers(), [])

    def test_offline_refuses_a_missing_file(self):
        with mock.patch.object(fetch, "OFFLINE", True):
            with self.assertRaises(fetch.OfflineError):
                self._dl("/ok")
        self.assertEqual(Handler.hits, {})

    def test_offline_accepts_a_cached_file(self):
        self._dl("/ok")
        with mock.patch.object(fetch, "OFFLINE", True):
            self.assertEqual(self._dl("/ok").read_bytes(), BODY)

    def test_discard_removes_the_file_and_its_manifest_entry(self):
        self._dl("/ok")
        self.assertEqual(len(fetch.read_manifest("src")), 1)
        fetch.discard("src", "f.csv")
        self.assertEqual(fetch.read_manifest("src"), {})
        self.assertFalse((self.raw / "src" / "f.csv").exists())

    def test_manifest_file_is_valid_json_with_sorted_keys(self):
        self._dl("/ok")
        text = fetch.manifest_path("src").read_text()
        self.assertEqual(fetch.validate_manifest(json.loads(text)), [])
        self.assertEqual(list(json.loads(text)["f.csv"]), sorted(fetch.MANIFEST_FIELDS))


if __name__ == "__main__":
    unittest.main()
