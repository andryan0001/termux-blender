import importlib
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO / "scripts"
SCRIPT = SCRIPTS_DIR / "pick-latest-tag.py"


class TestPickLatestTag(unittest.TestCase):
    def _import_mod(self):
        sys.path.insert(0, str(SCRIPTS_DIR))
        return importlib.import_module("pick-latest-tag")

    def test_numeric_semver_ordering(self):
        mod = self._import_mod()
        sample = "\n".join([
            "aaa\trefs/tags/v5.2.5",
            "bbb\trefs/tags/v5.3.0",
            "ccc\trefs/tags/v5.9.2",
            "ddd\trefs/tags/v5.10.0",
        ])
        self.assertEqual(mod.pick_latest_v5(sample), "5.10.0")

    def test_ignores_prereleases_and_peeled_tags(self):
        mod = self._import_mod()
        sample = "\n".join([
            "aaa\trefs/tags/v4.5.14",
            "bbb\trefs/tags/v5.3.0",
            "ccc\trefs/tags/v5.3.0^{}",
            "ddd\trefs/tags/v5.4.0-rc1",
            "eee\trefs/tags/v5.4.0-alpha",
            "fff\trefs/tags/v5.4.0-beta2",
        ])
        self.assertEqual(mod.pick_latest_v5(sample), "5.3.0")

    def test_empty_returns_none_and_cli_exits_1(self):
        mod = self._import_mod()
        self.assertIsNone(mod.pick_latest_v5(""))
        r = subprocess.run([sys.executable, str(SCRIPT)], input="aaa\trefs/tags/v5.4.0-rc1\n", capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)

    def test_cli_prints_highest_stable_version(self):
        r = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input="aaa\trefs/tags/v5.2.5\nbbb\trefs/tags/v5.3.0\nccc\trefs/tags/v5.4.0-rc1\n",
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "5.3.0")


if __name__ == "__main__":
    unittest.main()
