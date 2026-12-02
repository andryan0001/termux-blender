import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO / "scripts" / "install.sh"
LOCAL_BIN = Path.home() / ".local" / "bin"
WRAPPER_BLENDER = LOCAL_BIN / "blender"
WRAPPER_52 = LOCAL_BIN / "blender-5.2"


class TestInstallAndWrapper(unittest.TestCase):
    def test_install_aborts_on_bad_sha256(self):
        with tempfile.TemporaryDirectory() as td:
            deb = Path(td) / "blender5-fast_5.3.0_aarch64.deb"
            deb.write_bytes(b"corrupted-deb-payload")
            sums = Path(td) / "SHA256SUMS.txt"
            sums.write_text("0" * 64 + f"  {deb.name}\n")

            r = subprocess.run(
                ["bash", str(INSTALL_SH), "--local-dir", td, "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r.returncode, 0, f"Expected failure on bad checksum, got stdout={r.stdout}")
            self.assertIn("FAILED", (r.stdout + r.stderr).upper())

    def test_install_passes_valid_sha256_dry_run(self):
        with tempfile.TemporaryDirectory() as td:
            deb = Path(td) / "blender5-fast_5.3.0_aarch64.deb"
            payload = b"valid-dummy-deb-payload"
            deb.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            (Path(td) / "SHA256SUMS.txt").write_text(f"{digest}  {deb.name}\n")

            r = subprocess.run(
                ["bash", str(INSTALL_SH), "--local-dir", td, "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("DRY-RUN", r.stdout)
            self.assertIn(deb.name, r.stdout)

    def test_install_mesa_requires_mesa_checksums_and_deb(self):
        with tempfile.TemporaryDirectory() as td:
            bdeb = Path(td) / "blender5-fast_5.3.0_aarch64.deb"
            bdeb.write_bytes(b"blender-deb")
            (Path(td) / "SHA256SUMS.txt").write_text(
                f"{hashlib.sha256(b'blender-deb').hexdigest()}  {bdeb.name}\n"
            )
            # Case 1: --mesa requested when no mesa*.deb exists -> must fail clearly
            r_missing = subprocess.run(
                ["bash", str(INSTALL_SH), "--local-dir", td, "--mesa", "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r_missing.returncode, 0, r_missing.stdout)

            # Case 2: mesa*.deb exists without SHA256SUMS-mesa.txt -> must refuse unverified install
            mdeb = Path(td) / "mesa_26.3.1_aarch64.deb"
            mdeb.write_bytes(b"mesa-deb")
            r_unverified = subprocess.run(
                ["bash", str(INSTALL_SH), "--local-dir", td, "--mesa", "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r_unverified.returncode, 0, r_unverified.stdout)

            # Case 3: valid SHA256SUMS-mesa.txt -> passes dry-run
            (Path(td) / "SHA256SUMS-mesa.txt").write_text(
                f"{hashlib.sha256(b'mesa-deb').hexdigest()}  {mdeb.name}\n"
            )
            r_ok = subprocess.run(
                ["bash", str(INSTALL_SH), "--local-dir", td, "--mesa", "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
            self.assertIn(mdeb.name, r_ok.stdout)

    def test_wrapper_prefers_native_53_without_lse_and_falls_back_to_52_with_lse(self):
        with tempfile.TemporaryDirectory() as td:
            fake_52 = Path(td) / "blender-5.2"
            fake_52.write_text("#!/bin/sh\n")
            fake_52.chmod(0o755)

            # Case 1: only 5.2 present -> must select 5.2 AND preload liblse_emu.so
            env = os.environ.copy()
            env.pop("LD_PRELOAD", None)
            env["BLENDER_SYS_BIN_DIR"] = td
            env["BLENDER_WRAPPER_DRY_RUN"] = "1"
            r52 = subprocess.run([str(WRAPPER_BLENDER), "--version"], env=env, capture_output=True, text=True)
            self.assertEqual(r52.returncode, 0, r52.stderr)
            self.assertIn(f"EXEC={fake_52}", r52.stdout)
            self.assertIn("liblse_emu.so", r52.stdout)

            # Case 2: 5.3 also present -> must select native 5.3 WITHOUT liblse_emu.so
            fake_53 = Path(td) / "blender-5.3"
            fake_53.write_text("#!/bin/sh\n")
            fake_53.chmod(0o755)
            r53 = subprocess.run([str(WRAPPER_BLENDER), "--version"], env=env, capture_output=True, text=True)
            self.assertEqual(r53.returncode, 0, r53.stderr)
            self.assertIn(f"EXEC={fake_53}", r53.stdout)
            self.assertNotIn("liblse_emu.so", r53.stdout)

            # Case 3: explicit blender-5.2 invocation -> still selects 5.2 WITH liblse_emu.so
            rex = subprocess.run([str(WRAPPER_52), "--version"], env=env, capture_output=True, text=True)
            self.assertEqual(rex.returncode, 0, rex.stderr)
            self.assertIn(f"EXEC={fake_52}", rex.stdout)
            self.assertIn("liblse_emu.so", rex.stdout)


if __name__ == "__main__":
    unittest.main()
