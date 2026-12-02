import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "packages" / "mesa-fast" / "apply-mesa-o3.sh"

SAMPLE_MESA_BUILD_SH = """\
TERMUX_PKG_VERSION="26.3.1"
TERMUX_PKG_EXTRA_CONFIGURE_ARGS="
-Dgbm=enabled
-Dgallium-drivers=llvmpipe,softpipe,virgl,zink
"

termux_step_pre_configure() {
\tlocal _vk_drivers="swrast,virtio"
\tTERMUX_PKG_EXTRA_CONFIGURE_ARGS+=" -Dvulkan-drivers=$_vk_drivers"
}
"""


class TestMesaOverride(unittest.TestCase):
    def test_injects_o3_armv80_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "build.sh"
            target.write_text(SAMPLE_MESA_BUILD_SH)

            r1 = subprocess.run(["bash", str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            once = target.read_text()
            self.assertIn("-O3 -march=armv8-a -mtune=cortex-a73 -mno-outline-atomics", once)
            self.assertIn("-Doptimization=3", once)
            self.assertEqual(once.count("BEGIN MESA_FAST_O3"), 1)

            # Verify generated bash syntax and runtime behavior of termux_step_pre_configure
            r_syn = subprocess.run(["bash", "-n", str(target)], capture_output=True, text=True)
            self.assertEqual(r_syn.returncode, 0, r_syn.stderr)

            r_exec = subprocess.run(
                [
                    "bash", "-c",
                    f'CFLAGS="-fstack-protector -Oz"; CXXFLAGS="-Oz -pipe"; source "{target}"; '
                    'termux_step_pre_configure; printf "%s\\n%s\\n%s\\n" "$CFLAGS" "$CXXFLAGS" "$TERMUX_PKG_EXTRA_CONFIGURE_ARGS"',
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r_exec.returncode, 0, r_exec.stderr)
            lines = r_exec.stdout.splitlines()
            self.assertNotIn("-Oz", lines[0])
            self.assertIn("-O3 -march=armv8-a -mtune=cortex-a73", lines[0])
            self.assertNotIn("-Oz", lines[1])
            self.assertIn("-Doptimization=3", r_exec.stdout)

            # Second invocation must be idempotent
            r2 = subprocess.run(["bash", str(SCRIPT), str(target)], capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(target.read_text(), once)

    def test_missing_file_exits_nonzero(self):
        r = subprocess.run(["bash", str(SCRIPT), "/nonexistent/mesa/build.sh"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
