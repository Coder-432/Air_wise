"""Release metadata stays consistent, and the running server reports its version."""

import json
import re
import unittest
from pathlib import Path

from airwise import __version__

from .helpers import ServerCase

ROOT = Path(__file__).resolve().parent.parent


class VersionTests(unittest.TestCase):
    def test_all_manifests_agree(self):
        pyproject = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text("utf-8"), re.M)
        self.assertEqual(pyproject.group(1), __version__)
        self.assertEqual(json.loads((ROOT / "package.json").read_text("utf-8"))["version"], __version__)

    def test_changelog_describes_this_version(self):
        self.assertIn(f"## {__version__}", (ROOT / "CHANGELOG.md").read_text("utf-8"))


class HealthVersionTests(ServerCase):
    def test_health_reports_the_version(self):
        status, _, body = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["version"], __version__)


if __name__ == "__main__":
    unittest.main()
