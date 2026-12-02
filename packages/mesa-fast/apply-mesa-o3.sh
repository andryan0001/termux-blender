#!/usr/bin/env bash
# Idempotently patch termux-packages packages/mesa/build.sh to build with
# ARMv8.0-A -O3 -march=armv8-a -mtune=cortex-a73 instead of Termux's -Oz.
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "Usage: $0 <path/to/mesa/build.sh>" >&2
    exit 2
fi

TARGET="$1"
if [ ! -f "$TARGET" ]; then
    echo "ERROR: file not found: $TARGET" >&2
    exit 1
fi

python3 - "$TARGET" << 'PYEOF'
import re, sys
from pathlib import Path

p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8")

BLOCK = """\t# BEGIN MESA_FAST_O3
\tCFLAGS="${CFLAGS//-Oz/}"
\tCFLAGS="${CFLAGS//-Os/}"
\tCXXFLAGS="${CXXFLAGS//-Oz/}"
\tCXXFLAGS="${CXXFLAGS//-Os/}"
\tCFLAGS+=" -O3 -march=armv8-a -mtune=cortex-a73 -mno-outline-atomics"
\tCXXFLAGS+=" -O3 -march=armv8-a -mtune=cortex-a73 -mno-outline-atomics"
\tTERMUX_PKG_EXTRA_CONFIGURE_ARGS+=" -Doptimization=3"
\t# END MESA_FAST_O3"""

if "# BEGIN MESA_FAST_O3" in text:
    sys.exit(0)

m = re.search(r"(^termux_step_pre_configure\s*\(\)\s*\{.*?)(\n\})", text, flags=re.M | re.S)
if m:
    new_text = text[: m.start(2)] + "\n" + BLOCK + text[m.start(2) :]
else:
    new_text = text.rstrip() + "\n\ntermux_step_pre_configure() {\n" + BLOCK + "\n}\n"

p.write_text(new_text, encoding="utf-8")
PYEOF
