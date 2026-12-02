import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class TestRecipesAndWorkflows(unittest.TestCase):
    def test_blender_recipe_disables_outline_atomics_and_tracks_direct_deps(self):
        build_sh = (REPO / "packages" / "blender5-fast" / "build.sh").read_text()
        self.assertIn("-mno-outline-atomics", build_sh)
        self.assertIn("-DWITH_FFTW3=OFF", build_sh)
        self.assertIn("fmt", build_sh)
        self.assertIn("libgmp", build_sh)
        self.assertFalse(
            (REPO / "packages" / "blender5-fast" / "ffmpeg-9.patch").exists(),
            "Stale ffmpeg-9.patch should be removed for Blender 5.3.0",
        )

    def test_build_workflow_avoids_login_bash_host_python_and_unsafe_dpkg_fallback(self):
        wf = (REPO / ".github" / "workflows" / "build.yml").read_text()
        self.assertNotIn("login bash -lc", wf)
        self.assertIn("login -c", wf)
        self.assertNotIn("/tmp/ver.txt", wf)
        self.assertNotIn("dpkg -i", wf)
        self.assertIn("apt-get install -y", wf)
        # verify-armv80.py must run inside termux-docker (host python3 is purged by free-space.sh)
        self.assertNotIn("\n          python3 scripts/verify-armv80.py", wf)
        self.assertIn("verify-armv80.py", wf)


if __name__ == "__main__":
    unittest.main()
