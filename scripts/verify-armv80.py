#!/usr/bin/env python3
"""Scan AArch64 ELF .text sections for ARMv8.1+ instructions unsupported on ARMv8.0-A."""
import argparse
import array
import json
import struct
import sys

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

EM_AARCH64 = 183
CATEGORIES = (
    "lse_atomic",
    "lse_cas",
    "lse_casp",
    "rcpc_ldapr",
    "rdma",
    "dotprod",
    "fp16_arith",
)


def classify_instructions(words_bytes: bytes) -> dict[str, int]:
    """Count ARMv8.1+ instructions in raw little-endian AArch64 instruction bytes."""
    if len(words_bytes) % 4 != 0:
        words_bytes = words_bytes[: len(words_bytes) - (len(words_bytes) % 4)]
    if not words_bytes:
        return {k: 0 for k in CATEGORIES}

    if np is not None:
        d = np.frombuffer(words_bytes, dtype="<u4")
        lse_atomic = ((d & 0x3F200C00) == 0x38200000) & (
            (((d >> 15) & 1) == 0) | (((d >> 12) & 7) == 0)
        )
        lse_cas = (d & 0x3FA07C00) == 0x08A07C00
        lse_casp = (d & 0xBFA07C00) == 0x08207C00
        rcpc_ldapr = (d & 0x3FFFFC00) == 0x38BFC000
        rdma_sz = (d >> 22) & 3
        rdma = (((d & 0xAF20F400) == 0x2E008400) | ((d & 0xAF00D400) == 0x2F00D000)) & (
            (rdma_sz == 1) | (rdma_sz == 2)
        )
        dotprod = ((d & 0x9FE0FC00) == 0x0E809400) | ((d & 0x9FC0F400) == 0x0F80E000)
        # ARMv8.2 FP16:
        # - Scalar ftype=11 data-processing (0x1EE00000 / 0x9EE00000) excluding ARMv8.0 fcvt
        # - Scalar 3-source (fmadd/fmsub h): (w & 0xFFC00000) == 0x1FC00000
        # - Vector 3-same FP16 (bits[15:14]=00 so zero overlap with RDMA): (w & 0x9F60C400) == 0x0E400400
        # - Vector indexed-element FP16 (size=00, opc in {1,5,9}): (w & 0x9FC03400) == 0x0F001000 & opc!=0xD
        is_fcvt_h = ((d & 0xFFE07C00) == 0x1EE04000) & (((d >> 17) & 0xF) == 0x1)
        fp16_scalar = ((d & 0x7FE00000) == 0x1EE00000) & (~is_fcvt_h)
        fp16_3src = (d & 0xFFC00000) == 0x1FC00000
        fp16_vec_3same = (d & 0x9F60C400) == 0x0E400400
        fp16_vec_elem = ((d & 0x9FC03400) == 0x0F001000) & (((d >> 12) & 0xF) != 0xD)
        fp16_arith = fp16_scalar | fp16_3src | fp16_vec_3same | fp16_vec_elem
        return {
            "lse_atomic": int(lse_atomic.sum()),
            "lse_cas": int(lse_cas.sum()),
            "lse_casp": int(lse_casp.sum()),
            "rcpc_ldapr": int(rcpc_ldapr.sum()),
            "rdma": int(rdma.sum()),
            "dotprod": int(dotprod.sum()),
            "fp16_arith": int(fp16_arith.sum()),
        }

    counts = {k: 0 for k in CATEGORIES}
    arr = array.array("I")
    arr.frombytes(words_bytes)
    if sys.byteorder != "little":
        arr.byteswap()
    for w in arr:
        if (w & 0x3F200C00) == 0x38200000 and (
            ((w >> 15) & 1) == 0 or ((w >> 12) & 7) == 0
        ):
            counts["lse_atomic"] += 1
        elif (w & 0x3FA07C00) == 0x08A07C00:
            counts["lse_cas"] += 1
        elif (w & 0xBFA07C00) == 0x08207C00:
            counts["lse_casp"] += 1
        elif (w & 0x3FFFFC00) == 0x38BFC000:
            counts["rcpc_ldapr"] += 1
        elif (
            ((w & 0xAF20F400) == 0x2E008400 or (w & 0xAF00D400) == 0x2F00D000)
            and ((w >> 22) & 3) in (1, 2)
        ):
            counts["rdma"] += 1
        elif (w & 0x9FE0FC00) == 0x0E809400 or (w & 0x9FC0F400) == 0x0F80E000:
            counts["dotprod"] += 1
        elif (
            (
                (w & 0x7FE00000) == 0x1EE00000
                and not ((w & 0xFFE07C00) == 0x1EE04000 and ((w >> 17) & 0xF) == 0x1)
            )
            or (w & 0xFFC00000) == 0x1FC00000
            or (w & 0x9F60C400) == 0x0E400400
            or ((w & 0x9FC03400) == 0x0F001000 and ((w >> 12) & 0xF) != 0xD)
        ):
            counts["fp16_arith"] += 1
    return counts


def _find_text_section(f) -> tuple[int, int]:
    hdr = f.read(64)
    if len(hdr) < 64 or hdr[:4] != b"\x7fELF":
        raise ValueError("Not an ELF file")
    ei_class, ei_data = hdr[4], hdr[5]
    if ei_class != 2 or ei_data != 1:
        raise ValueError(f"Unsupported ELF class/endianness: class={ei_class} data={ei_data}")
    (
        _e_type,
        e_machine,
        _e_version,
        _e_entry,
        _e_phoff,
        e_shoff,
        _e_flags,
        _e_ehsize,
        _e_phentsize,
        _e_phnum,
        e_shentsize,
        e_shnum,
        e_shstrndx,
    ) = struct.unpack_from("<HHIQQQIHHHHHH", hdr, 16)
    if e_machine != EM_AARCH64:
        raise ValueError(f"Not an AArch64 ELF (e_machine={e_machine})")
    if e_shoff == 0 or e_shnum == 0 or e_shentsize < 64 or e_shstrndx >= e_shnum:
        raise ValueError("Missing or invalid ELF section header table")

    f.seek(0, 2)
    fsize = f.tell()
    if e_shoff + e_shnum * e_shentsize > fsize:
        raise ValueError("Truncated ELF section header table")

    f.seek(e_shoff + e_shstrndx * e_shentsize)
    shstr_hdr = f.read(64)
    _, _, _, _, shstr_off, shstr_size, _, _, _, _ = struct.unpack("<IIQQQQIIQQ", shstr_hdr)
    if shstr_off + shstr_size > fsize:
        raise ValueError("Truncated .shstrtab section")
    f.seek(shstr_off)
    shstrtab = f.read(shstr_size)

    for idx in range(e_shnum):
        f.seek(e_shoff + idx * e_shentsize)
        sh = f.read(64)
        sh_name, _sh_type, _sh_flags, _sh_addr, sh_off, sh_size, _, _, _, _ = struct.unpack(
            "<IIQQQQIIQQ", sh
        )
        end = shstrtab.find(b"\x00", sh_name)
        name = shstrtab[sh_name : end if end != -1 else len(shstrtab)]
        if name == b".text":
            if sh_off + sh_size > fsize:
                raise ValueError("Truncated .text section")
            return sh_off, sh_size

    raise ValueError("ELF binary has no .text section")


def scan_elf_text(path: str) -> dict:
    with open(path, "rb") as f:
        off, size = _find_text_section(f)
        f.seek(off)
        data = f.read(size)
    violations = classify_instructions(data)
    return {
        "path": str(path),
        "insns": size // 4,
        "violations": violations,
        "total_violations": sum(violations.values()),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="Print JSON output")
    ap.add_argument("paths", nargs="+", help="AArch64 ELF binaries to verify")
    args = ap.parse_args(argv)

    results = []
    any_violations = False
    for p in args.paths:
        try:
            res = scan_elf_text(p)
        except (OSError, ValueError) as e:
            print(f"ERROR: {p}: {e}", file=sys.stderr)
            return 2
        results.append(res)
        if res["total_violations"] > 0:
            any_violations = True

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            status = "PASS" if r["total_violations"] == 0 else "FAIL"
            nonzero = {k: v for k, v in r["violations"].items() if v > 0}
            print(f"[{status}] {r['path']} ({r['insns']} insns) violations={r['total_violations']} {nonzero}")

    return 1 if any_violations else 0


if __name__ == "__main__":
    sys.exit(main())
