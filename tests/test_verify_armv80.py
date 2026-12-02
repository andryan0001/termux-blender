import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO / "scripts"
VERIFY_SCRIPT = SCRIPTS_DIR / "verify-armv80.py"


def build_minimal_aarch64_elf(text_bytes: bytes, e_machine: int = 183) -> bytes:
    """Build a valid minimal 64-bit little-endian ELF with a .text section."""
    shstrtab = b"\x00.text\x00.shstrtab\x00"
    ehdr_size = 64
    text_off = ehdr_size
    shstr_off = text_off + len(text_bytes)
    shoff = (shstr_off + len(shstrtab) + 7) & ~7
    pad = b"\x00" * (shoff - (shstr_off + len(shstrtab)))

    e_ident = b"\x7fELF\x02\x01\x01" + b"\x00" * 9
    ehdr = struct.pack(
        "<16sHHIQQQIHHHHHH",
        e_ident,
        3,          # ET_DYN
        e_machine,  # EM_AARCH64 = 183
        1,          # EV_CURRENT
        0, 0, shoff, 0,
        ehdr_size, 0, 0, 64, 3, 2,
    )
    sh_null = struct.pack("<IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    sh_text = struct.pack("<IIQQQQIIQQ", 1, 1, 6, 0, text_off, len(text_bytes), 0, 0, 4, 0)
    sh_shstr = struct.pack("<IIQQQQIIQQ", 7, 3, 0, 0, shstr_off, len(shstrtab), 0, 0, 1, 0)
    return ehdr + text_bytes + shstrtab + pad + sh_null + sh_text + sh_shstr


class TestVerifyArmv80(unittest.TestCase):
    def _import_mod(self):
        sys.path.insert(0, str(SCRIPTS_DIR))
        import importlib
        mod = importlib.import_module("verify-armv80")
        return mod

    def test_allows_armv80_and_fcvt_h_to_s(self):
        mod = self._import_mod()
        insns = struct.pack(
            "<IIIIIIII",
            0xD503201F,  # nop
            0x1EE24000,  # fcvt s0, h0 (mandatory ARMv8.0)
            0x1E23C000,  # fcvt h0, s0 (mandatory ARMv8.0)
            0x1EE2C000,  # fcvt d0, h0 (mandatory ARMv8.0)
            0x1E63C000,  # fcvt h0, d0 (mandatory ARMv8.0)
            0x4E628420,  # add v0.8h, v1.8h, v2.8h (ARMv8.0 NEON)
            0x4E629C20,  # mul v0.8h, v1.8h, v2.8h (ARMv8.0 NEON)
            0x4E626420,  # smax v0.8h, v1.8h, v2.8h (ARMv8.0 NEON)
        )
        for use_np in (True, False):
            orig_np = mod.np
            try:
                if not use_np:
                    mod.np = None
                counts = mod.classify_instructions(insns)
                self.assertEqual(sum(counts.values()), 0, f"use_np={use_np} counts={counts}")
            finally:
                mod.np = orig_np

    def test_catches_lse_cas_casp_rcpc_rdma_dotprod_fp16_both_backends(self):
        mod = self._import_mod()
        cases = [
            (0xF8290108, "lse_atomic"),  # ldadd x9, x8, [x8]
            (0xC8E8FE6A, "lse_cas"),     # casal x8, x10, [x19]
            (0x48207C82, "lse_casp"),    # casp x0, x1, x2, x3, [x4]
            (0xF8BFC020, "rcpc_ldapr"),  # ldapr x0, [x1]
            (0x2E428420, "rdma"),        # sqrdmlah v0.4h, v1.4h, v2.4h
            (0x6E828C20, "rdma"),        # sqrdmlsh v0.4s, v1.4s, v2.4s
            (0x7E428420, "rdma"),        # sqrdmlah h0, h1, h2 (scalar)
            (0x7F52D020, "rdma"),        # sqrdmlah h0, h1, v2.h[1] (scalar elem)
            (0x4E829420, "dotprod"),     # sdot v0.4s, v1.16b, v2.16b
            (0x4FA2E020, "dotprod"),     # sdot v0.4s, v1.16b, v2.4b[1]
            (0x1EE22820, "fp16_arith"),  # fadd h0, h1, h2
            (0x1EE23820, "fp16_arith"),  # fsub h0, h1, h2
            (0x1FC20C20, "fp16_arith"),  # fmadd h0, h1, h2, h3
            (0x1EE12000, "fp16_arith"),  # fcmp h0, h1
            (0x1EE10400, "fp16_arith"),  # fccmp h0, h1, #0, eq
            (0x1EE20C20, "fp16_arith"),  # fcsel h0, h1, h2, eq
            (0x1EE14020, "fp16_arith"),  # fneg h0, h1
            (0x1EF80000, "fp16_arith"),  # fcvtzs w0, h0
            (0x1EE20000, "fp16_arith"),  # scvtf h0, w0
            (0x0E421420, "fp16_arith"),  # fadd v0.4h, v1.4h, v2.4h
            (0x0EC21420, "fp16_arith"),  # fsub v0.4h, v1.4h, v2.4h
            (0x6E421C20, "fp16_arith"),  # fmul v0.8h, v1.8h, v2.8h
            (0x2E423C20, "fp16_arith"),  # fdiv v0.4h, v1.4h, v2.4h
            (0x2EC22420, "fp16_arith"),  # fcmgt v0.4h, v1.4h, v2.4h
            (0x0F121020, "fp16_arith"),  # fmla v0.4h, v1.4h, v2.h[1]
            (0x4F029020, "fp16_arith"),  # fmul v0.8h, v1.8h, v2.h[0]
        ]
        orig_np = mod.np
        try:
            for insn, expected_cat in cases:
                raw = struct.pack("<I", insn)
                mod.np = orig_np
                c_np = mod.classify_instructions(raw)
                mod.np = None
                c_py = mod.classify_instructions(raw)
                self.assertEqual(c_np, c_py, f"numpy vs stdlib mismatch for 0x{insn:08x}")
                self.assertEqual(
                    c_np[expected_cat], 1, f"0x{insn:08x} expected {expected_cat}=1, got {c_np}"
                )
                self.assertEqual(
                    sum(c_np.values()), 1, f"0x{insn:08x} double-counted: {c_np}"
                )
        finally:
            mod.np = orig_np

    def test_cli_passes_clean_elf_and_fails_lse_elf(self):
        with tempfile.TemporaryDirectory() as td:
            clean_p = Path(td) / "clean.so"
            clean_p.write_bytes(build_minimal_aarch64_elf(struct.pack("<II", 0xD503201F, 0x1EE24000)))
            res_ok = subprocess.run([sys.executable, str(VERIFY_SCRIPT), "--json", str(clean_p)], capture_output=True, text=True)
            self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
            payload = json.loads(res_ok.stdout)
            self.assertEqual(payload[0]["total_violations"], 0)

            bad_p = Path(td) / "bad.so"
            bad_p.write_bytes(build_minimal_aarch64_elf(struct.pack("<II", 0xF8290108, 0xC8E8FE6A)))
            res_bad = subprocess.run([sys.executable, str(VERIFY_SCRIPT), "--json", str(bad_p)], capture_output=True, text=True)
            self.assertEqual(res_bad.returncode, 1, res_bad.stderr)
            payload_bad = json.loads(res_bad.stdout)
            self.assertEqual(payload_bad[0]["total_violations"], 2)

    def test_invalid_and_truncated_files_exit_2(self):
        with tempfile.TemporaryDirectory() as td:
            txt_p = Path(td) / "not_elf.txt"
            txt_p.write_text("hello world\n")
            r1 = subprocess.run([sys.executable, str(VERIFY_SCRIPT), str(txt_p)], capture_output=True, text=True)
            self.assertEqual(r1.returncode, 2)
            self.assertIn("Not an ELF", r1.stderr)

            trunc_p = Path(td) / "trunc.elf"
            trunc_p.write_bytes(b"\x7fELF" + b"\x00" * 28)
            r2 = subprocess.run([sys.executable, str(VERIFY_SCRIPT), str(trunc_p)], capture_output=True, text=True)
            self.assertEqual(r2.returncode, 2)
            self.assertIn("Not an ELF", r2.stderr)

            x86_p = Path(td) / "x86.elf"
            x86_p.write_bytes(build_minimal_aarch64_elf(b"\x90\x90\x90\x90", e_machine=62))
            r3 = subprocess.run([sys.executable, str(VERIFY_SCRIPT), str(x86_p)], capture_output=True, text=True)
            self.assertEqual(r3.returncode, 2)
            self.assertIn("AArch64", r3.stderr)

    def test_real_device_binaries(self):
        blender52 = Path("/data/data/com.termux/files/usr/bin/blender-5.2")
        if blender52.is_file():
            r = subprocess.run([sys.executable, str(VERIFY_SCRIPT), "--json", str(blender52)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            d = json.loads(r.stdout)[0]
            self.assertGreater(d["violations"]["lse_atomic"], 20000)
            self.assertGreater(d["violations"]["lse_cas"], 1000)

        lse_so = Path("/data/data/com.termux/files/home/.local/lib/liblse_emu.so")
        if lse_so.is_file():
            r2 = subprocess.run([sys.executable, str(VERIFY_SCRIPT), "--json", str(lse_so)], capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)


if __name__ == "__main__":
    unittest.main()
