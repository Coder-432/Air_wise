import gzip
import os
import tempfile
import unittest
from pathlib import Path

from airwise.static import StaticFiles


class StaticFilesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "public"
        self.root.mkdir()
        (self.root / "index.html").write_text("<p>hi</p>" * 200)
        (self.root / "tiny.txt").write_text("x")
        (self.root / "app.pyc").write_bytes(b"\x00")
        (self.root / ".env").write_text("SECRET=1")
        (self.root / ".hidden").mkdir()
        (self.root / ".hidden" / "a.txt").write_text("no")
        (self.base / "outside.txt").write_text("secret")
        self.files = StaticFiles(self.root)

    def test_file_removed_after_lookup_is_a_miss(self):
        self.files.resolve = lambda url_path: self.root / "gone.txt"  # type: ignore[method-assign]
        self.assertIsNone(self.files.get("/gone.txt"))

    def test_serves_index_and_known_types(self):
        asset = self.files.get("/")
        self.assertIsNotNone(asset)
        self.assertTrue(asset.content_type.startswith("text/html"))
        self.assertIsNotNone(self.files.get("/tiny.txt"))

    def test_blocks_everything_that_is_not_a_public_file(self):
        for path in ("/../outside.txt", "/..%2foutside.txt", "/a/../../outside.txt", "/.env", "/.hidden/a.txt",
                     "/app.pyc", "/missing.html", "/\\..\\outside.txt", "/index.html\x00.txt", "/public", "//etc/passwd"):
            self.assertIsNone(self.files.get(path), path)

    def test_symlink_escape_is_blocked(self):
        link = self.root / "leak.txt"
        try:
            os.symlink(self.base / "outside.txt", link)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertIsNone(self.files.get("/leak.txt"))

    def test_gzip_only_when_worthwhile_and_round_trips(self):
        big = self.files.get("/index.html")
        self.assertIsNotNone(big.gzipped)
        self.assertEqual(gzip.decompress(big.gzipped), big.body)
        self.assertLess(len(big.gzipped), len(big.body))
        self.assertIsNone(self.files.get("/tiny.txt").gzipped)

    def test_cache_refreshes_when_file_changes(self):
        first = self.files.get("/tiny.txt")
        self.assertIs(self.files.get("/tiny.txt"), first)  # served from memory
        path = self.root / "tiny.txt"
        path.write_text("changed")
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000))
        second = self.files.get("/tiny.txt")
        self.assertEqual(second.body, b"changed")
        self.assertNotEqual(first.etag, second.etag)


if __name__ == "__main__":
    unittest.main()
